package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-844 (QA, 2026-11-16): the app registers a record when an analysis starts (sendOriginal) and sends its steps only when the
 * person saves it. An analysis that failed left a record with no steps that had already been given 100 points, so the weekly ranking
 * (200) and /me (250) said more than the phone (150). A record now earns its points with its first steps, and points a record with no
 * steps got before this change are left out of /me and the ranking. Each test uses its own users and week. No provider or model calls.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class RecordPointsIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    JdbcTemplate db;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE record_points_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/record_points_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.video.sweep-initial-delay-ms=3600000");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        db = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    static Map<String, Object> record(String dish, String day, boolean mark) { return Map.of("dish", dish, "recorded_on", day, "duration_s", 219, "share_mark", mark); }
    static Map<String, Object> steps(int base) {
        return Map.of("base_revision", base, "analyzer", "example-split",
            "steps", List.of(Map.of("label", "계란 볶아 건지기", "start_s", 0, "end_s", 14), Map.of("label", "밥 넣고 볶기", "start_s", 14, "end_s", 219)));
    }
    void user(String owner, String nickname) throws Exception { assertEquals(201, http(owner, "POST", "/users", Map.of("nickname", nickname)).code()); }
    JsonNode me(String owner) throws Exception { return http(owner, "GET", "/me", null).body(); }
    /** this person's row in the week's ranking, or null when they are not in it */
    JsonNode rankRow(String owner, String nickname, String day) throws Exception {
        for (JsonNode row : http(owner, "GET", "/ranking/weekly?week=" + day, null).body().get("top"))
            if (row.get("nickname").asText().equals(nickname)) return row;
        return null;
    }
    static String titles(Reply r) { return r.body().get("awarded").toString(); }
    /** points in an awarded list; withBadges=false leaves badges out, as the weekly ranking does */
    static int sum(Reply r, boolean withBadges) {
        int n = 0;
        for (JsonNode a : r.body().get("awarded")) if (withBadges || !a.get("kind").asText().equals("badge")) n += a.get("points").asInt();
        return n;
    }

    @Test void aRecordWithNoStepsEarnsNothingAndIsNotCounted() throws Exception {
        user("fail1", "실패한판독");
        // an analysis started (the app registered the record) and then failed: the steps never come
        Reply put = http("fail1", "PUT", "/records/av1", record("볶음밥", "2026-08-05", true));
        assertEquals(200, put.code());
        assertEquals(0, put.body().get("awarded").size());
        JsonNode me = me("fail1");
        assertEquals(0, me.get("points").asInt());
        assertEquals(0, me.get("records").asInt());
        assertTrue(me.get("badges").isEmpty(), "no 첫 기록 badge from a record with no steps");
        assertNull(rankRow("fail1", "실패한판독", "2026-08-05"), "not in the ranking with nothing earned");
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.score_event e JOIN app_service.app_user u ON u.id = e.user_id WHERE u.owner_id = 'fail1'", Integer.class));
    }

    @Test void pointsComeOnceWithTheFirstSteps() throws Exception {
        user("ok1", "제대로저장");
        assertEquals(0, http("ok1", "PUT", "/records/fr", record("볶음밥", "2026-08-12", true)).body().get("awarded").size());
        Reply first = http("ok1", "POST", "/records/fr/steps", steps(0));
        assertEquals(201, first.code());
        String got = titles(first);
        assertTrue(got.contains("요리 기록") && got.contains("공유물 앱 표시") && got.contains("첫 기록"), got);
        // the app's sync sends the record again and later edits add revisions: nothing is given twice
        assertEquals(0, http("ok1", "PUT", "/records/fr", record("볶음밥", "2026-08-12", true)).body().get("awarded").size());
        Reply second = http("ok1", "POST", "/records/fr/steps", steps(1));
        assertFalse(titles(second).contains("요리 기록"), titles(second));
        JsonNode me = me("ok1");
        assertEquals(1, me.get("records").asInt());
        assertEquals(sum(first, true) + sum(second, true), me.get("points").asInt());
        JsonNode row = rankRow("ok1", "제대로저장", "2026-08-12");
        assertEquals(1, row.get("score").asInt(), "S15P31E109-922: the ranking counts records, not points");
        assertEquals(1, row.get("records").asInt());
    }

    @Test void pointsGivenBefore844ToARecordWithNoStepsAreLeftOut() throws Exception {
        user("old1", "이전빈기록");
        // what production has now: a record from a failed analysis that was given its 100 points when it was registered
        http("old1", "PUT", "/records/ghost", record("볶음밥", "2026-08-19", false));
        UUID user = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'old1'", UUID.class);
        UUID ghost = db.queryForObject("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = 'ghost'", UUID.class, user);
        db.update("INSERT INTO app_service.score_event(user_id, kind, points, record_id, dedupe_key, occurred_on) VALUES (?, 'record', 100, ?, ?, DATE '2026-08-19')",
            user, ghost, "record:" + ghost);
        // and the person's real record of the same day
        http("old1", "PUT", "/records/real", record("볶음밥", "2026-08-19", false));
        Reply real = http("old1", "POST", "/records/real/steps", steps(0));
        assertEquals(201, real.code());
        JsonNode me = me("old1");
        assertEquals(sum(real, true), me.get("points").asInt(), "only what the real record earned (record 100, 첫 기록 50, ...); the ghost's 100 is left out");
        assertEquals(1, me.get("records").asInt());
        JsonNode row = rankRow("old1", "이전빈기록", "2026-08-19");
        assertEquals(1, row.get("score").asInt(), "the ranking counts the real record only");
        assertEquals(1, row.get("records").asInt());
        // the row stays in the database: nothing is deleted, it is only left out of the sums
        assertEquals(2, db.queryForObject("SELECT count(*) FROM app_service.score_event WHERE user_id = ? AND kind = 'record'", Integer.class, user));
    }

    @Test void aDeletedRecordKeepsItsPointsButLeavesTheCounts() throws Exception {
        user("del9", "지운기록");
        http("del9", "PUT", "/records/k1", record("라면", "2026-08-26", false));
        Reply saved = http("del9", "POST", "/records/k1/steps", steps(0));
        assertEquals(201, saved.code());
        int before = me("del9").get("points").asInt();
        assertEquals(sum(saved, true), before);
        assertEquals(204, http("del9", "DELETE", "/records/k1", null).code());
        JsonNode me = me("del9");
        assertEquals(before, me.get("points").asInt(), "like the phone: points a person earned stay when they delete a record");
        assertEquals(0, me.get("records").asInt());
        // S15P31E109-922: the ranking counts the records the person still has, so with none left there is no row
        assertNull(rankRow("del9", "지운기록", "2026-08-26"));
    }
}
