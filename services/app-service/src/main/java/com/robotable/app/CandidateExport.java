package com.robotable.app;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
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
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Admin export of app users' confirmed steps as human-review CANDIDATES (S15P31E109-278).
 * Only records whose latest consent is train=true; only each record's latest step revision.
 * One CSV per record with exactly the team header start_s,end_s,label, plus manifest.csv with provenance.
 * These are never labels_<author>.csv or consensus labels.csv: nature = app_user_edit_candidate.
 * Run once and exit: java -jar app-service.jar --app.export-to=<empty folder> [--app.export-destination=<where the copy will live>]
 * S15P31E109-530: every export is recorded (V14 export_batch / export_item: which record, under which consent seq, to where),
 * so a later withdrawal shows up in export_action_needed and the pre-training check (training_check) skips it.
 * Records are locked FOR SHARE first and read in the next statement (begin_candidate_export), so a consent change waits
 * for the export or the export waits for it; people who deleted their account (kept pseudonymized for rewards) are left out.
 */
@Component
class CandidateExport implements ApplicationRunner {
    static final String NATURE = "app_user_edit_candidate";
    private final JdbcTemplate db;
    private final ConfigurableApplicationContext ctx;
    static final JsonMapper JSON = JsonMapper.builder().build();

    @Value("${app.export-to:}")
    String exportTo;
    @Value("${app.export-destination:}")
    String destination;
    @Value("${app.export-purpose:review_candidates}")
    String purpose;
    private final TransactionTemplate tx;

    CandidateExport(JdbcTemplate db, ConfigurableApplicationContext ctx, PlatformTransactionManager txm) {
        this.db = db; this.ctx = ctx; this.tx = new TransactionTemplate(txm);
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (exportTo.isBlank()) return;
        int n = export(Path.of(exportTo), destination.isBlank() ? Path.of(exportTo).toAbsolutePath().toString() : destination, purpose, "cli");
        System.out.println("exported " + n + " candidate records to " + exportTo);
        System.exit(org.springframework.boot.SpringApplication.exit(ctx, () -> 0));
    }

    record Row(String recordId, String clientId, String userId, String dish, String recordedOn, BigDecimal duration, String requestId,
               int revision, String analyzer, int fixedCount, String submittedAt, int consentSeq, String steps) {}

    int export(Path dir) throws IOException { return export(dir, dir.toAbsolutePath().toString(), "review_candidates", "test"); }

    UUID lastBatch;   // the batch of the latest export (tests read it)

    int export(Path dir, String destination, String purpose, String by) throws IOException {
        Files.createDirectories(dir);
        try (var listing = Files.list(dir)) {
            if (listing.findAny().isPresent()) throw new IOException("export folder must be empty: " + dir);
        }
        UUID batch = UUID.randomUUID();
        lastBatch = batch;
        // one transaction: lock, record the items, read what to write. Files are written after it (the record says "writing").
        List<Row> rows = tx.execute(t -> {
            db.queryForList("SELECT record_id FROM app_service.begin_candidate_export(?,?,?,?)", batch, purpose, destination, by);
            return read(batch);
        });
        try {
            int n = write(dir, rows);
            db.queryForObject("SELECT app_service.finish_export(?, true, ?)", String.class, batch, sha256(Files.readAllBytes(dir.resolve("manifest.csv"))));
            return n;
        } catch (IOException | RuntimeException e) {
            db.queryForObject("SELECT app_service.finish_export(?, false, NULL)", String.class, batch);   // some copies may exist: items stay
            throw e;
        }
    }

    List<Row> read(UUID batch) { return read(db, batch, ".csv"); }

    /** The records of one batch, once each: {@code ext} picks which of a record's items (".csv" or ".mp4") stands for it. */
    static List<Row> read(JdbcTemplate db, UUID batch, String ext) {
        return db.query("""
            WITH latest AS (SELECT DISTINCT ON (record_id) * FROM app_service.step_revision ORDER BY record_id, revision DESC)
            SELECT r.id, r.client_id, r.user_id, r.dish, r.recorded_on, r.duration_s, r.request_id,
                   l.revision, l.analyzer, l.fixed_count, l.submitted_at, i.consent_seq, l.steps::text
            FROM app_service.export_item i JOIN app_service.record r ON r.id = i.record_id
            JOIN latest l ON l.record_id = r.id WHERE i.batch_id = ? AND i.item_ref = r.id::text || ? ORDER BY r.recorded_on, r.id""",
            (x, i) -> new Row(x.getString(1), x.getString(2), x.getString(3), x.getString(4), x.getString(5), x.getBigDecimal(6),
                x.getString(7), x.getInt(8), x.getString(9), x.getInt(10), x.getString(11), x.getInt(12), x.getString(13)), batch, ext);
    }

    static final String MANIFEST_HEADER =
        "record_id,client_id,app_user_id,dish,recorded_on,duration_s,request_id,step_revision,analyzer,fixed_steps,wrong_steps,submitted_at,consent_seq,nature,csv,csv_sha256";

    int write(Path dir, List<Row> rows) throws IOException {
        List<String> manifest = new ArrayList<>(List.of(MANIFEST_HEADER));
        for (Row r : rows) {
            Csv c = csv(r);
            String file = r.recordId() + ".csv";
            Files.write(dir.resolve(file), c.bytes());
            manifest.add(manifestLine(r, c, file));
        }
        Files.write(dir.resolve("manifest.csv"), (String.join("\n", manifest) + "\n").getBytes(StandardCharsets.UTF_8));
        return rows.size();
    }

    /** One record's steps as the team's label CSV, and how many of them the person marked wrong */
    record Csv(byte[] bytes, int wrong) {}

    static Csv csv(Row r) {
        StringBuilder csv = new StringBuilder("start_s,end_s,label\n");
        int wrong = 0;
        for (JsonNode s : JSON.readTree(r.steps())) {
            // seconds with 3 decimals, like the team's Dataset label files (e.g. 0.000,5.000,...)
            csv.append(sec(s.get("start_s"))).append(',').append(sec(s.get("end_s")))
               .append(',').append(quote(s.get("label").asText())).append('\n');
            if (s.path("wrong").asBoolean(false)) wrong++;
        }
        return new Csv(csv.toString().getBytes(StandardCharsets.UTF_8), wrong);
    }

    /** The manifest columns up to csv_sha256 (the video export appends its own after them) */
    static String manifestLine(Row r, Csv c, String file) {
        return String.join(",", r.recordId(), quote(r.clientId()), r.userId(), quote(r.dish()), r.recordedOn(), r.duration().toPlainString(),
            r.requestId() == null ? "" : r.requestId(), String.valueOf(r.revision()), quote(r.analyzer()), String.valueOf(r.fixedCount()),
            String.valueOf(c.wrong()), r.submittedAt(), String.valueOf(r.consentSeq()), NATURE, file, sha256(c.bytes()));
    }

    static String sec(JsonNode v) { return v.decimalValue().setScale(3, java.math.RoundingMode.HALF_UP).toPlainString(); }

    static String quote(String v) {
        return v.contains(",") || v.contains("\"") || v.contains("\n") ? "\"" + v.replace("\"", "\"\"") + "\"" : v;
    }

    static String sha256(byte[] b) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b)); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    // used by tests to read what was written
    static Map<String, String> read(Path dir) throws IOException {
        var out = new java.util.TreeMap<String, String>();
        try (var files = Files.list(dir)) { for (Path p : files.toList()) out.put(p.getFileName().toString(), Files.readString(p)); }
        return out;
    }
}
