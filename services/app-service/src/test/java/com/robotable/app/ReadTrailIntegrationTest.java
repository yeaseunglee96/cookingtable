package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 판독 1회 ID (S15P31E109-526) end to end: real HTTP, Flyway V1~V13, disposable PostgreSQL 16, a stand-in model.
 * One reading → its read_id → the draft the app registered → step revisions and ratings pointing at it → the operator trail,
 * then consent off and account deletion.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ReadTrailIntegrationTest {
    static final String ANSWERED = "claude-sonnet-5-5-20261101";   // what the API says answered (differs from the setting)
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    final AtomicBoolean blind = new AtomicBoolean(false);   // true: the model sees nothing (an unread reading)
    record Reply(int code, JsonNode body) {}
    String readA, readB, readC;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE read_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/read_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss",
            "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent", "--READ_PER_USER_DAY=10");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            if (!images.isEmpty()) {
                if (blind.get()) return new StepReader.Answer("I cannot see the frames.", 100, 5, 0, ANSWERED);
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < 30; t += 3) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t)
                    .append(",\"verb\":\"").append(t < 15 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, ANSWERED);
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, ANSWERED);
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":15},{\"step\":\"stir onion\",\"start\":15,\"end\":30}]}", 90, 40, 0, ANSWERED);
        });
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    // POST /read/steps with ten frames, one every 3 seconds, of a 30-second video
    Reply read(String owner, String recordId) throws Exception {
        var im = new java.awt.image.BufferedImage(64, 36, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var bo = new ByteArrayOutputStream(); javax.imageio.ImageIO.write(im, "jpg", bo);
        byte[] jpg = bo.toByteArray();
        var body = new ByteArrayOutputStream();
        java.util.function.Consumer<String> w = s -> body.writeBytes(s.getBytes(StandardCharsets.UTF_8));
        for (int t = 0; t < 30; t += 3) {
            w.accept("--x\r\nContent-Disposition: form-data; name=\"t\"\r\n\r\n" + t + "\r\n");
            w.accept("--x\r\nContent-Disposition: form-data; name=\"image\"; filename=\"f" + t + ".jpg\"\r\nContent-Type: image/jpeg\r\n\r\n");
            body.writeBytes(jpg); w.accept("\r\n");
        }
        w.accept("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n30\r\n");
        w.accept("--x\r\nContent-Disposition: form-data; name=\"dish\"\r\n\r\n양파볶음\r\n");
        if (recordId != null) w.accept("--x\r\nContent-Disposition: form-data; name=\"record_id\"\r\n\r\n" + recordId + "\r\n");
        w.accept("--x--\r\n");
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", owner)
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(),
            HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    static List<Map<String, Object>> draft(Object a, Object b) {
        return List.of(Map.of("label", "양파 썰기", "start_s", 0, "end_s", a), Map.of("label", "양파 볶기", "start_s", a, "end_s", b));
    }
    static Map<String, Object> draftIn(List<Map<String, Object>> steps) { return Map.of("steps", steps, "postprocess_version", "readsteps@2026-11-09"); }
    static HashMap<String, Object> rating(String id) {
        var m = new HashMap<String, Object>();
        m.put("client_rating_id", id); m.put("score", 4); m.put("scale", 5); m.put("rated_at", "2026-11-09T17:00:00+09:00");
        return m;
    }

    @Test @Order(1) void aReadingGetsAnIdAndKeepsWhatActuallyAnswered() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "양파왕")).code());
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "남의판독")).code());
        assertEquals(200, http("u1", "PUT", "/records/r1", Map.of("dish", "양파볶음", "recorded_on", "2026-11-09", "duration_s", 30)).code());
        assertEquals(200, http("u1", "PUT", "/records/r2", Map.of("dish", "다른 요리", "recorded_on", "2026-11-09", "duration_s", 30)).code());
        Reply r = read("u1", "r1");
        assertEquals(200, r.code(), String.valueOf(r.body()));
        assertTrue(r.body().path("ok").asBoolean());
        readA = r.body().path("read_id").asText();
        assertEquals(36, readA.length());
        assertEquals(ANSWERED, r.body().path("model").asText(), "the model that answered, not the setting");
        assertEquals("claude-sonnet-5-5", r.body().path("requested_model").asText());
        assertEquals("402-v4f-e3", r.body().path("prompt_version").asText());
        assertTrue(r.body().path("prompt_sha256").asText().matches("[0-9a-f]{64}"));
        assertEquals("ok", sql.queryForObject("SELECT state FROM app_service.step_read WHERE id = ?::uuid", String.class, readA));
        assertEquals(3, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id = ?::uuid AND model = ?", Integer.class, readA, ANSWERED),
            "read, recipe and ko calls all point at the reading");
        blind.set(true);
        Reply b = read("u1", "r1");
        blind.set(false);
        assertFalse(b.body().path("ok").asBoolean());
        assertEquals("unread", b.body().path("reason").asText());
        readB = b.body().path("read_id").asText();
        assertEquals("unread", sql.queryForObject("SELECT state FROM app_service.step_read WHERE id = ?::uuid", String.class, readB), "a failed reading is kept too");
        readC = read("u1", "r1").body().path("read_id").asText();   // a reading the app never registers a draft for
    }

    @Test @Order(2) void theDraftIsRegisteredOnceAndOnlyByItsOwner() throws Exception {
        Reply first = http("u1", "POST", "/reads/" + readA + "/draft", draftIn(draft(15, 30)));
        assertEquals(201, first.code(), String.valueOf(first.body()));
        assertFalse(first.body().path("duplicate").asBoolean());
        Reply again = http("u1", "POST", "/reads/" + readA + "/draft", draftIn(draft(15.0, 30.00)));
        assertEquals(200, again.code(), "the same draft sent again (15 and 15.0 are the same)");
        assertTrue(again.body().path("duplicate").asBoolean());
        assertEquals(first.body().path("steps_sha256").asText(), again.body().path("steps_sha256").asText());
        assertEquals(409, http("u1", "POST", "/reads/" + readA + "/draft", draftIn(draft(12, 30))).code(), "a different draft is refused");
        assertEquals(404, http("u2", "POST", "/reads/" + readA + "/draft", draftIn(draft(15, 30))).code(), "someone else's reading");
        assertEquals(404, http("u1", "POST", "/reads/00000000-0000-0000-0000-000000000000/draft", draftIn(draft(15, 30))).code());
        assertEquals(422, http("u1", "POST", "/reads/" + readB + "/draft", draftIn(draft(15, 30))).code(), "an unread reading has no draft");
        assertEquals(422, http("u1", "POST", "/reads/" + readC + "/draft", draftIn(draft(15, 99))).code(), "past the end of the video");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.step_read_draft", Integer.class));
        assertThrows(Exception.class, () -> sql.update("UPDATE app_service.step_read_draft SET postprocess_version = 'x'"), "the draft cannot be changed");
    }

    @Test @Order(3) void stepsAndRatingsPointAtTheReadingAndTakeItsConditions() throws Exception {
        var steps = List.of(Map.of("label", "양파 썰기", "start_s", 0, "end_s", 12, "edited", true), Map.of("label", "양파 볶기", "start_s", 12, "end_s", 30));
        var in = new HashMap<String, Object>(Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps, "confirm_mode", "step"));
        in.put("read_id", readC);
        assertEquals(422, http("u1", "POST", "/records/r1/steps", in).code(), "a reading without a registered draft");
        in.put("read_id", readA);
        assertEquals(422, http("u1", "POST", "/records/r2/steps", in).code(), "the reading was made for record r1");
        assertEquals(200, http("u2", "PUT", "/records/r9", Map.of("dish", "남의 요리", "recorded_on", "2026-11-09", "duration_s", 30)).code());
        assertEquals(422, http("u2", "POST", "/records/r9/steps", in).code(), "u1's reading cannot be borrowed by u2");
        Reply ok = http("u1", "POST", "/records/r1/steps", in);
        assertEquals(201, ok.code(), String.valueOf(ok.body()));
        assertEquals("read:" + ANSWERED, sql.queryForObject("SELECT analyzer FROM app_service.step_revision WHERE read_id = ?::uuid", String.class, readA),
            "the analyzer comes from the reading, not from what the app sent");
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).code());

        var bad = rating("rate-read-0001"); bad.put("read_id", readA); bad.put("draft_steps", draft(10, 30));
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", bad).code(), "draft_steps that differ from the registered draft");
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", rating("rate-none-0001")).code(), "neither read_id nor draft_steps");
        var rt = rating("rate-read-0002"); rt.put("read_id", readA); rt.put("rated_revision", 1); rt.put("model", "made-up-by-the-app");
        Reply rated = http("u1", "POST", "/records/r1/ratings", rt);
        assertEquals(201, rated.code(), String.valueOf(rated.body()));
        Map<String, Object> row = sql.queryForMap("SELECT model, analyzer, prompt_version, pipeline_version, draft_steps::text AS d FROM app_service.result_rating WHERE read_id = ?::uuid", readA);
        assertEquals(ANSWERED, row.get("model"), "the server's record wins over what the app sent");
        assertEquals("402-v4f-e3", row.get("prompt_version"));
        assertEquals("readsteps@2026-11-09", row.get("pipeline_version"));
        assertTrue(row.get("d").toString().contains("양파 썰기"), "the registered draft is stored with the rating");
        assertEquals(readA, http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test")).body().path("rows").get(0).path("read_id").asText());
    }

    @Test @Order(4) void oneReadIdFollowsTheWholeWay() throws Exception {
        assertEquals(403, http("u1", "GET", "/admin/reads/" + readA, null).code());
        JsonNode t = http("boss", "GET", "/admin/reads/" + readA, null).body();
        assertEquals(ANSWERED, t.path("read").path("model").asText());
        assertEquals(3, t.path("read").path("usage").path("calls").asInt());
        assertEquals(2, t.path("draft").path("steps").size());
        assertEquals(1, t.path("revisions").size());
        assertEquals(1, t.path("ratings").size());
        assertTrue(t.path("consent").path("train").asBoolean());
        assertEquals("user_edit_not_reviewed_gt", t.path("label_trust").asText());
        // S15P31E109-530: the rating export above was recorded; the trail shows where this record went and under which consent
        assertEquals(1, t.path("exports").size());
        assertEquals("rating_export", t.path("exports").get(0).path("kind").asText());
        assertEquals("allowed", t.path("exports").get(0).path("now_state").asText());
        assertFalse(t.toString().contains("양파왕") || t.toString().contains("\"u1\""), "no nickname or owner id");
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", false)).code());
        assertFalse(http("boss", "GET", "/admin/reads/" + readA, null).body().path("consent").path("train").asBoolean(), "consent off shows on the trail");
        assertEquals(0, http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test")).body().path("count").asInt(), "and leaves the export");
        assertEquals("consent_off", http("boss", "GET", "/admin/reads/" + readA, null).body().path("exports").get(0).path("now_state").asText(),
            "the copy already handed over is marked: it will be skipped before training");
    }

    @Test @Order(5) void deletingTheAccountRemovesItsReadingsOnly() throws Exception {
        String other = read("u2", null).body().path("read_id").asText();
        assertEquals(204, http("u1", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE id <> ?::uuid", Integer.class, other));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read_draft", Integer.class));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id <> ?::uuid", Integer.class, other));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE id = ?::uuid", Integer.class, other), "u2's reading stays");
        assertEquals(404, http("boss", "GET", "/admin/reads/" + readA, null).code());
    }
}
