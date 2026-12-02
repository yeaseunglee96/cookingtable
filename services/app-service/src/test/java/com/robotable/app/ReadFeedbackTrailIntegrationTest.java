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

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * V25 end to end (real HTTP, Flyway, disposable PostgreSQL 16, a stand-in model): a reading records its build and its
 * per-second answer, a rating and a piece of content feedback point at steps and seconds, the exports join them under the
 * latest consent, and deleting the account removes the reading log. Older rows stay valid with the new columns empty.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ReadFeedbackTrailIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}
    String readId;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE trail_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/trail_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss",
            "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent", "--READ_PER_USER_DAY=10");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            if (!images.isEmpty()) {
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < 30; t += 3) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t)
                    .append(",\"verb\":\"").append(t < 15 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, "answered-model");
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, "answered-model");
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":15},{\"step\":\"stir onion\",\"start\":15,\"end\":30}]}", 90, 40, 0, "answered-model");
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
        w.accept("--x\r\nContent-Disposition: form-data; name=\"record_id\"\r\n\r\n" + recordId + "\r\n");
        w.accept("--x--\r\n");
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", owner)
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(),
            HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    static List<Map<String, Object>> steps() {
        return List.of(Map.of("label", "양파 썰기", "start_s", 0, "end_s", 15), Map.of("label", "양파 볶기", "start_s", 15, "end_s", 30));
    }
    static HashMap<String, Object> rating(String id) {
        var m = new HashMap<String, Object>();
        m.put("client_rating_id", id); m.put("score", 1); m.put("scale", 2); m.put("rated_at", "2026-11-11T17:00:00+09:00");
        return m;
    }

    @Test @Order(1) void aReadingKeepsItsBuildAndItsAnswer() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "양파왕")).code());
        assertEquals(200, http("u1", "PUT", "/records/r1", Map.of("dish", "양파볶음", "recorded_on", "2026-11-11", "duration_s", 30)).code());
        Reply r = read("u1", "r1");
        assertEquals(200, r.code(), String.valueOf(r.body()));
        readId = r.body().path("read_id").asText();
        var row = sql.queryForMap("SELECT adapter, frame_width_px, build_id FROM app_service.step_read WHERE id = ?::uuid", readId);
        assertEquals("none", row.get("adapter"));
        assertEquals(448, row.get("frame_width_px"));
        assertTrue(((String) row.get("build_id")).matches("[0-9a-f]{16}"));
        var log = sql.queryForMap("SELECT seconds::text AS seconds, recipe::text AS recipe, ko::text AS ko, ingredients FROM app_service.step_read_log WHERE read_id = ?::uuid", readId);
        JsonNode seconds = json.readTree((String) log.get("seconds"));
        assertEquals(10, seconds.size());
        assertEquals("cut", seconds.get(0).path("verb").asText());
        assertEquals("onion", seconds.get(0).path("object").asText());
        assertEquals(2, json.readTree((String) log.get("recipe")).size());
        assertEquals(2, json.readTree((String) log.get("ko")).size());
        assertNull(log.get("ingredients"));   // today's reading makes no ingredient list: not made, not empty
        assertThrows(Exception.class, () -> sql.update("UPDATE app_service.step_read_log SET ko = '[]' WHERE read_id = ?::uuid", readId));
    }

    @Test @Order(2) void aRatingPointsAtStepsAndSeconds() throws Exception {
        assertEquals(201, http("u1", "POST", "/reads/" + readId + "/draft", Map.of("steps", steps(), "postprocess_version", "readsteps@2026-11-11")).code());
        var save = new HashMap<String, Object>(Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps(), "confirm_mode", "all"));
        save.put("read_id", readId);
        Reply saved = http("u1", "POST", "/records/r1/steps", save);
        assertTrue(saved.code() / 100 == 2, String.valueOf(saved.body()));

        var outside = rating("rate-outside-1"); outside.put("read_id", readId); outside.put("rated_revision", 1);
        outside.put("problem_steps", List.of(Map.of("index", 1, "start_s", 15, "end_s", 99)));
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", outside).code());

        var in = rating("rate-problem-1"); in.put("read_id", readId); in.put("rated_revision", 1);
        in.put("problem_steps", List.of(Map.of("index", 1, "start_s", 15, "end_s", 30)));
        assertEquals(201, http("u1", "POST", "/records/r1/ratings", in).code());

        var plain = rating("rate-plain-1"); plain.put("read_id", readId); plain.put("rated_revision", 1);
        assertEquals(201, http("u1", "POST", "/records/r1/ratings", plain).code());
        assertNull(sql.queryForObject("SELECT problem_steps::text FROM app_service.result_rating WHERE client_rating_id = 'rate-plain-1'", String.class));
    }

    @Test @Order(3) void exportsFollowConsentAndCarryTheBuild() throws Exception {
        var fb = new HashMap<String, Object>(Map.of("client_feedback_id", "cf-trail-1", "channel", "video", "verdict", "bad",
            "reasons", List.of("cut_wrong"), "step_indexes", List.of(1), "rated_at", "2026-11-11T17:05:00+09:00"));
        assertEquals(201, http("u1", "POST", "/records/r1/content-feedback", fb).code());

        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback_export", Integer.class));   // no consent yet
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).code());

        var f = sql.queryForMap("SELECT step_ranges::text AS ranges, read_build_id, read_log_seconds::text AS seconds FROM app_service.content_feedback_export");
        JsonNode range = json.readTree((String) f.get("ranges")).get(0);
        assertEquals(1, range.path("index").asInt());
        assertEquals(15, range.path("start_s").asInt());
        assertEquals(30, range.path("end_s").asInt());
        assertTrue(((String) f.get("read_build_id")).matches("[0-9a-f]{16}"));
        assertEquals(10, json.readTree((String) f.get("seconds")).size());

        Reply out = http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://test/trail"));
        assertEquals(200, out.code(), String.valueOf(out.body()));
        JsonNode rows = out.body().path("rows");
        assertEquals(2, rows.size());
        JsonNode pointed = null;
        for (JsonNode r : rows) if (r.path("problem_steps").isArray()) pointed = r;
        assertNotNull(pointed);
        assertEquals(15, pointed.path("problem_steps").get(0).path("start_s").asInt());
        assertEquals("none", pointed.path("read_adapter").asText());
        assertEquals(448, pointed.path("read_frame_width_px").asInt());
        assertEquals("cut", pointed.path("read_log_seconds").get(0).path("verb").asText());

        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", false)).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback_export", Integer.class));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.rating_export", Integer.class));
    }

    @Test @Order(4) void deletingTheAccountRemovesTheReadingLog() throws Exception {
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.step_read_log", Integer.class));
        assertEquals(204, http("u1", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read_log", Integer.class));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class));
    }
}
