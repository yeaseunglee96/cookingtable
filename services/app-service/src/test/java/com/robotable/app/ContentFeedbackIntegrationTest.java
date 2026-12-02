package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.HashMap;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Feedback on finished content end to end (S15P31E109-539): real HTTP, Flyway through V24, disposable PostgreSQL 16. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ContentFeedbackIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE content_feedback_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/content_feedback_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json").header("X-Owner-Id", owner)
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    static HashMap<String, Object> feedback(String id, String channel, String verdict) {
        var m = new HashMap<String, Object>();
        m.put("client_feedback_id", id); m.put("channel", channel); m.put("verdict", verdict);
        m.put("rated_at", "2026-11-10T11:00:00+09:00"); m.put("app_version", "0.4.0");
        return m;
    }

    @Test @Order(1) void feedbackOnAShortIsKeptOnceWithWhereItWentWrong() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리왕")).code());
        assertEquals(200, http("u1", "PUT", "/records/r1", Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-10", "duration_s", 240, "share_mark", true)).code());
        var steps = List.of(Map.of("label", "손질", "start_s", 0, "end_s", 50), Map.of("label", "볶기", "start_s", 50, "end_s", 160), Map.of("label", "담기", "start_s", 160, "end_s", 240));
        assertEquals(201, http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps)).code());
        assertEquals(200, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).code());

        var bad = feedback("cf-short-0001", "video", "bad");
        bad.put("reasons", List.of("cut_wrong", "caption_wrong")); bad.put("step_indexes", List.of(1, 1, 0));
        bad.put("comment", "  볶는 장면이 중간에 끊겨요  "); bad.put("made_with", Map.of("tone", "vlog", "voice", "ko-KR-SunHiNeural"));
        Reply r = http("u1", "POST", "/records/r1/content-feedback", bad);
        assertEquals(201, r.code(), String.valueOf(r.body()));
        assertEquals("shorts", r.body().path("target").asString(), "the video tab makes a short");
        assertFalse(r.body().path("duplicate").asBoolean());
        Reply again = http("u1", "POST", "/records/r1/content-feedback", bad);
        assertEquals(200, again.code());
        assertTrue(again.body().path("duplicate").asBoolean(), "the same answer sent again keeps one row");
        assertEquals(r.body().path("feedback_id").asString(), again.body().path("feedback_id").asString());

        var row = sql.queryForMap("""
            SELECT source, target, channel, verdict, array_to_string(reasons, ',') AS reasons, array_to_string(step_indexes, ',') AS steps,
                   comment, step_revision, made_with::text AS made, train_consent_at_feedback FROM app_service.content_feedback""");
        assertEquals("app_user_feedback", row.get("source"));
        assertEquals("cut_wrong,caption_wrong", row.get("reasons"));
        assertEquals("0,1", row.get("steps"), "step numbers are kept once each, in order");
        assertEquals("볶는 장면이 중간에 끊겨요", row.get("comment"));
        assertEquals(1, row.get("step_revision"), "the latest step revision is filled in when the app does not name one");
        assertEquals(true, row.get("train_consent_at_feedback"), "the consent at that time is kept");
        assertEquals("vlog", json.readTree((String) row.get("made")).path("tone").asString());
    }

    @Test @Order(2) void aGoodAnswerCarriesNoReasonsAndPostsAreOneKind() throws Exception {
        var good = feedback("cf-blog-0001", "blog", "good");
        good.put("reasons", List.of("text_wrong")); good.put("step_indexes", List.of(2));   // a confused client: dropped, not stored
        Reply r = http("u1", "POST", "/records/r1/content-feedback", good);
        assertEquals(201, r.code(), String.valueOf(r.body()));
        assertEquals("post", r.body().path("target").asString());
        assertEquals(201, http("u1", "POST", "/records/r1/content-feedback", feedback("cf-cafe-0001", "cafe", "bad")).code(), "아쉬워요 without picking a reason is still an answer");
        assertEquals(201, http("u1", "POST", "/records/r1/content-feedback", feedback("cf-sns-0001", "sns", "good")).code());
        assertEquals(0, sql.queryForObject("SELECT cardinality(reasons) + cardinality(step_indexes) FROM app_service.content_feedback WHERE client_feedback_id = 'cf-blog-0001'", Integer.class));
        assertEquals(2, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE target = 'post'", Integer.class));
        assertEquals("cards", sql.queryForObject("SELECT target FROM app_service.content_feedback WHERE channel = 'sns'", String.class));
    }

    @Test @Order(3) void wrongInputIsRefusedAndNothingIsStored() throws Exception {
        int before = sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class);
        var channel = feedback("cf-bad-0001", "tiktok", "bad");
        assertEquals(400, http("u1", "POST", "/records/r1/content-feedback", channel).code(), "unknown tab");
        var verdict = feedback("cf-bad-0002", "video", "meh");
        assertEquals(400, http("u1", "POST", "/records/r1/content-feedback", verdict).code(), "unknown verdict");
        var reason = feedback("cf-bad-0003", "video", "bad"); reason.put("reasons", List.of("Bad Reason"));
        assertEquals(400, http("u1", "POST", "/records/r1/content-feedback", reason).code(), "reason codes are lower-case codes");
        var step = feedback("cf-bad-0004", "video", "bad"); step.put("step_indexes", List.of(3));
        assertEquals(422, http("u1", "POST", "/records/r1/content-feedback", step).code(), "the record has steps 0..2");
        var rev = feedback("cf-bad-0005", "video", "bad"); rev.put("step_revision", 9);
        assertEquals(422, http("u1", "POST", "/records/r1/content-feedback", rev).code(), "no such step revision");
        assertEquals(404, http("u1", "POST", "/records/nope/content-feedback", feedback("cf-bad-0006", "video", "good")).code());
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "손님")).code());
        assertEquals(404, http("u2", "POST", "/records/r1/content-feedback", feedback("cf-bad-0007", "video", "good")).code(), "not my record");
        assertEquals(before, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class), "nothing refused was stored");
        assertThrows(Exception.class, () -> sql.update("UPDATE app_service.content_feedback SET verdict = 'good'"), "a kept answer cannot be changed");
    }

    @Test @Order(4) void aRecordWithoutStepsTakesFeedbackButNoStepNumbers() throws Exception {
        assertEquals(200, http("u2", "PUT", "/records/r9", Map.of("dish", "계란말이", "recorded_on", "2026-11-10", "duration_s", 120, "share_mark", true)).code());
        var step = feedback("cf-nostep-0001", "blog", "bad"); step.put("step_indexes", List.of(0));
        assertEquals(422, http("u2", "POST", "/records/r9/content-feedback", step).code());
        var plain = feedback("cf-nostep-0002", "blog", "bad"); plain.put("reasons", List.of("text_wrong"));
        assertEquals(201, http("u2", "POST", "/records/r9/content-feedback", plain).code());
        assertNull(sql.queryForObject("SELECT step_revision FROM app_service.content_feedback WHERE client_feedback_id = 'cf-nostep-0002'", Integer.class));
        assertEquals(false, sql.queryForObject("SELECT train_consent_at_feedback FROM app_service.content_feedback WHERE client_feedback_id = 'cf-nostep-0002'", Boolean.class));
    }

    /** S15P31E109-886: a rated post kept showing and could be rated again -> one answer per tab of a record, the first is kept */
    @Test @Order(5) void aTabOfARecordIsAnsweredOnceAndTheFirstAnswerIsKept() throws Exception {
        int before = sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class);
        String firstId = sql.queryForObject("SELECT id::text FROM app_service.content_feedback WHERE client_feedback_id = 'cf-blog-0001'", String.class);

        // u1 already answered the blog tab of r1 (good): a second answer, with another id and another verdict, is not stored
        var again = feedback("cf-blog-0002", "blog", "bad"); again.put("reasons", List.of("text_wrong"));
        Reply r = http("u1", "POST", "/records/r1/content-feedback", again);
        assertEquals(200, r.code(), String.valueOf(r.body()));
        assertTrue(r.body().path("duplicate").asBoolean());
        assertTrue(r.body().path("answered_before").asBoolean(), "another answer for this tab came first");
        assertEquals(firstId, r.body().path("feedback_id").asString(), "the first answer is the one handed back");
        assertEquals(before, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class), "nothing new was stored");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE client_feedback_id = 'cf-blog-0002'", Integer.class));
        assertEquals("good", sql.queryForObject("SELECT verdict FROM app_service.content_feedback WHERE client_feedback_id = 'cf-blog-0001'", String.class), "the first answer stays as it was given");

        // the very same request again is the old kind of duplicate: the answer that was kept, sent again
        Reply same = http("u1", "POST", "/records/r1/content-feedback", feedback("cf-blog-0001", "blog", "good"));
        assertEquals(200, same.code());
        assertTrue(same.body().path("duplicate").asBoolean());
        assertFalse(same.body().path("answered_before").asBoolean(), "this is the answer that was kept, sent again");
        assertEquals(firstId, same.body().path("feedback_id").asString());

        // r1's video, sns and cafe tabs were answered in orders 1 and 2, so all four tabs of r1 are closed
        for (String tab : List.of("video", "sns", "cafe"))
            assertEquals(200, http("u1", "POST", "/records/r1/content-feedback", feedback("cf-again-" + tab, tab, "good")).code(), tab + " was answered before");
        assertEquals(before, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class));

        // a refused answer is still refused, answered tab or not (the checks come first)
        var badStep = feedback("cf-refused-0001", "video", "bad"); badStep.put("step_indexes", List.of(3));
        assertEquals(422, http("u1", "POST", "/records/r1/content-feedback", badStep).code());
        assertEquals(400, http("u1", "POST", "/records/r1/content-feedback", feedback("cf-refused-0002", "blog", "meh")).code());

        // another record of the same person has its own tabs: the cafe tab of r2 is not the blog tab of r2
        assertEquals(200, http("u1", "PUT", "/records/r2", Map.of("dish", "계란말이", "recorded_on", "2026-11-10", "duration_s", 120, "share_mark", true)).code());
        assertEquals(201, http("u1", "POST", "/records/r2/content-feedback", feedback("cf-r2-blog-01", "blog", "good")).code());
        assertEquals(201, http("u1", "POST", "/records/r2/content-feedback", feedback("cf-r2-cafe-01", "cafe", "good")).code());
        assertEquals(200, http("u1", "POST", "/records/r2/content-feedback", feedback("cf-r2-blog-02", "blog", "bad")).code());
        assertEquals(2, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE record_id = (SELECT id FROM app_service.record WHERE client_id = 'r2')", Integer.class));
    }

    @Test @Order(6) void answersThatArriveTogetherStoreOnlyTheFirst() throws Exception {
        assertEquals(200, http("u1", "PUT", "/records/r3", Map.of("dish", "된장찌개", "recorded_on", "2026-11-10", "duration_s", 180, "share_mark", true)).code());
        var pool = Executors.newFixedThreadPool(8);
        try {
            var calls = new ArrayList<Future<Reply>>();
            for (int i = 0; i < 8; i++) {
                final int n = i;   // eight phones, or one double-tapping hand, answering the same tab with eight different ids
                calls.add(pool.submit(() -> http("u1", "POST", "/records/r3/content-feedback", feedback("cf-race-000" + n, "blog", n % 2 == 0 ? "good" : "bad"))));
            }
            int stored = 0, kept = 0;
            for (var call : calls) {
                Reply reply = call.get(30, TimeUnit.SECONDS);
                if (reply.code() == 201) stored++;
                else if (reply.code() == 200 && reply.body().path("answered_before").asBoolean()) kept++;
            }
            assertEquals(1, stored, "exactly one of the answers that came together is stored");
            assertEquals(7, kept, "the others are told the first one was kept");
        } finally { pool.shutdownNow(); }
        assertEquals(1, sql.queryForObject("""
            SELECT count(*) FROM app_service.content_feedback WHERE channel = 'blog' AND record_id = (SELECT id FROM app_service.record WHERE client_id = 'r3')""", Integer.class));
    }

    @Test @Order(7) void answersStoredBeforeTheRuleAreLeftAlone() throws Exception {
        // rows from before the rule may hold two answers for one tab (nothing prevented it): none is deleted and the oldest is the one handed back
        UUID user = sql.queryForObject("SELECT user_id FROM app_service.record WHERE client_id = 'r1'", UUID.class);
        UUID record = sql.queryForObject("SELECT id FROM app_service.record WHERE client_id = 'r1'", UUID.class);
        int blogRows = sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE record_id = ? AND channel = 'blog'", Integer.class, record);
        sql.update("""
            INSERT INTO app_service.content_feedback(id, user_id, record_id, client_feedback_id, target, channel, verdict, rated_at, train_consent_at_feedback, received_at)
            VALUES (gen_random_uuid(), ?, ?, 'cf-legacy-blog-1', 'post', 'blog', 'bad', now(), false, now() + interval '1 hour')""", user, record);
        assertEquals(blogRows + 1, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE record_id = ? AND channel = 'blog'", Integer.class, record));
        String oldest = sql.queryForObject("SELECT id::text FROM app_service.content_feedback WHERE record_id = ? AND channel = 'blog' ORDER BY received_at, id LIMIT 1", String.class, record);
        Reply r = http("u1", "POST", "/records/r1/content-feedback", feedback("cf-legacy-blog-2", "blog", "good"));
        assertEquals(200, r.code());
        assertEquals(oldest, r.body().path("feedback_id").asString(), "the oldest answer is handed back");
        assertEquals(blogRows + 1, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback WHERE record_id = ? AND channel = 'blog'", Integer.class, record), "nothing was deleted or added");
    }

    @Test @Order(8) void deletingTheAccountDeletesItsFeedback() throws Exception {
        assertEquals(204, http("u1", "DELETE", "/me", null).code());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.content_feedback", Integer.class), "only the other person's answer is left");
    }
}
