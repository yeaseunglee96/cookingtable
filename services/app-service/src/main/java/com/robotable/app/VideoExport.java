package com.robotable.app;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Admin export of consented cooking videos for delivery to the partner (S15P31E109-562). Per record that is trainable right now
 * (latest consent "yes", account not deleted), has a confirmed step list and a finished video upload: the original video
 * {@code <record_id>.mp4}, the step list {@code <record_id>.csv} (the same team header start_s,end_s,label as the candidate
 * CSV export) and one {@code manifest.csv} with hashes. Records whose consent was withdrawn or that were deleted never get
 * in, and one whose video cannot be fetched and verified right now is left out instead of delivering something unchecked.
 *
 * Every export is recorded in export_batch (kind candidate_video) and export_item (two items per record), exactly like the CSV
 * export (V14), so a later withdrawal shows up in export_action_needed. The video copies in the folder are deleted by
 * {@link VideoRetention} 30 days after the export, or at once when the person withdraws consent; so the folder must be a new
 * one below the video export root (app.video.export-root, default /srv/robotable-app/exports) and is refused anywhere else.
 *
 * Run once and exit (the running service keeps its port, hence --server.port=0):
 * java -jar app-service.jar --server.port=0 --app.export-videos-to=/srv/robotable-app/exports/20261115 [--app.export-purpose=...]
 * It needs app.request-service-url and app.request-service-key (the same environment as the service). A video that an earlier
 * export already holds is not exported again (--app.export-videos-again=true does): the same video is not delivered twice, and
 * its 30 days run from the first export.
 */
@Component
class VideoExport implements ApplicationRunner {
    private final JdbcTemplate db;
    private final VideoStore store;
    private final VideoRetention retention;
    private final ConfigurableApplicationContext ctx;
    private final TransactionTemplate tx;

    @Value("${app.export-videos-to:}")
    String exportTo;
    @Value("${app.export-purpose:video_delivery}")
    String purpose;
    @Value("${app.export-videos-again:false}")
    boolean again;   // true: also records whose video an earlier export already holds

    UUID lastBatch;                                   // the batch of the latest export (tests read it)
    final List<String> lastSkipped = new ArrayList<>();   // "<record_id>: why", of the latest export

    VideoExport(JdbcTemplate db, VideoStore store, VideoRetention retention, ConfigurableApplicationContext ctx, PlatformTransactionManager txm) {
        this.db = db; this.store = store; this.retention = retention; this.ctx = ctx; this.tx = new TransactionTemplate(txm);
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (exportTo.isBlank()) return;
        int n = export(Path.of(exportTo), purpose, "cli");
        System.out.println("exported " + n + " records (video + steps) to " + exportTo + (lastSkipped.isEmpty() ? "" : "; left out: " + lastSkipped));
        System.exit(org.springframework.boot.SpringApplication.exit(ctx, () -> 0));
    }

    private record Video(UUID upload, long size, String sha256) {}

    /** @return how many records were exported */
    int export(Path folder, String purpose, String by) throws IOException {
        if (!store.configured()) throw new IOException("request-service is not configured (app.request-service-url and app.request-service-key)");
        if (!retention.folderOk(folder))
            throw new IOException("video exports must go to a new folder below " + retention.exportRoot() + ", where the copies are deleted again on time: " + folder);
        Path dir = folder.toAbsolutePath().normalize();
        Files.createDirectories(dir);
        try (var listing = Files.list(dir)) {
            if (listing.findAny().isPresent()) throw new IOException("export folder must be empty: " + dir);
        }
        if (!retention.folderOk(dir)) throw new IOException("export folder is not inside the video export root: " + dir);   // a link led out of it
        lastSkipped.clear();
        UUID batch = UUID.randomUUID();
        lastBatch = batch;
        // one transaction: lock, record the items, read what to write. Files are written after it (the batch says "writing").
        List<CandidateExport.Row> rows = tx.execute(t -> {
            db.queryForList("SELECT record_id FROM app_service.begin_video_export(?,?,?,?,?)", batch, purpose, dir.toString(), by, again);
            return CandidateExport.read(db, batch, ".mp4");
        });
        try {
            List<String> manifest = new ArrayList<>(List.of(CandidateExport.MANIFEST_HEADER + ",video,video_sha256,video_bytes"));
            for (CandidateExport.Row r : rows) {
                String why = copy(r, dir, manifest);
                if (why != null) { lastSkipped.add(r.recordId() + ": " + why); leaveOut(batch, r.recordId()); }
            }
            Files.write(dir.resolve("manifest.csv"), (String.join("\n", manifest) + "\n").getBytes(StandardCharsets.UTF_8));
            db.queryForObject("SELECT app_service.finish_export(?, true, ?)", String.class, batch, CandidateExport.sha256(Files.readAllBytes(dir.resolve("manifest.csv"))));
            return manifest.size() - 1;
        } catch (IOException | RuntimeException e) {
            db.queryForObject("SELECT app_service.finish_export(?, false, NULL)", String.class, batch);   // some copies may exist: items stay
            throw e;
        }
    }

    /** Writes one record's video and CSV and adds its manifest line; returns why it was left out instead (null = exported). */
    private String copy(CandidateExport.Row r, Path dir, List<String> manifest) {
        Path part = dir.resolve(r.recordId() + ".mp4.part");
        try {
            Video v = db.queryForObject("SELECT upload_id, size_bytes, sha256 FROM app_service.record_video WHERE record_id = ?::uuid AND purpose = 'training' AND superseded_at IS NULL AND purged_at IS NULL",
                (rs, i) -> new Video(rs.getObject(1, UUID.class), rs.getLong(2), rs.getString(3)), r.recordId());
            VideoStore.Upload u = store.describe(v.upload());
            if (!u.state().equals("finalized")) return "upload not finished (" + u.state() + ")";
            if (u.size() != v.size() || !u.sha256().equals(v.sha256())) return "upload differs from what was registered";
            String got = store.download(v.upload(), part, v.size());
            if (!got.equals(v.sha256())) return "video bytes do not match their sha256";
            Files.move(part, dir.resolve(r.recordId() + ".mp4"), StandardCopyOption.ATOMIC_MOVE);
            CandidateExport.Csv csv = CandidateExport.csv(r);
            Files.write(dir.resolve(r.recordId() + ".csv"), csv.bytes());
            manifest.add(CandidateExport.manifestLine(r, csv, r.recordId() + ".csv") + "," + r.recordId() + ".mp4," + got + "," + v.size());
            db.update("UPDATE app_service.record_video SET finalized_at = coalesce(finalized_at, clock_timestamp()) WHERE upload_id = ?", v.upload());
            return null;
        } catch (VideoStore.Gone e) {
            return "upload not found in request-service";
        } catch (VideoStore.Down e) {
            return "request-service not available";
        } catch (IOException | RuntimeException e) {
            return "not copied: " + e.getClass().getSimpleName();
        } finally {
            try { Files.deleteIfExists(part); } catch (IOException ignored) { /* a half copy must not stay; the folder is deleted with the export anyway */ }
        }
    }

    /** nothing was written for this record, so its items do not belong in the batch */
    private void leaveOut(UUID batch, String recordId) {
        db.update("DELETE FROM app_service.export_item WHERE batch_id = ? AND record_id = ?::uuid", batch, recordId);
        db.update("UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = ?) WHERE id = ?", batch, batch);
    }

    // used by tests to read what was written
    static Map<String, byte[]> files(Path dir) throws IOException {
        var out = new java.util.TreeMap<String, byte[]>();
        try (var listed = Files.list(dir)) { for (Path p : listed.toList()) out.put(p.getFileName().toString(), Files.readAllBytes(p)); }
        return out;
    }
}
