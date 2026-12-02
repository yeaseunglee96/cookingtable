package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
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
 * S15P31E109-930: 모집 영상 리워드 지급. 신청한 사람의 단계 있는 기록이 지급 대기에 오르고, 대시보드(내부 키)에서 지급·보류·거절·되돌리기·보냄을
 * 기록하며, 1인 최대 3편을 넘지 않고, 앱은 내 현황을 본다. 모델·외부 호출 없음.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ParticipationPayoutIntegrationTest {
    static final String ORIGIN = "https://dash.example.test", KEY = "k".repeat(48), CAMPAIGN = "ssafy-20261113-online";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base, internal;
    JdbcTemplate db;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE payout_test");
        Path key = Files.createTempFile("dash-key", ".txt");
        Files.writeString(key, KEY);
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/payout_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.video.sweep-initial-delay-ms=3600000",
            "--app.dashboard.key-file=" + key, "--app.dashboard.public-origin=" + ORIGIN);
        String port = app.getEnvironment().getProperty("local.server.port");
        base = "http://127.0.0.1:" + port + "/api/app/v1";
        internal = "http://127.0.0.1:" + port + "/internal/dashboard/v1/rewards";
        db = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply call(String url, String method, Object body, Map<String, String> headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(url)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        headers.forEach(b::header);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    Reply appCall(String owner, String method, String path, Object body) throws Exception { return call(base + path, method, body, Map.of("X-Owner-Id", owner)); }
    Reply dash(String method, String path, Object body) throws Exception {
        return call(internal + path, method, body, Map.of("X-Robotable-Dashboard-Key", KEY, "X-Robotable-Dashboard-Actor", "robotable", "Origin", ORIGIN));
    }
    static Map<String, Object> record(String dish) { return Map.of("dish", dish, "recorded_on", "2026-11-17", "duration_s", 300, "share_mark", true); }
    static Map<String, Object> steps() {
        return Map.of("base_revision", 0, "analyzer", "s1s4:test",
            "steps", List.of(Map.of("label", "재료 손질", "start_s", 0, "end_s", 100), Map.of("label", "볶기", "start_s", 100, "end_s", 300)));
    }
    UUID user(String owner, String nick, boolean enrolled) throws Exception {
        assertEquals(201, appCall(owner, "POST", "/users", Map.of("nickname", nick)).code());
        UUID id = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        if (enrolled) db.update("INSERT INTO app_service.participation_registration(id, user_id, campaign_id, created_at, planned_video_count) VALUES (?,?,?, clock_timestamp() - interval '1 hour', 3)",
            UUID.randomUUID(), id, CAMPAIGN);
        return id;
    }
    UUID rec(String owner, String client, String dish, boolean withSteps) throws Exception {
        assertEquals(200, appCall(owner, "PUT", "/records/" + client, record(dish)).code());
        if (withSteps) assertEquals(201, appCall(owner, "POST", "/records/" + client + "/steps", steps()).code());
        return db.queryForObject("SELECT r.id FROM app_service.record r JOIN app_service.app_user u ON u.id = r.user_id WHERE u.owner_id = ? AND r.client_id = ?", UUID.class, owner, client);
    }

    UUID a1, a2, a3, a4, b1;

    @Test @Order(1) void readStepsOfEnrolledPeopleWaitForPayment() throws Exception {
        user("pa", "참여자가", true);
        user("pb", "참여자나", true);
        user("px", "신청안함", false);
        a1 = rec("pa", "a1", "제육볶음", true);
        a2 = rec("pa", "a2", "어묵탕", true);
        a3 = rec("pa", "a3", "감자조림", true);
        a4 = rec("pa", "a4", "김치찌개", true);
        rec("pa", "a5", "판독중", false);            // no steps yet: AI 판독 중
        b1 = rec("pb", "b1", "된장찌개", true);
        rec("px", "x1", "라면", true);               // not enrolled: never a candidate
        Reply r = dash("GET", "", null);
        assertEquals(200, r.code());
        JsonNode s = r.body().get("summary");
        assertEquals(5, s.get("queue").asInt());
        assertEquals(1, s.get("reading").asInt());
        assertEquals(2, s.get("people").asInt());
        assertEquals(10000, r.body().get("amount_won").asInt());
        JsonNode first = r.body().get("items").get(0);
        assertEquals("제육볶음", first.get("dish").asText());
        assertEquals("참여자가", first.get("nickname").asText());
        assertEquals(1, first.get("nth").asInt());
        assertEquals(2, first.get("steps").size());
        assertEquals("queue", first.get("state").asText());
        assertTrue(first.get("video_url").isNull(), "no feed copy in this test");
    }

    @Test @Order(2) void payHoldRejectReopenAndTheCapOfThree() throws Exception {
        assertEquals("paid", dash("POST", "/" + a1 + "/pay", Map.of()).body().get("state").asText());
        assertEquals(409, dash("POST", "/" + a1 + "/pay", Map.of()).code(), "paid twice");
        assertEquals(400, dash("POST", "/" + a2 + "/reject", Map.of()).code(), "a rejection needs a reason");
        assertEquals("rejected", dash("POST", "/" + a2 + "/reject", Map.of("note", "요리 영상 아님")).body().get("state").asText());
        assertEquals("queue", dash("POST", "/" + a2 + "/reopen", Map.of()).body().get("state").asText());
        assertEquals("held", dash("POST", "/" + a3 + "/hold", Map.of("note", "화면 확인 필요")).body().get("state").asText());
        assertEquals("paid", dash("POST", "/" + a3 + "/pay", Map.of()).body().get("state").asText());
        assertEquals("paid", dash("POST", "/" + a2 + "/pay", Map.of()).body().get("state").asText());
        Reply capped = dash("POST", "/" + a4 + "/pay", Map.of());
        assertEquals(409, capped.code());
        assertEquals("cap_reached", capped.body().get("error").asText());
        assertEquals("paid", dash("POST", "/" + b1 + "/pay", Map.of()).body().get("state").asText(), "another person is not capped");
        Reply paid = dash("GET", "?state=paid", null);
        assertEquals(4, paid.body().get("summary").get("paid").asInt());
        assertEquals(4, paid.body().get("items").size());
        assertEquals(3, paid.body().get("items").get(0).get("person_paid").asInt());
        assertEquals(7, db.queryForObject("SELECT count(*) FROM app_service.participation_payout_event", Integer.class), "every change is kept (the capped a4 changed nothing)");
    }

    static String decidedAt(JsonNode mine, String client) {
        for (JsonNode it : mine.get("items")) if (client.equals(it.get("client_id").asText())) return it.get("decided_at").asText();
        throw new AssertionError("no item " + client);
    }

    @Test @Order(3) void sentIsRecordedOnlyForPaidAndTheAppSeesItsOwnState() throws Exception {
        assertEquals(409, dash("POST", "/" + a4 + "/sent", Map.of()).code(), "only a paid video can be sent");
        assertEquals("sent", dash("POST", "/" + a1 + "/sent", Map.of("method", "naverpay")).body().get("state").asText());
        assertEquals(409, dash("POST", "/" + a1 + "/reopen", Map.of()).code(), "a sent payment is not taken back");
        JsonNode mine = appCall("pa", "GET", "/participation/me/rewards", null).body();
        assertTrue(mine.get("enrolled").asBoolean());
        assertEquals(20000, mine.get("totals").get("paid_won").asInt());
        assertEquals(10000, mine.get("totals").get("sent_won").asInt());
        assertEquals(1, mine.get("totals").get("reviewing").asInt(), "a4 still waits (capped, not decided)");
        assertEquals(5, mine.get("items").size());
        assertEquals("sent", mine.get("items").get(0).get("state").asText());
        assertEquals("reading", mine.get("items").get(4).get("state").asText());
        // S15P31E109-938: each item names its dish (a phone without the record said "요리"), and the times are ISO instants a phone can read
        assertEquals("제육볶음", mine.get("items").get(0).get("dish").asText());
        for (JsonNode it : mine.get("items")) assertTrue(it.has("dish") && !it.get("dish").asText().isBlank(), it.toString());
        String decided = mine.get("items").get(0).get("decided_at").asText(), sentAt = mine.get("items").get(0).get("sent_at").asText();
        assertTrue(decided.endsWith("Z"), decided);
        assertDoesNotThrow(() -> java.time.Instant.parse(decided));
        assertDoesNotThrow(() -> java.time.Instant.parse(sentAt));
        // a payment taken back and paid again is a new decision: the app tells it once more by client_id + decided_at
        String before = decidedAt(appCall("pa", "GET", "/participation/me/rewards", null).body(), "a3");
        Thread.sleep(1100);   // the app compares decisions to the second
        assertEquals("queue", dash("POST", "/" + a3 + "/reopen", Map.of()).body().get("state").asText());
        assertEquals("paid", dash("POST", "/" + a3 + "/pay", Map.of()).body().get("state").asText());
        String again = decidedAt(appCall("pa", "GET", "/participation/me/rewards", null).body(), "a3");
        assertTrue(java.time.Instant.parse(again).isAfter(java.time.Instant.parse(before).plusMillis(999)), before + " → " + again);
        JsonNode other = appCall("px", "GET", "/participation/me/rewards", null).body();
        assertFalse(other.get("enrolled").asBoolean());
        assertEquals(0, other.get("items").size());
    }

    // S15P31E109-930 후속: 단계 없는 기록을 모두 "판독 중"으로 세지 않는다. 운영 11/17의 "판독 중" 13편은 실패 3편·판독 시작 안 함 10편이었다.
    @Test @Order(5) void recordsWithoutStepsAreSplitIntoReadingNotCookingAndFailed() throws Exception {
        UUID pc = user("pc", "참여자다", false);
        db.update("INSERT INTO app_service.participation_registration(id, user_id, campaign_id, created_at, planned_video_count) VALUES (?,?,?, clock_timestamp() - interval '1 day', 3)",
            UUID.randomUUID(), pc, CAMPAIGN);
        rec("pc", "c1", "해변 산책", false);
        rec("pc", "c2", "고장난 판독", false);
        rec("pc", "c3", "답 없는 판독", false);
        rec("pc", "c4", "시작 안 함", false);
        rec("pc", "c5", "지금 판독", false);
        rec("pc", "c6", "판독 시작", false);
        attempt("pc", "c1", "not_cooking");
        attempt("pc", "c2", "recipe_process_uncertain");
        db.update("""
            INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at)
            VALUES (?,?,?,'m','m','medium','p',?,300,300,1,'unread',clock_timestamp())""", UUID.randomUUID(), pc, "c3", "c".repeat(64));
        // 올린 지 5시간, 판독 흔적 없음: 멈춤(시작 안 됨)
        db.update("UPDATE app_service.record SET created_at = clock_timestamp() - interval '5 hours' WHERE user_id = ? AND client_id = 'c4'", pc);
        // 기록은 5시간 전이지만 판독 시도가 방금 시작됨: 판독 중
        db.update("UPDATE app_service.record SET created_at = clock_timestamp() - interval '5 hours' WHERE user_id = ? AND client_id = 'c6'", pc);
        attempt("pc", "c6", null);
        JsonNode s = dash("GET", "", null).body().get("summary");
        assertEquals(1, s.get("not_cooking").asInt());
        assertEquals(3, s.get("read_failed").asInt(), "c2 실패, c3 답 없음, c4 시작 안 함");
        assertEquals(3, s.get("reading").asInt(), "pa의 a5, pc의 c5·c6");
        assertEquals(404, dash("POST", "/" + db.queryForObject("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = 'c1'", UUID.class, pc) + "/pay", Map.of()).code(),
            "a video without steps cannot be paid");
        JsonNode items = appCall("pc", "GET", "/participation/me/rewards", null).body().get("items");
        Map<String, String> by = new java.util.HashMap<>();
        items.forEach(i -> by.put(i.get("client_id").asText(), i.get("state").asText()));
        assertEquals(Map.of("c1", "not_cooking", "c2", "read_failed", "c3", "read_failed", "c4", "read_failed", "c5", "reading", "c6", "reading"), by);
    }
    void attempt(String owner, String client, String reason) {
        db.update("INSERT INTO app_service.analysis_processing_attempt(request_id, owner_id, input_ref, source_sha256, record_client_id, failed_reason, failed_at) VALUES (?,?,?,?,?,?,?)",
            UUID.randomUUID(), owner, "media:" + UUID.randomUUID(), "a".repeat(64), client, reason, reason == null ? null : java.sql.Timestamp.from(java.time.Instant.now()));
    }

    @Test @Order(4) void theDashboardGateStillRefusesWithoutTheKeyOrFromAnotherOrigin() throws Exception {
        assertEquals(403, call(internal, "GET", null, Map.of("X-Robotable-Dashboard-Actor", "robotable")).code());
        assertEquals(403, call(internal + "/" + a4 + "/pay", "POST", Map.of(),
            Map.of("X-Robotable-Dashboard-Key", KEY, "X-Robotable-Dashboard-Actor", "robotable", "Origin", "https://evil.example.test")).code());
        assertEquals(404, dash("POST", "/" + UUID.randomUUID() + "/pay", Map.of()).code());
    }
}
