package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 학습 동의 영상을 로보터블에 전달하는 길 (S15P31E109-562) end to end: real HTTP, Flyway V1~V20, disposable PostgreSQL 16 and a stand-in
 * request-service (the real one is tested in its own project: DeliveryIntegrationTest). Register → export (video + CSV + manifest)
 * → withdrawal / 30 days / account deletion remove the copies in both places → request-service down is retried.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class VideoDeliveryIntegrationTest {
    static final String KEY = "video-test-key-0123456789";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    HttpServer requests;
    VideoExport exporter;
    VideoRetention retention;
    String base;
    Path exportRoot;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    final Map<UUID, Fake> uploads = new ConcurrentHashMap<>();
    final AtomicBoolean down = new AtomicBoolean();
    record Reply(int code, JsonNode body) {}
    @TempDir Path tmp;

    /** an upload as the stand-in request-service holds it; {@code stored} is what its content route sends (may differ from the declared hash) */
    static class Fake {
        final String owner, sha; final long size; String state; byte[] stored; boolean purged;
        Fake(String owner, String state, byte[] declared, byte[] stored) { this.owner = owner; this.state = state; this.sha = sha(declared); this.size = declared.length; this.stored = stored; }
    }
    static String sha(byte[] b) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b)); } catch (Exception e) { throw new IllegalStateException(e); }
    }
    static byte[] bytes(int seed, int length) { byte[] b = new byte[length]; new java.util.Random(seed).nextBytes(b); return b; }

    @BeforeAll void start() throws Exception {
        requests = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        requests.createContext("/internal/v1/delivery/uploads/", this::standIn);
        requests.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE video_test");
        exportRoot = Files.createTempDirectory("video-test-").resolve("exports");   // @TempDir is not injected yet in @BeforeAll
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/video_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss",
            "--app.request-service-url=http://127.0.0.1:" + requests.getAddress().getPort(), "--app.request-service-key=" + KEY,
            "--app.video.export-root=" + exportRoot, "--app.video.sweep-initial-delay-ms=3600000", "--app.video.sweep-every-ms=3600000");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        exporter = app.getBean(VideoExport.class);
        retention = app.getBean(VideoRetention.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (requests != null) requests.stop(0); }

    // ---------- the stand-in request-service (the delivery API of request-service MEDIA_API.md) ----------
    void standIn(HttpExchange ex) throws IOException {
        try (ex) {
            if (down.get()) { ex.sendResponseHeaders(503, -1); return; }
            if (!KEY.equals(ex.getRequestHeaders().getFirst("X-Internal-Key"))) { ex.sendResponseHeaders(401, -1); return; }
            String rest = ex.getRequestURI().getPath().substring("/internal/v1/delivery/uploads/".length());
            boolean content = rest.endsWith("/content");
            Fake f = uploads.get(UUID.fromString(content ? rest.substring(0, rest.length() - "/content".length()) : rest));
            if (f == null) { ex.sendResponseHeaders(404, -1); return; }
            if (ex.getRequestMethod().equals("DELETE")) { f.purged = true; f.stored = null; answer(ex, 200, json.writeValueAsBytes(Map.of("purged", true, "already", false))); return; }
            if (content) {
                if (f.purged) { ex.sendResponseHeaders(410, -1); return; }
                if (!f.state.equals("finalized")) { ex.sendResponseHeaders(409, -1); return; }
                answer(ex, 200, f.stored);
                return;
            }
            answer(ex, 200, json.writeValueAsBytes(Map.of("upload_id", rest, "owner_id", f.owner, "state", f.purged ? "purged" : f.state, "size_bytes", f.size, "sha256", f.sha)));
        }
    }
    void answer(HttpExchange ex, int code, byte[] body) throws IOException {
        ex.sendResponseHeaders(code, body.length == 0 ? -1 : body.length);
        if (body.length > 0) ex.getResponseBody().write(body);
    }
    UUID fake(String owner, String state, byte[] video) { UUID id = UUID.randomUUID(); uploads.put(id, new Fake(owner, state, video, video)); return id; }

    // ---------- helpers ----------
    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    /** a record with two confirmed steps and the given training consent; returns its internal id */
    String record(String owner, String clientId, boolean train) throws Exception {
        assertEquals(200, http(owner, "PUT", "/records/" + clientId, Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-11", "duration_s", 60)).code());
        var steps = List.of(Map.of("label", "썰기", "start_s", 0, "end_s", 30), Map.of("label", "볶기", "start_s", 30, "end_s", 60));
        assertEquals(201, http(owner, "POST", "/records/" + clientId + "/steps", Map.of("base_revision", 0, "analyzer", "manual", "steps", steps)).code());
        assertEquals(200, http(owner, "PUT", "/records/" + clientId + "/consent", Map.of("train", train)).code());
        return sql.queryForObject("SELECT r.id::text FROM app_service.record r JOIN app_service.app_user u ON u.id = r.user_id WHERE u.owner_id = ? AND r.client_id = ?", String.class, owner, clientId);
    }
    Reply register(String owner, String clientId, UUID upload) throws Exception { return http(owner, "PUT", "/records/" + clientId + "/video", Map.of("upload_id", upload)); }
    String error(Reply r) { return r.body() == null ? "" : r.body().path("error").asText(); }
    Map<String, Object> video(UUID upload) { return sql.queryForMap("SELECT * FROM app_service.record_video WHERE upload_id = ?", upload); }
    String csvOf(String owner) { return "start_s,end_s,label\n0.000,30.000,썰기\n30.000,60.000,볶기\n"; }

    // ---------- 1. registration ----------
    @Test @Order(1) void registrationChecksTheRecordTheConsentAndWhoOwnsTheUpload() throws Exception {
        for (String u : List.of("u1", "u2")) assertEquals(201, http(u, "POST", "/users", Map.of("nickname", "사람" + u)).code());
        UUID mine = fake("u1", "finalized", bytes(1, 5000));
        Reply none = register("u1", "none", mine);
        assertEquals(404, none.code()); assertEquals("record_not_found", error(none));
        record("u1", "a1", false);
        Reply off = register("u1", "a1", mine);
        assertEquals(409, off.code()); assertEquals("consent_off", error(off), "the latest consent must be yes");
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", true)).code());
        assertEquals("upload_not_found", error(register("u1", "a1", UUID.randomUUID())));
        assertEquals("upload_not_found", error(register("u1", "a1", fake("u2", "finalized", bytes(2, 100)))), "somebody else's upload looks like no upload");
        UUID gone = fake("u1", "finalized", bytes(3, 100)); uploads.get(gone).purged = true;
        assertEquals("upload_not_found", error(register("u1", "a1", gone)));
        assertEquals(400, http("u1", "PUT", "/records/a1/video", Map.of()).code());
        assertEquals("record_not_found", error(register("u2", "a1", mine)), "another person's record");

        Reply ok = register("u1", "a1", mine);
        assertEquals(200, ok.code(), String.valueOf(ok.body()));
        assertEquals("finalized", ok.body().path("state").asText()); assertEquals(5000, ok.body().path("size_bytes").asInt()); assertEquals(sha(bytes(1, 5000)), ok.body().path("sha256").asText());
        assertNotNull(video(mine).get("finalized_at"), "request-service said it is finished");
        assertEquals(200, register("u1", "a1", mine).code(), "again: nothing changes");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.record_video WHERE upload_id = ?", Integer.class, mine));
        record("u1", "a2", true);
        assertEquals("upload_in_use", error(register("u1", "a2", mine)), "one upload belongs to one record");

        // a newer upload for the same record replaces the older one, which is deleted from request-service at once
        UUID newer = fake("u1", "receiving", bytes(4, 7000));
        assertEquals(200, register("u1", "a1", newer).code());
        assertTrue(uploads.get(mine).purged, "the replaced upload was deleted");
        assertEquals("superseded", video(mine).get("purge_reason"));
        assertNotNull(video(mine).get("purged_at")); assertNull(video(newer).get("finalized_at"), "still being uploaded");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id = ?::uuid AND superseded_at IS NULL AND purged_at IS NULL",
            Integer.class, sql.queryForObject("SELECT r.id::text FROM app_service.record r WHERE r.client_id = 'a1'", String.class)));
        // withdrawing deletes the video that was still being uploaded just the same
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", false)).code());
        assertTrue(uploads.get(newer).purged); assertEquals("consent_off", video(newer).get("purge_reason"));
        // the app can then send it again: a new upload, registered after consenting again
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", true)).code());
        assertEquals("upload_not_found", error(register("u1", "a1", newer)), "the deleted upload is not revived");
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", false)).code());
    }

    // ---------- 2. export ----------
    UUID a;                 // the record that gets exported
    byte[] aVideo = bytes(10, 300_000);
    String aId;
    UUID aUpload;

    @Test @Order(2) void anExportHoldsVideoStepsAndManifestAndRecordsEveryItem() throws Exception {
        aId = record("u1", "exp1", true);
        aUpload = fake("u1", "finalized", aVideo);
        assertEquals(200, register("u1", "exp1", aUpload).code());
        record("u1", "exp2", true);                                              // B: the upload never finished
        assertEquals(200, register("u1", "exp2", fake("u1", "receiving", bytes(11, 1000))).code());
        String cId = record("u2", "exp3", true);                                 // C: consent withdrawn before the export
        UUID cUpload = fake("u2", "finalized", bytes(12, 1000));
        assertEquals(200, register("u2", "exp3", cUpload).code());
        assertEquals(200, http("u2", "PUT", "/records/exp3/consent", Map.of("train", false)).code());
        record("u2", "exp4", true);                                              // D: no video at all
        String eId = record("u2", "exp5", true);                                 // E: the stored bytes are not the declared ones
        UUID eUpload = UUID.randomUUID(); byte[] declared = bytes(13, 2000), damaged = declared.clone(); damaged[7] ^= 1;
        uploads.put(eUpload, new Fake("u2", "finalized", declared, damaged));
        assertEquals(200, register("u2", "exp5", eUpload).code());

        // refused places: outside the export root, the root itself, a folder that is not empty
        IOException outside = assertThrows(IOException.class, () -> exporter.export(tmp.resolve("elsewhere"), "video_delivery", "test"));
        assertTrue(outside.getMessage().contains("below"), outside.getMessage());
        assertThrows(IOException.class, () -> exporter.export(exportRoot, "video_delivery", "test"));
        Path used = Files.createDirectories(exportRoot.resolve("used")); Files.writeString(used.resolve("x"), "x");
        assertThrows(IOException.class, () -> exporter.export(used, "video_delivery", "test"));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.export_batch WHERE kind = 'candidate_video'", Integer.class), "refused exports leave no batch");

        Path dir = exportRoot.resolve("first");
        assertEquals(1, exporter.export(dir, "video_delivery", "test"), "only the consented record with a finished, intact video");
        UUID batch = exporter.lastBatch;
        var files = VideoExport.files(dir);
        assertEquals(java.util.Set.of(aId + ".csv", aId + ".mp4", "manifest.csv"), files.keySet(), "no half copies, nothing of B, C, D or E");
        assertArrayEquals(aVideo, files.get(aId + ".mp4"), "the original video, byte for byte");
        assertEquals(csvOf("u1"), new String(files.get(aId + ".csv"), StandardCharsets.UTF_8), "the team's step CSV");
        String[] manifest = new String(files.get("manifest.csv"), StandardCharsets.UTF_8).split("\n");
        assertEquals(2, manifest.length);
        assertTrue(manifest[0].endsWith(",csv,csv_sha256,video,video_sha256,video_bytes"), manifest[0]);
        assertTrue(manifest[1].startsWith(aId + ","), manifest[1]);
        assertTrue(manifest[1].endsWith("," + aId + ".mp4," + sha(aVideo) + "," + aVideo.length), manifest[1]);
        assertTrue(manifest[1].contains("," + aId + ".csv," + sha(files.get(aId + ".csv")) + ","), "the CSV hash is in the manifest");
        assertEquals(2, exporter.lastSkipped.size(), exporter.lastSkipped.toString());
        assertTrue(exporter.lastSkipped.stream().anyMatch(s -> s.contains("not finished")));
        assertTrue(exporter.lastSkipped.stream().anyMatch(s -> s.startsWith(eId) && s.contains("sha256")), "damaged bytes are never delivered");

        JsonNode b = http("boss", "GET", "/admin/exports/" + batch, null).body();
        assertEquals("candidate_video", b.path("kind").asText()); assertEquals("complete", b.path("state").asText()); assertEquals(2, b.path("item_count").asInt());
        assertEquals(dir.toAbsolutePath().normalize().toString(), b.path("destination").asText(), "where the copies live: the sweep deletes them from here");
        assertEquals(CandidateExport.sha256(files.get("manifest.csv")), b.path("manifest_sha256").asText());
        assertEquals(List.of(aId + ".csv", aId + ".mp4"), b.path("items").valueStream().map(i -> i.path("item_ref").asText()).toList());
        for (JsonNode i : b.path("items")) { assertEquals(1, i.path("consent_seq").asInt()); assertEquals("present", i.path("copy_state").asText()); assertTrue(i.path("server_deleted_at").isNull()); }
        assertFalse(b.toString().contains(cId), "withdrawn before the export: not in the batch");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id = ? AND record_id <> ?::uuid", Integer.class, batch, aId), "left-out records have no items");
        assertNotNull(video(aUpload).get("finalized_at"));
        // the same video is not exported twice
        assertEquals(0, exporter.export(exportRoot.resolve("second"), "video_delivery", "test"), "A is in an earlier export, B and E are still not deliverable");
    }

    // ---------- 3. withdrawal after the export ----------
    @Test @Order(3) void withdrawingConsentDeletesTheServerCopiesAtOnce() throws Exception {
        assertEquals(200, http("u1", "PUT", "/records/exp1/consent", Map.of("train", false)).code());
        assertTrue(uploads.get(aUpload).purged, "deleted from request-service before the answer returned");
        Map<String, Object> v = video(aUpload);
        assertEquals("consent_off", v.get("purge_reason")); assertNotNull(v.get("purged_at"));
        Path dir = exportRoot.resolve("first");
        assertFalse(Files.exists(dir.resolve(aId + ".mp4")), "the video copy in the export folder is gone");
        assertTrue(Files.exists(dir.resolve(aId + ".csv")), "the step list is not a video; the existing exclude policy covers it");
        assertNotNull(sql.queryForMap("SELECT server_deleted_at FROM app_service.export_item WHERE item_ref = ?", aId + ".mp4").get("server_deleted_at"));
        assertNull(sql.queryForMap("SELECT server_deleted_at FROM app_service.export_item WHERE item_ref = ?", aId + ".csv").get("server_deleted_at"));
        // what already left the server is the operator's to ask back: both items are listed, still "present"
        JsonNode n = http("boss", "GET", "/admin/exports/action-needed", null).body();
        assertEquals(2, n.path("count").asInt(), n.toString());
        for (JsonNode r : n.path("rows")) { assertEquals("consent_off", r.path("now_state").asText()); assertEquals("present", r.path("copy_state").asText()); }
        // consenting again does not bring the old upload back; a new upload is needed
        assertEquals(200, http("u1", "PUT", "/records/exp1/consent", Map.of("train", true)).code());
        assertEquals("upload_not_found", error(register("u1", "exp1", aUpload)));
    }

    // ---------- 4. thirty days after the export ----------
    @Test @Order(4) void thirtyDaysAfterTheExportBothCopiesGo() throws Exception {
        String fId = record("u1", "f1", true), gId = record("u1", "g1", true);
        UUID fUp = fake("u1", "finalized", bytes(20, 20_000)), gUp = fake("u1", "finalized", bytes(21, 20_000));
        assertEquals(200, register("u1", "f1", fUp).code());
        Path fDir = exportRoot.resolve("f");
        assertEquals(1, exporter.export(fDir, "video_delivery", "test")); UUID fBatch = exporter.lastBatch;
        assertEquals(200, register("u1", "g1", gUp).code());
        Path gDir = exportRoot.resolve("g");
        assertEquals(1, exporter.export(gDir, "video_delivery", "test")); UUID gBatch = exporter.lastBatch;
        assertTrue(Files.exists(fDir.resolve(fId + ".mp4")) && Files.exists(gDir.resolve(gId + ".mp4")));
        assertEquals(0, retention.sweep(), "nothing is due on the day of the export");

        // the clock of the 30 days starts at the export, which comes after the registration: move both back in time together
        sql.update("UPDATE app_service.record_video SET registered_at = clock_timestamp() - interval '40 days' WHERE upload_id IN (?, ?)", fUp, gUp);
        sql.update("UPDATE app_service.export_batch SET exported_at = clock_timestamp() - interval '31 days' WHERE id = ?", fBatch);
        sql.update("UPDATE app_service.export_batch SET exported_at = clock_timestamp() - interval '29 days' WHERE id = ?", gBatch);
        assertEquals(2, retention.sweep(), "F: the upload in request-service and the copy in its folder");
        assertTrue(uploads.get(fUp).purged); assertFalse(uploads.get(gUp).purged, "29 days are not 30");
        assertEquals("delivered_30d", video(fUp).get("purge_reason")); assertNull(video(gUp).get("purged_at"));
        assertFalse(Files.exists(fDir.resolve(fId + ".mp4"))); assertTrue(Files.exists(fDir.resolve(fId + ".csv")), "only videos are deleted on a timer");
        assertTrue(Files.exists(gDir.resolve(gId + ".mp4")));
        assertEquals(0, retention.sweep(), "nothing left to do for F; repeating is harmless");

        sql.update("UPDATE app_service.export_batch SET exported_at = clock_timestamp() - interval '31 days' WHERE id = ?", gBatch);
        assertEquals(2, retention.sweep());
        assertTrue(uploads.get(gUp).purged); assertFalse(Files.exists(gDir.resolve(gId + ".mp4")));
        assertEquals("delivered_30d", video(gUp).get("purge_reason"));
    }

    // ---------- 5. account deletion ----------
    @Test @Order(5) void deletingTheAccountDeletesTheVideos() throws Exception {
        assertEquals(201, http("u3", "POST", "/users", Map.of("nickname", "사람u3")).code());
        record("u3", "d1", true);
        UUID up = fake("u3", "finalized", bytes(30, 4000));
        assertEquals(200, register("u3", "d1", up).code());
        assertEquals(204, http("u3", "DELETE", "/me", null).code());
        assertTrue(uploads.get(up).purged, "the person's video went with the account");
        assertEquals("record_deleted", video(up).get("purge_reason"));
    }

    // ---------- 6. request-service down ----------
    @Test @Order(6) void ifRequestServiceIsDownTheWithdrawalStandsAndTheDeletionIsRetried() throws Exception {
        record("u1", "h1", true);
        UUID up = fake("u1", "finalized", bytes(40, 3000));
        assertEquals(200, register("u1", "h1", up).code());
        down.set(true);
        assertEquals(200, http("u1", "PUT", "/records/h1/consent", Map.of("train", false)).code(), "the person's withdrawal never fails because of the other service");
        assertFalse(uploads.get(up).purged);
        assertNull(video(up).get("purged_at"), "not marked: it was not deleted");
        assertEquals(0, retention.sweep());
        down.set(false);
        assertEquals(1, retention.sweep());
        assertTrue(uploads.get(up).purged); assertEquals("consent_off", video(up).get("purge_reason"));
        // the question to request-service fails the same way: registering says so instead of guessing
        down.set(true);
        record("u1", "h2", true);
        Reply r = register("u1", "h2", fake("u1", "finalized", bytes(41, 100)));
        assertEquals(502, r.code()); assertEquals("request_service_unreachable", error(r));
        down.set(false);
    }

    // ---------- 7. uploads nobody finished ----------
    @Test @Order(7) void anUploadThatNeverFinishedIsDroppedButOneThatDidIsKept() throws Exception {
        record("u1", "ab1", true); record("u1", "ab2", true);
        UUID unfinished = fake("u1", "receiving", bytes(50, 3000)), finished = fake("u1", "receiving", bytes(51, 3000));
        assertEquals(200, register("u1", "ab1", unfinished).code()); assertEquals(200, register("u1", "ab2", finished).code());
        assertEquals(0, retention.sweep(), "inside the grace period");
        sql.update("UPDATE app_service.record_video SET registered_at = clock_timestamp() - interval '3 days' WHERE upload_id IN (?, ?)", unfinished, finished);
        uploads.get(finished).state = "finalized";   // the phone finished it; nobody told this service
        assertEquals(1, retention.sweep());
        assertTrue(uploads.get(unfinished).purged); assertEquals("abandoned", video(unfinished).get("purge_reason"));
        assertFalse(uploads.get(finished).purged); assertNotNull(video(finished).get("finalized_at"), "found out that it was finished"); assertNull(video(finished).get("purged_at"));
        assertEquals(0, retention.sweep());
    }

    // ---------- units ----------
    @Test @Order(8) void withoutTheKeyTheFeatureIsOffAndSaysSo() {
        var off = new VideoApi(null, null, new VideoStore("", ""), null, null);
        var e = assertThrows(Reward.Refusal.class, () -> off.register("u1", "a1", new VideoApi.VideoIn(UUID.randomUUID())));
        assertEquals(503, e.status.value()); assertEquals("video_delivery_off", e.code);
        assertFalse(new VideoStore("http://127.0.0.1:1", "").configured(), "a key is needed as well as an address");
        assertFalse(new VideoStore("", "k").configured());
        assertTrue(new VideoStore("http://127.0.0.1:1/", "k").configured());
    }

    @Test @Order(9) void theSweepOnlyEverTouchesUuidNamedVideosInsideTheExportRoot() throws Exception {
        Path root = tmp.resolve("unit-root");
        var r = new VideoRetention(null, null, 30, 2, root.toString());
        String ok = UUID.randomUUID() + ".mp4";
        assertEquals(root.resolve("batch").resolve(ok).toAbsolutePath().normalize(), r.copyPath(root.resolve("batch").toString(), ok));
        assertNull(r.copyPath(root.toString(), ok), "the root itself is not a batch folder");
        assertNull(r.copyPath(tmp.resolve("elsewhere").toString(), ok));
        assertNull(r.copyPath(root.resolve("..").resolve("elsewhere").toString(), ok), "a .. that leaves the root");
        assertNull(r.copyPath(root.getParent().toString(), ok), "a parent of the root");
        for (String bad : List.of("../" + ok, "a.mp4", ok + ".part", "manifest.csv", ok.replace(".mp4", ".csv"), UUID.randomUUID().toString().toUpperCase() + ".mp4", "/" + ok))
            assertNull(r.copyPath(root.resolve("batch").toString(), bad), bad);
        assertNull(new VideoRetention(null, null, 30, 2, "").copyPath(root.resolve("batch").toString(), ok), "no root configured: nothing may be deleted");
        // a link inside the root that points outside is not followed
        Path outside = Files.createDirectories(tmp.resolve("outside")), inside = Files.createDirectories(root.resolve("real"));
        try { Files.createSymbolicLink(root.resolve("link"), outside); }
        catch (IOException | UnsupportedOperationException | SecurityException e) { Assumptions.abort("no symbolic links here: " + e); }
        assertNull(r.copyPath(root.resolve("link").toString(), ok), "a link that leaves the root");
        assertNotNull(r.copyPath(inside.toString(), ok));
    }

    // ---------- 10. deleting one record (S15P31E109-639) ----------
    @Test @Order(10) void deletingARecordDeletesItsServerVideoAtOnceAndNoMoreCanBeAdded() throws Exception {
        assertEquals(201, http("u4", "POST", "/users", Map.of("nickname", "사람u4")).code());
        record("u4", "k1", true);
        UUID up = fake("u4", "finalized", bytes(60, 4000));
        assertEquals(200, register("u4", "k1", up).code());
        assertEquals(204, http("u4", "DELETE", "/records/k1", null).code());
        assertTrue(uploads.get(up).purged, "the video went with the record, before the answer returned (the phone on which the record was deleted need not have known of it)");
        assertEquals("consent_off", video(up).get("purge_reason"), "the deletion takes the consent back first");
        // nothing new can be attached to a deleted record, and the consent cannot be given again
        Reply more = register("u4", "k1", fake("u4", "finalized", bytes(61, 100)));
        assertEquals(409, more.code()); assertEquals("consent_off", error(more));
        assertEquals(404, http("u4", "PUT", "/records/k1/consent", Map.of("train", true)).code());
        // a record the server never received has no video to find
        assertEquals(204, http("u4", "DELETE", "/records/never", null).code());
        assertEquals("record_not_found", error(register("u4", "never", fake("u4", "finalized", bytes(62, 100)))));
        assertEquals(0, retention.sweep(), "nothing is left to delete");
    }
}
