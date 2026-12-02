package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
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

/** App rating modal results end to end (S15P31E109-516): real HTTP, Flyway V1~V12, disposable PostgreSQL 16. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class RatingIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE rating_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/rating_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    static List<Map<String, Object>> draft() {
        return List.of(Map.of("label", "재료 손질", "start_s", 0, "end_s", 50), Map.of("label", "볶기", "start_s", 50, "end_s", 170),
            Map.of("label", "담기", "start_s", 170, "end_s", 240));
    }
    static HashMap<String, Object> rating(String id) {
        var m = new HashMap<String, Object>();
        m.put("client_rating_id", id); m.put("score", 4); m.put("scale", 5); m.put("reasons", List.of("boundary_late"));
        m.put("comment", "볶기가 조금 늦게 끝나요"); m.put("rated_at", "2026-11-09T11:30:00+09:00"); m.put("rated_revision", 1);
        m.put("draft_steps", draft());
        m.put("edits", List.of(Map.of("op", "move", "index", 1, "end_s_from", 170, "end_s_to", 160), Map.of("op", "rename", "index", 0, "from", "재료 손질", "to", "손질")));
        m.put("analyzer", "read:claude"); m.put("model", "claude-sonnet-5-5"); m.put("prompt_version", "402-v4f-e3"); m.put("pipeline_version", "s1s4:2026-11-09");
        m.put("app_version", "1.4.0");
        return m;
    }

    @Test @Order(1) void aRatingIsKeptAsGivenOnce() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리왕")).code());
        assertEquals(200, http("u1", "PUT", "/records/r1", Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-09", "duration_s", 240, "share_mark", true)).code());
        var steps = List.of(Map.of("label", "손질", "start_s", 0, "end_s", 50, "edited", true), Map.of("label", "볶기", "start_s", 50, "end_s", 160, "edited", true),
            Map.of("label", "담기", "start_s", 160, "end_s", 240));
        assertEquals(201, http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps, "confirm_mode", "step")).code());
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).code());
        Reply r = http("u1", "POST", "/records/r1/ratings", rating("rate-0001-abc"));
        assertEquals(201, r.code(), String.valueOf(r.body()));
        assertTrue(r.body().path("train_consent_at_rating").asBoolean(), "the consent at rating time is kept");
        assertFalse(r.body().path("duplicate").asBoolean());
        Reply again = http("u1", "POST", "/records/r1/ratings", rating("rate-0001-abc"));
        assertEquals(200, again.code());
        assertTrue(again.body().path("duplicate").asBoolean(), "sending the same rating again keeps one row");
        assertEquals(r.body().path("rating_id").asText(), again.body().path("rating_id").asText());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.result_rating", Integer.class));
        assertEquals("app_user_rating", sql.queryForObject("SELECT source FROM app_service.result_rating", String.class));
        JsonNode mine = http("u1", "GET", "/records/r1/ratings", null).body();
        assertEquals(1, mine.size());
        assertEquals("boundary_late", mine.get(0).path("reasons").get(0).asText());
    }

    @Test @Order(2) void wrongInputIsRefused() throws Exception {
        var over = rating("rate-bad-0001"); over.put("score", 6);
        assertEquals(400, http("u1", "POST", "/records/r1/ratings", over).code(), "score above 5");
        var scale = rating("rate-bad-0002"); scale.put("scale", 2); scale.put("score", 3);
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", scale).code(), "score above its scale");
        var order = rating("rate-bad-0003"); order.put("draft_steps", List.of(Map.of("label", "a", "start_s", 100, "end_s", 150), Map.of("label", "b", "start_s", 10, "end_s", 20)));
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", order).code(), "draft out of order");
        var outside = rating("rate-bad-0004"); outside.put("draft_steps", List.of(Map.of("label", "a", "start_s", 0, "end_s", 400)));
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", outside).code(), "draft past the video");
        var op = rating("rate-bad-0005"); op.put("edits", List.of(Map.of("op", "teleport")));
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", op).code(), "unknown edit");
        var rev = rating("rate-bad-0006"); rev.put("rated_revision", 9);
        assertEquals(422, http("u1", "POST", "/records/r1/ratings", rev).code(), "no such step revision");
        var reason = rating("rate-bad-0007"); reason.put("reasons", List.of("Bad Reason"));
        assertEquals(400, http("u1", "POST", "/records/r1/ratings", reason).code(), "reason codes are lower-case codes");
        assertEquals(404, http("u1", "POST", "/records/nope/ratings", rating("rate-bad-0008")).code());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.result_rating", Integer.class), "nothing refused was stored");
        assertThrows(Exception.class, () -> sql.update("UPDATE app_service.result_rating SET score = 1"), "a kept rating cannot be changed");
    }

    @Test @Order(3) void theExportFollowsTheLatestConsentAndSaysItIsNotReviewedTruth() throws Exception {
        var noRev = rating("rate-0002-xyz"); noRev.remove("rated_revision"); noRev.put("score", 2); noRev.put("scale", 2); noRev.put("rated_at", "2026-11-09T11:40:00+09:00");
        assertEquals(201, http("u1", "POST", "/records/r1/ratings", noRev).code());
        assertEquals(403, http("u1", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test")).code(), "operators only");
        JsonNode ex = http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test")).body();
        assertEquals(2, ex.path("count").asInt());
        assertEquals("user_rating_not_reviewed_gt", ex.path("label_trust").asText());
        JsonNode first = ex.path("rows").get(0);
        assertEquals("user_rating_not_reviewed_gt", first.path("label_trust").asText());
        assertEquals(3, first.path("draft_steps").size(), "the draft shown before edits");
        assertEquals("손질", first.path("final_steps").get(0).path("label").asText(), "the confirmed result it rated");
        assertEquals("move", first.path("edits").get(0).path("op").asText());
        assertEquals("claude-sonnet-5-5", first.path("model").asText());
        assertTrue(first.path("owner_id").isMissingNode() && first.path("nickname").isMissingNode(), "no person-identifying values");
        assertTrue(ex.path("rows").get(1).path("final_steps").isNull(), "a rating without a revision has no final steps");
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", false)).code());
        assertEquals(0, http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test")).body().path("count").asInt(), "consent off: out of the next export");
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).code());
        assertEquals(2, http("boss", "POST", "/admin/ratings/export", Map.of("destination", "s3://robotable-train/test", "since", "2026-11-09T02:00:00Z")).body().path("count").asInt());
    }

    @Test @Order(4) void deletingTheAccountRemovesTheRatings() throws Exception {
        assertEquals(204, http("u1", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.result_rating", Integer.class));
    }
}
