package com.robotable.app;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.locks.ReentrantLock;
import java.util.regex.Pattern;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

/**
 * Who may keep a consented cooking video, and when it must go (S15P31E109-562). The privacy policy promises two things:
 * the copy on our server is deleted 30 days after it was exported for delivery, and at once when the person withdraws
 * consent (or deletes the record or the account). This class keeps that promise for both places a copy lives:
 * <ol>
 *   <li>the upload in request-service (record_video, deleted through {@link VideoStore#delete}),</li>
 *   <li>the file in an export folder on this server (export_item of a candidate_video batch, deleted from disk).</li>
 * </ol>
 * A sweep looks at the database only, so it also catches what no request told it about: it runs every few minutes, right
 * after a consent withdrawal or an account purge commits, and anything that failed (request-service down) is simply tried
 * again next time. Deleting is repeatable; marking a row happens only after the other side confirmed. Copies the partner
 * already holds are not ours to delete: the existing action-needed list (V14) asks for their exclusion.
 */
@Component
class VideoRetention {
    private static final Logger log = LoggerFactory.getLogger(VideoRetention.class);
    static final Pattern COPY_NAME = Pattern.compile("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\\.mp4");

    private final JdbcTemplate db;
    private final TransactionTemplate cleanupTx;
    private final VideoStore store;
    private final int days, abandonedDays;
    private final Path root;
    private final ReentrantLock lock = new ReentrantLock();

    @org.springframework.beans.factory.annotation.Autowired
    VideoRetention(JdbcTemplate db, VideoStore store,
                   @Value("${app.video.retention-days:30}") int days,
                   @Value("${app.video.abandoned-days:2}") int abandonedDays,
                   @Value("${app.video.export-root:/srv/robotable-app/exports}") String exportRoot, PlatformTransactionManager txm) {
        this.db = db; this.store = store; this.days = days; this.abandonedDays = abandonedDays; this.cleanupTx = txm == null ? null : new TransactionTemplate(txm);
        this.root = exportRoot.isBlank() ? null : Path.of(exportRoot).toAbsolutePath().normalize();
    }

    VideoRetention(JdbcTemplate db, VideoStore store, int days, int abandonedDays, String exportRoot) {
        this(db, store, days, abandonedDays, exportRoot, null);
    }

    /** the folder under which video exports may be written (and are deleted from); null = video exports are off */
    Path exportRoot() { return root; }

    // the first run waits two minutes so a one-off export process (java -jar … --app.export-videos-to=…) never starts a sweep of its own
    @Scheduled(initialDelayString = "${app.video.sweep-initial-delay-ms:120000}", fixedDelayString = "${app.video.sweep-every-ms:300000}")
    void scheduled() { sweepQuietly(); }

    /** Sweeps once the current transaction (a consent withdrawal, an account purge) has committed; at once when there is none. */
    void afterCommit() {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) { sweepQuietly(); return; }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override public void afterCommit() { sweepQuietly(); }
        });
    }

    /** Never throws: the caller is a person's request that already succeeded, and the next sweep repeats whatever failed. */
    int sweepQuietly() {
        try { return sweep(); }
        catch (RuntimeException e) { log.warn("video retention sweep failed: {}", e.toString()); return 0; }
    }

    /** What was removed this time: uploads deleted in request-service plus copies deleted from export folders. */
    int sweep() {
        if (!lock.tryLock()) return 0;   // another sweep is running in this process
        try { return (store.configured() ? purgeUploads() + purgeEvaluationQueue() : 0) + deleteCopies(); }
        finally { lock.unlock(); }
    }

    // ---------- 1. uploads in request-service ----------

    private record Due(UUID upload, UUID record, String reason) {}

    /**
     * Every registered video nobody may keep any more, with the reason. Order matters: a withdrawn consent is reported before the
     * 30 days. "abandoned?" is only a suspicion (never finalized as far as we know) and is checked against request-service first.
     */
    private List<Due> due() {
        return db.query("""
            SELECT v.upload_id, v.record_id,
                   CASE WHEN r.id IS NULL OR (v.purpose='evaluation' AND EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id=r.user_id AND t.client_id=r.client_id)) THEN 'record_deleted'
                        WHEN u.owner_id LIKE 'deleted:%' THEN 'account_deleted'
                        WHEN v.superseded_at IS NOT NULL AND NOT (v.purpose='evaluation' AND coalesce(rc.paper_test,false)) THEN 'superseded'
                        WHEN v.purpose='training' AND NOT coalesce(c.train, false) THEN 'consent_off'
                        WHEN v.purpose='evaluation' AND NOT coalesce(rc.paper_test,false) AND (rc.evaluation_expires_at IS NULL OR rc.evaluation_expires_at <= clock_timestamp()) THEN 'evaluation_expired'
                        WHEN NOT (v.purpose='evaluation' AND coalesce(rc.paper_test,false)) AND x.first_export <= clock_timestamp() - make_interval(days => ?) THEN 'delivered_30d'
                        WHEN v.finalized_at IS NULL AND v.registered_at <= clock_timestamp() - make_interval(days => ?) THEN 'abandoned?'
                   END AS reason
              FROM app_service.record_video v
              LEFT JOIN app_service.record r ON r.id = v.record_id
              LEFT JOIN app_service.app_user u ON u.id = r.user_id
              LEFT JOIN reward.campaign rc ON rc.id = v.campaign_id
              LEFT JOIN LATERAL (SELECT e.train FROM app_service.consent_event e WHERE e.record_id = v.record_id ORDER BY e.seq DESC LIMIT 1) c ON true
              LEFT JOIN LATERAL (SELECT min(b.exported_at) AS first_export
                                   FROM app_service.export_item i JOIN app_service.export_batch b ON b.id = i.batch_id
                                  WHERE i.record_id = v.record_id AND i.item_ref = v.record_id::text || '.mp4' AND b.state = 'complete'
                                    AND b.exported_at >= v.registered_at) x ON true
             WHERE v.purged_at IS NULL ORDER BY v.registered_at""",
            (rs, i) -> new Due(rs.getObject(1, UUID.class), rs.getObject(2, UUID.class), rs.getString(3)), days, abandonedDays)
            .stream().filter(d -> d.reason() != null).toList();
    }

    private int purgeUploads() {
        int done = 0;
        for (Due d : due()) {
            try {
                if (Boolean.TRUE.equals(cleanupTx == null ? purgeDue(d) : cleanupTx.execute(t -> purgeDue(d)))) done++;
            } catch (VideoStore.Down e) {
                log.warn("video retention: request-service not reachable, trying again later ({})", e.getMessage());
                break;   // the next upload would fail the same way; the next sweep starts over
            }
        }
        return done;
    }

    private boolean purgeDue(Due d) {
        // 모집 연결 트리거와 복사 작업이 같은 업로드 잠금을 잡는다.
        db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,d.upload().toString());
        if (Boolean.TRUE.equals(db.queryForObject(
            "SELECT EXISTS (SELECT 1 FROM app_service.participation_media_archive WHERE upload_id=? AND state<>'verified')",Boolean.class,d.upload()))) return false;
        if (!Boolean.TRUE.equals(db.queryForObject("SELECT purged_at IS NULL FROM app_service.record_video WHERE upload_id=?",Boolean.class,d.upload()))) return false;
        String reason = d.reason();
        if (reason.equals("abandoned?")) {
            // finalized in request-service although nobody told us yet: it is a good video, keep it; not finished after the grace period: abandoned
            VideoStore.Upload u = describeOrNull(d.upload());
            if (u != null && u.state().equals("finalized")) {
                db.update("UPDATE app_service.record_video SET finalized_at = clock_timestamp() WHERE upload_id = ? AND finalized_at IS NULL", d.upload());
                return false;
            }
            reason = "abandoned";
        }
        if (!store.delete(d.upload())) return false;
        db.update("UPDATE app_service.record_video SET purged_at = clock_timestamp(), purge_reason = ? WHERE upload_id = ? AND purged_at IS NULL", reason, d.upload());
        log.info("video of record {} removed from request-service: {}", d.record(), reason);
        return true;
    }

    // 등록되지 못한 평가 세션도 영속 큐에서 지우고 실패하면 다음 순회에서 재시도한다.
    private int purgeEvaluationQueue() {
        if (cleanupTx == null) return 0;
        int done=0;
        for (UUID id:db.queryForList("SELECT upload_id FROM app_service.evaluation_upload_cleanup ORDER BY requested_at",UUID.class)) {
            try {
                Boolean removed=cleanupTx.execute(t -> {
                    db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,id.toString());
                    if (Boolean.TRUE.equals(db.queryForObject(
                        "SELECT EXISTS (SELECT 1 FROM app_service.participation_media_archive WHERE upload_id=? AND state<>'verified')",Boolean.class,id))) return false;
                    var rows=db.queryForList("""
                        SELECT v.purpose,v.superseded_at IS NOT NULL AS superseded,coalesce(c.paper_test,false) AS paper_test,
                          (r.id IS NULL OR u.owner_id LIKE 'deleted:%' OR EXISTS
                            (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id=r.user_id AND t.client_id=r.client_id)) AS deleted
                        FROM app_service.record_video v LEFT JOIN reward.campaign c ON c.id=v.campaign_id
                        LEFT JOIN app_service.record r ON r.id=v.record_id LEFT JOIN app_service.app_user u ON u.id=r.user_id
                        WHERE v.upload_id=?
                        """,id);
                    if (!rows.isEmpty() && Boolean.TRUE.equals(rows.get(0).get("paper_test")) && !Boolean.TRUE.equals(rows.get(0).get("deleted"))) return false;
                    if (!rows.isEmpty() && (!"evaluation".equals(rows.get(0).get("purpose")) || !Boolean.TRUE.equals(rows.get(0).get("superseded")))) return false;
                    if (!store.delete(id)) return false;
                    db.update("UPDATE app_service.record_video SET purged_at=clock_timestamp(),purge_reason='superseded' WHERE upload_id=? AND purged_at IS NULL",id);
                    db.update("DELETE FROM app_service.evaluation_upload_cleanup WHERE upload_id=?",id);
                    return true;
                });
                if (Boolean.TRUE.equals(removed)) done++;
            } catch (VideoStore.Down e) { log.warn("evaluation cleanup retry: {}",e.getMessage()); break; }
        }
        return done;
    }

    private VideoStore.Upload describeOrNull(UUID id) {
        try { return store.describe(id); } catch (VideoStore.Gone e) { return null; }
    }

    // ---------- 2. copies in export folders on this server ----------

    private record Copy(UUID batch, String itemRef, String destination) {}

    /** The video files of video exports that are 30 days old or whose person withdrew consent / deleted the record or account. */
    private int deleteCopies() {
        List<Copy> due = db.query("""
            SELECT i.batch_id, i.item_ref, b.destination
              FROM app_service.export_item i
              JOIN app_service.export_batch b ON b.id = i.batch_id AND b.kind = 'candidate_video' AND b.state <> 'writing'
              JOIN app_service.export_item_status s ON s.batch_id = i.batch_id AND s.item_ref = i.item_ref
             WHERE i.item_ref LIKE '%.mp4' AND i.server_deleted_at IS NULL
               AND (s.now_state IN ('record_deleted','account_deleted')
                    OR EXISTS (SELECT 1 FROM app_service.record r JOIN app_service.record_tombstone t
                               ON t.user_id=r.user_id AND t.client_id=r.client_id WHERE r.id=i.record_id)
                    OR (NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e JOIN reward.campaign c ON c.id=e.campaign_id
                                    WHERE e.record_id=i.record_id AND c.paper_test)
                        AND (s.now_state NOT IN ('allowed','evaluation_only') OR b.exported_at <= clock_timestamp() - make_interval(days => ?))))
             ORDER BY b.exported_at, i.item_ref""",
            (rs, i) -> new Copy(rs.getObject(1, UUID.class), rs.getString(2), rs.getString(3)), days);
        int done = 0;
        for (Copy c : due) {
            Path file = copyPath(c.destination(), c.itemRef());
            if (file == null) { log.debug("video copy {} of batch {} is outside the export root; left alone", c.itemRef(), c.batch()); continue; }
            try {
                Files.deleteIfExists(file);   // a link is removed as a link, never followed
            } catch (IOException e) {
                log.warn("video copy {} of batch {} not deleted, trying again later: {}", c.itemRef(), c.batch(), e.toString());
                continue;
            }
            db.update("UPDATE app_service.export_item SET server_deleted_at = clock_timestamp() WHERE batch_id = ? AND item_ref = ? AND server_deleted_at IS NULL", c.batch(), c.itemRef());
            done++;
        }
        return done;
    }

    /**
     * The file a video export item stands for, or null when it must not be touched: the name is not exactly "<uuid>.mp4", or the
     * batch folder is not one this sweep may delete from (see {@link #folderOk}).
     */
    Path copyPath(String destination, String itemRef) {
        if (!COPY_NAME.matcher(itemRef).matches()) return null;
        try {
            Path dir = Path.of(destination).toAbsolutePath().normalize();
            return folderOk(dir) ? dir.resolve(itemRef) : null;
        } catch (InvalidPathException e) {
            return null;
        }
    }

    /**
     * A folder strictly below the export root, also on real paths (a link inside the root cannot lead the sweep out of it).
     * Video exports are refused anywhere else, so every copy stays under this sweep's promise of deletion.
     */
    boolean folderOk(Path dir) {
        if (root == null) return false;
        try {
            Path p = dir.toAbsolutePath().normalize();
            if (!p.startsWith(root) || p.equals(root)) return false;
            return !Files.exists(p, LinkOption.NOFOLLOW_LINKS) || p.toRealPath().startsWith(root.toRealPath());
        } catch (IOException | InvalidPathException e) {
            return false;
        }
    }
}
