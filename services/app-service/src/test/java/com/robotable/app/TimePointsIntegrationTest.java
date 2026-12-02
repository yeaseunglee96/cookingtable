package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.math.BigDecimal;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.Base64;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-839: points that grow with the video's length (1 hour = 1,000p, counted by the second), kept apart from the
 * won balance. Real HTTP, Flyway up to V52, a disposable PostgreSQL 16 and a stand-in request-service (as RewardIntegrationTest).
 * The won campaigns are covered unchanged by RewardIntegrationTest and the recruitment tests.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class TimePointsIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    HttpServer requests;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    final Map<UUID, String[]> uploads = new ConcurrentHashMap<>();
    final UUID r21m = UUID.randomUUID(), rOdd = UUID.randomUUID(), rWithdrawn = UUID.randomUUID(), r3h = UUID.randomUUID();
    static String sha(char c) { return String.valueOf(c).repeat(64); }

    @BeforeAll void start() throws Exception {
        uploads.put(r21m, new String[]{"succeeded", sha('a'), "1260.0"});      // 21 minutes → 350p
        uploads.put(rOdd, new String[]{"succeeded", sha('b'), "125.5"});       // 2분 5.5초 → 34.861111p
        uploads.put(rWithdrawn, new String[]{"succeeded", sha('c'), "600.0"}); // 10 minutes, consent withdrawn before release
        uploads.put(r3h, new String[]{"succeeded", sha('d'), "10800.0"});      // 3 hours = 3,000p, over the campaign's cap
        requests = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        requests.createContext("/api/v1/requests/", ex -> {
            String[] u = uploads.get(UUID.fromString(ex.getRequestURI().getPath().substring("/api/v1/requests/".length())));
            byte[] body = u == null ? new byte[0] : String.format(
                "{\"state\":\"%s\",\"result\":{\"analysis\":{\"source\":{\"sha256\":\"%s\"},\"media\":{\"duration_s\":%s}}}}", u[0], u[1], u[2]).getBytes(StandardCharsets.UTF_8);
            ex.sendResponseHeaders(u == null ? 404 : 200, u == null ? -1 : body.length);
            if (u != null) ex.getResponseBody().write(body);
            ex.close();
        });
        requests.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE time_points_test");
        byte[] key = new byte[32]; new java.security.SecureRandom().nextBytes(key);
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/time_points_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header",
            "--app.reward.enabled=true", "--app.reward.payout-provider=mock", "--app.reward.account-key=" + Base64.getEncoder().encodeToString(key),
            "--app.reward.send-interval-ms=3600000", "--app.dev-admin-owners=boss",
            "--app.request-service-url=http://127.0.0.1:" + requests.getAddress().getPort());
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (requests != null) requests.stop(0); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    void record(String owner, String id, UUID request) throws Exception {
        var rec = new HashMap<String, Object>(Map.of("dish", "된장찌개", "recorded_on", "2026-11-16", "duration_s", 600, "share_mark", true, "request_id", request.toString()));
        assertEquals(200, http(owner, "PUT", "/records/" + id, rec).code());
        var steps = List.of(Map.of("label", "손질", "start_s", 0, "end_s", 60, "confirmed", true), Map.of("label", "끓이기", "start_s", 60, "end_s", 300, "confirmed", true),
            Map.of("label", "담기", "start_s", 300, "end_s", 600, "confirmed", true));
        assertEquals(201, http(owner, "POST", "/records/" + id + "/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps, "confirm_mode", "step")).code());
        assertEquals(200, http(owner, "PUT", "/records/" + id + "/consent", Map.of("train", true)).code());
    }
    String offer(String owner, String clientId) throws Exception {
        Reply s = http(owner, "POST", "/rewards/submissions", Map.of("client_id", clientId));
        assertEquals(200, s.code(), String.valueOf(s.body()));
        assertEquals("in_review", s.body().path("state").asText(), s.body().toString());
        return s.body().path("submission_id").asText();
    }
    static BigDecimal dec(JsonNode n) { return new BigDecimal(n.asText()); }
    static void same(String expected, JsonNode actual, String why) { assertEquals(0, new BigDecimal(expected).compareTo(dec(actual)), why + ": " + actual); }

    Map<String, Object> campaign(String id) {
        var c = new HashMap<String, Object>(Map.of("id", id, "rules_version", "2026-11-time-r1", "reward_unit", "points_per_hour", "budget", 2000,
            "starts_at", OffsetDateTime.now().minusDays(1).toString(), "ends_at", OffsetDateTime.now().plusDays(30).toString(), "hold_days", 0, "daily_cap", 10));
        return c;
    }

    @Test @Order(1) void aTimeCampaignHasNoWonAndDefaultsTo1000PerHour() throws Exception {
        var bad = campaign("bad"); bad.put("base_points", 10000);
        assertEquals(400, http("boss", "POST", "/admin/rewards/campaigns", bad).code(), "a time campaign has no per-video won amount");
        var noBase = new HashMap<String, Object>(Map.of("id", "won", "rules_version", "r", "budget", 1000,
            "starts_at", OffsetDateTime.now().minusDays(1).toString(), "ends_at", OffsetDateTime.now().plusDays(1).toString()));
        assertEquals(400, http("boss", "POST", "/admin/rewards/campaigns", noBase).code(), "a won campaign still needs base_points");
        assertEquals(403, http("u1", "POST", "/admin/rewards/campaigns", campaign("t1")).code());
        Reply r = http("boss", "POST", "/admin/rewards/campaigns", campaign("t1"));
        assertEquals(201, r.code(), String.valueOf(r.body()));
        assertEquals("points_per_hour", r.body().path("reward_unit").asText());
        same("1000", r.body().path("points_per_hour"), "1 hour = 1,000p unless the operator says otherwise");
        assertEquals(0, r.body().path("base_points").asLong());
        assertThrows(Exception.class, () -> sql.update("UPDATE reward.campaign SET points_per_hour = 2000 WHERE id = 't1'"), "the rate is fixed once made");
        assertThrows(Exception.class, () -> sql.update("UPDATE reward.campaign SET reward_unit = 'won_per_video' WHERE id = 't1'"));
    }

    @Test @Order(2) void approvingCountsTheVideoBySecondsIntoAPointBalanceNotWon() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "국물왕")).code());
        record("u1", "soup", r21m);
        JsonNode me0 = http("u1", "GET", "/rewards/me", null).body();
        assertEquals("points_per_hour", me0.path("campaign").path("reward_unit").asText(), "the app learns the campaign pays by length");
        String sub = offer("u1", "soup");
        JsonNode review = http("boss", "GET", "/admin/rewards/review", null).body();
        same("350", review.get(0).path("time_points_if_approved"), "the operator sees what approving gives");
        Reply a = http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null);
        assertEquals(200, a.code(), String.valueOf(a.body()));
        assertTrue(a.body().path("points").isNull(), "no won");
        same("350", a.body().path("time_points"), "21 minutes = 350p");
        same("350", http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).body().path("time_points"), "approving twice counts once");
        JsonNode me = http("u1", "GET", "/rewards/me", null).body();
        assertEquals(0, me.path("pending").asLong(), "the won balance does not move");
        assertEquals(0, me.path("available").asLong());
        same("350", me.path("time_points").path("pending"), "waiting for the hold");
        same("0", me.path("time_points").path("confirmed"), "");
        same("1260", me.path("time_points").path("video_seconds"), "approved video time");
        same("1260", me.path("submissions").get(0).path("duration_s"), "each row says the length");
        same("350", me.path("submissions").get(0).path("time_points"), "and the points");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.ledger", Integer.class), "nothing in the won ledger");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.account", Integer.class));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.point_ledger WHERE kind = 'accrue'", Integer.class));
    }

    @Test @Order(3) void partsOfASecondAreKeptAndReleasedAfterTheHold() throws Exception {
        record("u1", "stew", rOdd);
        String sub = offer("u1", "stew");
        same("34.861111", http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).body().path("time_points"), "125.5 s × 1000 / 3600");
        assertEquals(2, http("boss", "POST", "/admin/rewards/release-due", null).body().path("released").asInt());
        JsonNode t = http("u1", "GET", "/rewards/me", null).body().path("time_points");
        same("0", t.path("pending"), "");
        same("384.861111", t.path("confirmed"), "kept below the point; the app rounds when it shows it");
        same("1385.5", t.path("video_seconds"), "");
        assertEquals(0, new BigDecimal("384.861111").compareTo(sql.queryForObject("SELECT points_spent FROM reward.campaign WHERE id = 't1'", BigDecimal.class)), "the campaign counts its points");
        assertEquals(385, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = 't1'", Long.class), "spent = the points rounded up, so 'spent < budget' still closes a full campaign");
    }

    @Test @Order(4) void withdrawingConsentBeforeTheHoldEndsTakesThePointsBack() throws Exception {
        record("u1", "rice", rWithdrawn);
        String sub = offer("u1", "rice");
        same("166.666667", http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).body().path("time_points"), "10 minutes");
        assertEquals(200, http("u1", "PUT", "/records/rice/consent", Map.of("train", false)).code());
        JsonNode r = http("boss", "POST", "/admin/rewards/release-due", null).body();
        assertEquals(1, r.path("revoked").asInt(), r.toString());
        JsonNode t = http("u1", "GET", "/rewards/me", null).body().path("time_points");
        same("0", t.path("pending"), "");
        same("384.861111", t.path("confirmed"), "unchanged");
        assertEquals(0, new BigDecimal("384.861111").compareTo(sql.queryForObject("SELECT points_spent FROM reward.campaign WHERE id = 't1'", BigDecimal.class)), "the campaign gets them back");
    }

    @Test @Order(5) void theCampaignCapIsInPointsAndBonusesStayWon() throws Exception {
        record("u1", "feast", r3h);
        String sub = offer("u1", "feast");
        Reply over = http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null);
        assertEquals(409, over.code());
        assertEquals("budget_exhausted", over.body().path("error").asText(), "3,000p does not fit in the 2,000p cap");
        String u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", String.class);
        Reply bonus = http("boss", "POST", "/admin/rewards/bonuses", Map.of("campaign_id", "t1", "user_id", u1, "kind", "streak_7d",
            "achievement_key", "week:2026-11-16", "evidence_note", "시험", "points", 1000));
        assertEquals(422, bonus.code(), "a won bonus is not paid out of a points campaign");
        JsonNode rec = http("boss", "GET", "/admin/rewards/reconcile", null).body();
        assertTrue(rec.path("ok").asBoolean(), rec.toString());
    }

    @Test @Order(6) void theBooksCannotBeEditedAndTheWonPathHasNoPoints() {
        assertThrows(Exception.class, () -> sql.update("UPDATE reward.point_ledger SET delta = 1"), "append only");
        assertThrows(Exception.class, () -> sql.update("DELETE FROM reward.point_ledger"));
        String sub = sql.queryForObject("SELECT id::text FROM reward.submission WHERE time_points IS NOT NULL LIMIT 1", String.class);
        assertThrows(Exception.class, () -> sql.update("UPDATE reward.submission SET points = 1 WHERE id = ?::uuid", sub), "one unit per submission");
        assertThrows(Exception.class, () -> sql.update("""
            INSERT INTO reward.campaign(id, rules_version, base_points, budget, starts_at, ends_at, reward_unit, points_per_hour)
            VALUES ('mix', 'r', 1000, 1000, now(), now() + interval '1 day', 'points_per_hour', 1000)"""), "a time campaign carries no won");
    }
}
