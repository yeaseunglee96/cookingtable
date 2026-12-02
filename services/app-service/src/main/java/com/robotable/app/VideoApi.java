package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.*;

/**
 * 학습 동의 영상을 로보터블에 전달하는 길의 앱 쪽 시작점 (S15P31E109-562). The phone uploads the video to request-service with the
 * person's own login (numbered pieces, /api/v1/uploads) and, as soon as the upload session exists and before any bytes are sent,
 * tells this service which record it belongs to. Registering first means no stored video is ever left without an owner record:
 * a later consent withdrawal or deletion always finds it (VideoRetention).
 *
 * The caller must own the upload (request-service says who) and the record's latest consent must be "yes". A newer upload for the
 * same record replaces the older one; the older one is deleted. Errors are {"error": code}, like the reward API.
 */
@RestController
@RequestMapping("/api/app/v1")
class VideoApi {
    @org.springframework.beans.factory.annotation.Value("${app.paper-test.enabled:false}") boolean paperTestEnabled;
    @org.springframework.beans.factory.annotation.Value("${app.reward.enabled:false}") boolean paperRewardEnabled;
    @org.springframework.beans.factory.annotation.Value("${app.participation.enabled:false}") boolean participationEnabled;
    @org.springframework.beans.factory.annotation.Value("${app.participation.campaign-id:}") String participationCampaign;
    static final String ONLINE_CAMPAIGN="ssafy-20261113-online";
    private final JdbcTemplate db;
    private final AppApi app;
    private final VideoStore store;
    private final VideoRetention retention;
    private final TransactionTemplate tx;

    VideoApi(JdbcTemplate db, AppApi app, VideoStore store, VideoRetention retention, PlatformTransactionManager txm) {
        this.db = db; this.app = app; this.store = store; this.retention = retention; this.tx = new TransactionTemplate(txm);
    }

    record VideoIn(@NotNull UUID upload_id, String purpose, String campaign_id) {
        VideoIn(UUID upload_id) { this(upload_id, null, null); }
    }

    @PutMapping("/records/{clientId}/video")
    Map<String, Object> register(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody VideoIn in) {
        if (!store.configured()) throw new Reward.Refusal(HttpStatus.SERVICE_UNAVAILABLE, "video_delivery_off");
        if (!clientId.matches("[A-Za-z0-9_-]{1,64}")) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_record_id");
        String purpose = in.purpose() == null ? "training" : in.purpose();
        if (!purpose.equals("training") && !purpose.equals("evaluation")) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_video_purpose");
        if (purpose.equals("training") && in.campaign_id() != null) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_campaign");
        if (purpose.equals("evaluation") && (in.campaign_id() == null || !in.campaign_id().matches("[A-Za-z0-9_.-]{1,40}"))) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_campaign");
        UUID user = app.userId(owner);
        List<UUID> found = db.queryForList("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ?", UUID.class, user, clientId);
        if (found.isEmpty()) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "record_not_found");
        UUID record = found.get(0);
        // ask request-service first (no database lock is held while we wait for another service)
        VideoStore.Upload up;
        try { up = store.describe(in.upload_id()); }
        catch (VideoStore.Gone e) { throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found"); }
        catch (VideoStore.Down e) { throw new Reward.Refusal(HttpStatus.BAD_GATEWAY, "request_service_unreachable"); }
        // somebody else's upload and a deleted one look the same to the caller
        if (!up.owner().equalsIgnoreCase(owner) || up.state().equals("purged")) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found");
        boolean replaced = Boolean.TRUE.equals(tx.execute(t -> {
            // 기록과 업로드 잠금 순서를 정리 요청과 동일하게 유지한다.
            db.queryForObject("SELECT id FROM app_service.record WHERE id = ? FOR UPDATE", UUID.class, record);
            if (purpose.equals("evaluation") && !db.queryForList("SELECT 1 FROM app_service.record_tombstone WHERE user_id=? AND client_id=?",Integer.class,user,clientId).isEmpty())
                throw new Reward.Refusal(HttpStatus.GONE,"record_deleted");
            db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL", Boolean.class, in.upload_id().toString());
            if (!db.queryForList("SELECT 1 FROM app_service.evaluation_upload_cleanup WHERE upload_id=?",Integer.class,in.upload_id()).isEmpty())
                throw new Reward.Refusal(HttpStatus.CONFLICT, "upload_cleanup_pending");
            VideoStore.Upload current;
            try { current = store.describe(in.upload_id()); }
            catch (VideoStore.Gone e) { throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found"); }
            catch (VideoStore.Down e) { throw new Reward.Refusal(HttpStatus.BAD_GATEWAY, "request_service_unreachable"); }
            if (!current.owner().equalsIgnoreCase(owner) || current.state().equals("purged") || !current.sha256().equals(up.sha256()) || current.size()!=up.size())
                throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found");
            if (purpose.equals("training")) {
                boolean consented = Boolean.TRUE.equals(db.queryForObject(
                    "SELECT coalesce((SELECT train FROM app_service.consent_event WHERE record_id = ? ORDER BY seq DESC LIMIT 1), false)", Boolean.class, record));
                if (!consented) throw new Reward.Refusal(HttpStatus.CONFLICT, "consent_off");
            } else {
                if(ONLINE_CAMPAIGN.equals(in.campaign_id())) {
                    if(!participationEnabled || !ONLINE_CAMPAIGN.equals(participationCampaign))
                        throw new Reward.Refusal(HttpStatus.CONFLICT,"evaluation_campaign_unavailable");
                    var booked=db.queryForList("""
                        SELECT r.id FROM app_service.participation_registration r
                          JOIN app_service.participation_pledge p ON p.registration_id=r.id
                          JOIN app_service.participation_record pr ON pr.registration_id=r.id AND pr.record_id=?
                          JOIN app_service.participation_capacity c ON c.campaign_id=r.campaign_id
                          JOIN app_service.record rec ON rec.id=pr.record_id AND rec.user_id=r.user_id
                         WHERE r.user_id=? AND r.campaign_id=? AND r.planned_video_count BETWEEN 1 AND 3
                           AND c.capacity=90 AND c.reserved_count BETWEEN 1 AND 90
                           AND cardinality(p.checked)=cardinality(p.items) AND cardinality(p.checked)>0
                           AND NOT EXISTS (SELECT 1 FROM unnest(p.checked) choice WHERE choice IS DISTINCT FROM true)
                           AND (SELECT count(*) FROM app_service.participation_record x WHERE x.registration_id=r.id)<=r.planned_video_count
                         FOR SHARE OF r,pr
                        """,UUID.class,record,user,in.campaign_id());
                    if(booked.isEmpty()) throw new Reward.Refusal(HttpStatus.CONFLICT,"participation_reservation_required");
                } else {
                var campaigns = db.queryForList("""
                    SELECT id FROM reward.campaign WHERE id=? AND consent_basis='recruitment_only'
                      AND starts_at<=clock_timestamp() AND ends_at>clock_timestamp()
                      AND ((paper_test AND ? AND id=(SELECT id FROM reward.campaign WHERE starts_at<=clock_timestamp()
                             AND ends_at>clock_timestamp() AND spent<budget AND (NOT paper_test OR ?) ORDER BY starts_at DESC LIMIT 1))
                        OR (NOT paper_test AND evaluation_expires_at IS NOT NULL AND evaluation_expires_at>clock_timestamp())) FOR SHARE
                    """, in.campaign_id(),paperTestEnabled && paperRewardEnabled,paperTestEnabled && paperRewardEnabled);
                if (campaigns.isEmpty()) throw new Reward.Refusal(HttpStatus.CONFLICT, "evaluation_campaign_unavailable");
                }
                db.update("INSERT INTO app_service.evaluation_record(record_id,campaign_id) VALUES (?,?) ON CONFLICT (record_id) DO NOTHING",record,in.campaign_id());
                String registered = db.queryForObject("SELECT campaign_id FROM app_service.evaluation_record WHERE record_id=?",String.class,record);
                if (!in.campaign_id().equals(registered)) throw new Reward.Refusal(HttpStatus.CONFLICT, "evaluation_campaign_conflict");
            }
            List<Map<String, Object>> same = db.queryForList("SELECT record_id, purpose, campaign_id, purged_at IS NOT NULL AS purged FROM app_service.record_video WHERE upload_id = ?", in.upload_id());
            if (!same.isEmpty()) {
                if (!record.equals(same.get(0).get("record_id")) || !purpose.equals(same.get(0).get("purpose")) || !java.util.Objects.equals(in.campaign_id(), same.get(0).get("campaign_id"))) throw new Reward.Refusal(HttpStatus.CONFLICT, "upload_in_use");
                if (Boolean.TRUE.equals(same.get(0).get("purged"))) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "upload_not_found");
                return false;   // registered before: nothing changes
            }
            // 이미 보관 중인 학습 영상은 유지하되 평가 기록에 새 학습 영상은 등록하지 않는다.
            if (purpose.equals("training") && !db.queryForList("SELECT 1 FROM app_service.evaluation_record WHERE record_id=?",Integer.class,record).isEmpty())
                throw new Reward.Refusal(HttpStatus.CONFLICT, "evaluation_training_blocked");
            int older = db.update("UPDATE app_service.record_video SET superseded_at = clock_timestamp() WHERE record_id = ? AND purpose = ? AND superseded_at IS NULL AND purged_at IS NULL", record, purpose);
            db.update("INSERT INTO app_service.record_video(upload_id, record_id, size_bytes, sha256, finalized_at, purpose, campaign_id) VALUES (?,?,?,?, CASE WHEN ? THEN clock_timestamp() END,?,?)",
                in.upload_id(), record, up.size(), up.sha256(), up.state().equals("finalized"), purpose, in.campaign_id());
            return older > 0;
        }));
        if (replaced) retention.sweepQuietly();   // the video this one replaces goes now, not at the next scheduled sweep
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("upload_id", in.upload_id()); out.put("state", up.state()); out.put("size_bytes", up.size()); out.put("sha256", up.sha256());
        return out;
    }
    // 실패한 평가 업로드만 정리 큐에 넣는다. 다른 기록이나 학습 영상은 건드리지 않는다.
    @DeleteMapping("/records/{clientId}/evaluation-uploads/{uploadId}")
    Map<String,Object> cancelEvaluation(@Caller.Owner String owner, @PathVariable String clientId, @PathVariable UUID uploadId) {
        if (!store.configured()) throw new Reward.Refusal(HttpStatus.SERVICE_UNAVAILABLE, "video_delivery_off");
        if (!clientId.matches("[A-Za-z0-9_-]{1,64}")) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_record_id");
        UUID user=app.userId(owner);
        var ids=db.queryForList("SELECT id FROM app_service.record WHERE user_id=? AND client_id=?",UUID.class,user,clientId);
        UUID record=ids.isEmpty() ? null : ids.get(0);
        VideoStore.Upload up;
        try { up=store.describe(uploadId); }
        catch (VideoStore.Gone e) { return Map.of("queued",false,"already_gone",true); }
        catch (VideoStore.Down e) { throw new Reward.Refusal(HttpStatus.BAD_GATEWAY,"request_service_unreachable"); }
        if (!up.owner().equalsIgnoreCase(owner)) throw new Reward.Refusal(HttpStatus.NOT_FOUND,"upload_not_found");
        tx.executeWithoutResult(t -> {
            if (record != null) db.queryForObject("SELECT id FROM app_service.record WHERE id=? FOR UPDATE",UUID.class,record);
            db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,uploadId.toString());
            var rows=db.queryForList("SELECT v.record_id,v.purpose,coalesce(c.paper_test,false) AS paper_test FROM app_service.record_video v LEFT JOIN reward.campaign c ON c.id=v.campaign_id WHERE v.upload_id=?",uploadId);
            if (!rows.isEmpty() && (record == null || !record.equals(rows.get(0).get("record_id")) || !"evaluation".equals(rows.get(0).get("purpose"))))
                throw new Reward.Refusal(HttpStatus.CONFLICT,"upload_in_use");
            if (!rows.isEmpty() && Boolean.TRUE.equals(rows.get(0).get("paper_test")))
                throw new Reward.Refusal(HttpStatus.CONFLICT,"paper_retention_active");
            db.update("UPDATE app_service.record_video SET superseded_at=coalesce(superseded_at,clock_timestamp()) WHERE upload_id=?",uploadId);
            db.update("INSERT INTO app_service.evaluation_upload_cleanup(upload_id,record_id,user_id) VALUES (?,?,?) ON CONFLICT DO NOTHING",uploadId,record,user);
        });
        retention.sweepQuietly();
        return Map.of("queued",true);
    }

}
