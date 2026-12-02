package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.*;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-565 end to end (real HTTP, Flyway, disposable PostgreSQL 16, a stand-in model): one exported rating row tells
 * the conditions of the reading behind it, what the person changed against the draft, where those edits come from, and
 * whether the steps changed again after the rating.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class RatingExportTrailTest {
    static final String ANSWERED = "claude-sonnet-5-5-20261101";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE export_trail");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/export_trail",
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
    /** POST /read/steps with ten frames, one every 3 seconds, of a 30-second video */
    String read(String owner, String recordId) throws Exception {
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
        JsonNode n = json.readTree(r.body());
        assertTrue(n.path("ok").asBoolean(), n.toString());
        return n.path("read_id").asText();
    }
    static Map<String, Object> st(String label, double a, double b) { return Map.of("label", label, "start_s", a, "end_s", b); }
    void record(String id) throws Exception {
        assertEquals(200, http("u1", "PUT", "/records/" + id, Map.of("dish", "양파볶음", "recorded_on", "2026-11-11", "duration_s", 30)).code());
        assertEquals(200, http("u1", "PUT", "/records/" + id + "/consent", Map.of("train", true)).code());
    }
    void steps(String id, int base, String readId, List<Map<String, Object>> steps) throws Exception {
        var in = new HashMap<String, Object>(Map.of("base_revision", base, "analyzer", "app-placeholder", "steps", steps, "confirm_mode", "step"));
        if (readId != null) in.put("read_id", readId);
        Reply r = http("u1", "POST", "/records/" + id + "/steps", in);
        assertEquals(201, r.code(), String.valueOf(r.body()));
    }
    Reply rate(String id, String clientId, Map<String, Object> more) throws Exception {
        var m = new HashMap<String, Object>(Map.of("client_rating_id", clientId, "score", 1, "scale", 2, "rated_at", "2026-11-11T11:00:00+09:00"));
        m.putAll(more);
        Reply r = http("u1", "POST", "/records/" + id + "/ratings", m);
        assertEquals(201, r.code(), String.valueOf(r.body()));
        return r;
    }

    @Test void oneExportedRowTellsTheReadingTheEditsAndWhereTheyCameFrom() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "내보내기")).code());

        // r1: an AI reading; the person moved a boundary, split the second step, renamed and marked the last one, rated, then edited again
        record("r1");
        String readId = read("u1", "r1");
        assertEquals(201, http("u1", "POST", "/reads/" + readId + "/draft",
            Map.of("steps", List.of(st("양파 썰기", 0, 15), st("양파 볶기", 15, 30)), "postprocess_version", "readsteps@2026-11-09")).code());
        var saved = new ArrayList<Map<String, Object>>(List.of(st("양파 썰기", 0, 13), st("양파 볶기", 13, 22)));
        saved.add(Map.of("label", "간 맞추기", "start_s", 22, "end_s", 30, "wrong", true));
        steps("r1", 0, readId, saved);
        String r1 = rate("r1", "rate-r1-00000001", Map.of("read_id", readId, "rated_revision", 1)).body().path("rating_id").asText();
        steps("r1", 1, null, List.of(st("양파 썰기", 0, 13), st("양파 볶기", 13, 30)));

        // r2: no reading and no saved steps at rating time: nothing to compare with
        record("r2");
        String r2 = rate("r2", "rate-r2-00000001", Map.of("draft_steps", List.of(st("썰기", 0, 30)))).body().path("rating_id").asText();

        // r3: an app that does send its edits: they are kept as the app's
        record("r3");
        steps("r3", 0, null, List.of(st("썰기", 0, 10), st("볶기", 10, 30)));
        String r3 = rate("r3", "rate-r3-00000001", Map.of("draft_steps", List.of(st("썰기", 0, 12), st("볶기", 12, 30)), "rated_revision", 1,
            "edits", List.of(Map.of("op", "move", "from_s", 12, "to_s", 10)))).body().path("rating_id").asText();

        Reply ex = http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test-565"));
        assertEquals(200, ex.code(), String.valueOf(ex.body()));
        Map<String, JsonNode> rows = new HashMap<>();
        for (JsonNode n : ex.body().path("rows")) rows.put(n.path("rating_id").asText(), n);
        assertEquals(Set.of(r1, r2, r3), rows.keySet());

        JsonNode a = rows.get(r1);
        assertEquals(readId, a.path("read_id").asText());
        assertEquals("claude-sonnet-5-5", a.path("read_requested_model").asText(), "the setting");
        assertEquals(ANSWERED, a.path("model").asText(), "and the model that actually answered, kept apart");
        assertEquals(10, a.path("read_frames").asInt());
        assertEquals(3, a.path("read_every_s").asInt());
        assertEquals(30, a.path("read_seconds").asInt());
        assertTrue(a.path("read_effort").asText().length() > 0);
        assertTrue(a.path("read_prompt_sha256").asText().matches("[0-9a-f]{64}"));
        assertEquals("ok", a.path("read_state").asText());
        assertEquals(1, a.path("rated_revision").asInt());
        assertEquals(2, a.path("latest_revision").asInt(), "the person changed the steps again after rating");
        assertEquals(0, a.path("edits").size(), "the app sent no edits");
        assertEquals("derived", a.path("edits_source").asText());
        assertEquals("diff-v1", a.path("derived_edits_version").asText());
        List<String> ops = new ArrayList<>(); for (JsonNode e : a.path("derived_edits")) ops.add(e.path("op").asText());
        assertEquals(List.of("move", "split", "rename", "mark_wrong"), ops, a.path("derived_edits").toString());
        assertEquals(15.0, a.path("derived_edits").get(0).path("from_s").asDouble());
        assertEquals(13.0, a.path("derived_edits").get(0).path("to_s").asDouble());
        assertEquals("양파 볶기", a.path("derived_edits").get(2).path("from").asText());
        assertEquals("간 맞추기", a.path("derived_edits").get(2).path("to").asText());

        JsonNode b = rows.get(r2);
        assertEquals("unknown", b.path("edits_source").asText());
        assertTrue(b.path("derived_edits").isNull());
        assertTrue(b.path("read_id").isNull());
        assertTrue(b.path("read_requested_model").isNull(), "no reading, no reading conditions");

        JsonNode c = rows.get(r3);
        assertEquals("app", c.path("edits_source").asText());
        assertTrue(c.path("derived_edits").isNull(), "the app's own edits are not second-guessed");
        assertEquals("move", c.path("edits").get(0).path("op").asText());

        assertEquals(List.of(), sql.queryForList("SELECT * FROM app_service.export_action_needed"), "the export is still recorded as before");
    }
}
