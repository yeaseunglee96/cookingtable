package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The feedback summary for the admin dashboard, end to end (S15P31E109-536): real HTTP in, the JSON file out, disposable
 * PostgreSQL 16. One record is fixed by its owner, one is left as the app made it. Where this branch has the rating modal
 * tables (V11~V13, draft MRs !410 !419 !423) the same test also sends a rating and hands it out, so the whole way from
 * "a person said what was wrong" to "it is in the summary and in the export ledger" is walked once; where it does not,
 * the summary must say those parts are absent instead of showing zero.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class FeedbackExportTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    @TempDir Path dir;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE feedback_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/feedback_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    int http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json").header("X-Owner-Id", owner)
            .method(method, HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        return client.send(b.build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }
    static Map<String, Object> step(String label, int a, int b, boolean edited, boolean wrong) {
        var m = new HashMap<String, Object>();
        m.put("label", label); m.put("start_s", a); m.put("end_s", b); m.put("edited", edited); m.put("wrong", wrong);
        return m;
    }
    static List<String> texts(JsonNode array) {
        List<String> out = new ArrayList<>();
        array.forEach(x -> out.add(x.asString()));
        return out;
    }
    JsonNode item(JsonNode doc, String kind) {
        for (JsonNode it : doc.path("items")) if (it.path("kind").asString().equals(kind)) return it;
        return fail("no " + kind + " item in " + doc.path("items"));
    }

    @Test void theSummarySaysWhichResultWasFixedAndWhere() throws Exception {
        // the cook: the AI showed two steps, the person split the first one and marked the second as wrong
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리왕")));
        assertEquals(200, http("u1", "PUT", "/records/r1", Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-09", "duration_s", 240, "share_mark", true)));
        assertEquals(201, http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "confirm_mode", "step",
            "steps", List.of(step("손질", 0, 50, true, false), step("볶기", 50, 160, true, true), step("담기", 160, 240, false, false)))));
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)));
        // somebody who changed nothing: a record, but not feedback
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "손님")));
        assertEquals(200, http("u2", "PUT", "/records/r2", Map.of("dish", "계란말이", "recorded_on", "2026-11-09", "duration_s", 120, "share_mark", true)));
        assertEquals(201, http("u2", "POST", "/records/r2/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder",
            "steps", List.of(step("풀기", 0, 40, false, false), step("말기", 40, 120, false, false)))));

        FeedbackExport fx = app.getBean(FeedbackExport.class);
        boolean ratings = fx.has("result_rating"), ledger = fx.has("export_batch");
        if (ratings) {
            var r = new HashMap<String, Object>();
            r.put("client_rating_id", "rate-536-0001"); r.put("score", 1); r.put("scale", 2);
            r.put("reasons", List.of("missing_step", "boundary_wrong")); r.put("comment", "손질이랑 볶기가 한 단계로 붙어 있었어요");
            r.put("rated_at", "2026-11-09T11:30:00+09:00"); r.put("rated_revision", 1);
            r.put("draft_steps", List.of(Map.of("label", "손질과 볶기", "start_s", 0, "end_s", 170), Map.of("label", "담기", "start_s", 170, "end_s", 240)));
            r.put("analyzer", "read:claude"); r.put("model", "claude-sonnet-5-5"); r.put("prompt_version", "test-prompt");
            assertEquals(201, http("u1", "POST", "/records/r1/ratings", r));
        }
        if (ledger) assertEquals(200, http("boss", "POST", "/admin/ratings/export", Map.of("destination", "test://feedback-export-test")));

        Path out = dir.resolve("live").resolve("feedback.json");
        int written = fx.write(out, Instant.now());
        String text = Files.readString(out, StandardCharsets.UTF_8);
        JsonNode doc = json.readTree(text);
        assertEquals(written, doc.path("items").size());
        assertFalse(text.contains("요리왕") || text.contains("손님"), "no nickname in the file");
        assertFalse(text.contains("\"u1\"") || text.contains("owner_id"), "no owner id in the file");

        JsonNode s = doc.path("summary");
        assertEquals(2, s.path("records").asInt());
        assertEquals(2, s.path("records_with_steps").asInt());
        assertEquals(1, s.path("records_fixed").asInt(), "only the record its owner fixed is feedback");
        assertEquals(5, s.path("steps").asInt());
        assertEquals(1, s.path("steps_wrong").asInt());
        assertEquals(2, s.path("steps_edited").asInt());

        assertEquals("collected", doc.path("by_target").get(0).path("state").asString());
        assertEquals("not_collected", doc.path("by_target").get(1).path("state").asString(), "shorts have no feedback input: not zero, not collected");

        JsonNode edit = item(doc, "step_edit");
        assertEquals("김치볶음밥", edit.path("dish").asString());
        assertEquals(3, edit.path("final_steps").size());
        assertTrue(edit.path("final_steps").get(1).path("wrong").asBoolean(), "the step marked wrong can be shown on the timeline");
        List<String> why = texts(edit.path("problems"));
        assertTrue(why.contains("marked_wrong"), why.toString());
        assertEquals("ok", doc.path("hitl").path("edits").path("state").asString());
        assertEquals(1, doc.path("hitl").path("edits").path("total").asInt());
        assertEquals(1, doc.path("hitl").path("consent").path("total").asInt());

        if (ratings) {
            // with the AI's first draft known, the edit says what was changed against it
            assertTrue(why.contains("more_steps") && why.contains("boundary_moved"), why.toString());
            assertEquals(2, edit.path("draft_steps").size());
            JsonNode rating = item(doc, "rating");
            assertEquals("bad", rating.path("verdict").asString());
            assertEquals(List.of("missing_step", "boundary_wrong"), texts(rating.path("problems")));
            assertEquals("손질이랑 볶기가 한 단계로 붙어 있었어요", rating.path("comment").asString());
            assertEquals(3, rating.path("final_steps").size(), "the rating points at the steps the person confirmed");
            assertEquals(1, s.path("ratings").asInt());
            assertEquals(1, s.path("ratings_bad").asInt());
            assertEquals(1, doc.path("hitl").path("ratings").path("total").asInt());
        } else {
            assertEquals(List.of("marked_wrong", "edited"), why, "without the draft only 'edited' can be said");
            assertTrue(s.path("ratings").isNull(), "no rating table: null, not 0");
            assertEquals("absent", doc.path("hitl").path("ratings").path("state").asString());
        }
        if (ledger) {
            assertEquals(1, doc.path("hitl").path("exports").path("total").asInt(), "the hand-out is in the ledger");
            assertEquals(1, doc.path("hitl").path("exports").path("items").asInt());
            assertEquals(0, doc.path("hitl").path("training_checks").path("total").asInt(), "nothing asked for a pre-training check");
            // the person withdraws: the copy already handed out now needs action
            assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", false)));
            fx.write(out, Instant.now());
            JsonNode after = json.readTree(Files.readString(out, StandardCharsets.UTF_8));
            assertEquals(1, after.path("hitl").path("action_needed").path("total").asInt());
            assertEquals(0, after.path("hitl").path("consent").path("total").asInt());
        } else {
            assertEquals("absent", doc.path("hitl").path("exports").path("state").asString());
        }
        // kept for the dashboard preview: tools/admin_dashboard/feedback_sample.json is made from this file
        String keep = System.getProperty("feedback.sample.to");
        if (keep != null && !keep.isBlank()) Files.copy(out, Path.of(keep), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    }
}
