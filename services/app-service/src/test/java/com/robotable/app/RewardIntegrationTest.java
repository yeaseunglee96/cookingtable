package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;

import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Rewards end to end (S15P31E109-484): real HTTP, Flyway V1~V11, disposable PostgreSQL 16 and a stand-in request-service
 * that answers GET /api/v1/requests/{id} like a finished media analysis. Payouts go to the mock provider only.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class RewardIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    HttpServer requests;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    /** request id → {state, sha256, duration_s} the stand-in request-service reports */
    final Map<UUID, String[]> uploads = new ConcurrentHashMap<>();
    final UUID r1 = UUID.randomUUID(), r2 = UUID.randomUUID(), r3 = UUID.randomUUID(), r4 = UUID.randomUUID(), r5 = UUID.randomUUID();
    static String sha(char c) { return String.valueOf(c).repeat(64); }

    @BeforeAll void start() throws Exception {
        uploads.put(r1, new String[]{"succeeded", sha('a'), "240.0"});
        uploads.put(r2, new String[]{"running", sha('b'), "240.0"});
        uploads.put(r3, new String[]{"succeeded", sha('a'), "240.0"});   // the same file as r1, from someone else
        uploads.put(r4, new String[]{"succeeded", sha('c'), "45.0"});    // too short
        uploads.put(r5, new String[]{"succeeded", sha('d'), "300.0"});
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
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE reward_test");
        byte[] key = new byte[32]; new java.security.SecureRandom().nextBytes(key);
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/reward_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header",
            "--app.reward.enabled=true", "--app.reward.payout-provider=mock", "--app.reward.account-key=" + Base64.getEncoder().encodeToString(key),
            "--app.reward.send-interval-ms=3600000", "--app.dev-admin-owners=boss",
            "--app.request-service-url=http://127.0.0.1:" + requests.getAddress().getPort());
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (requests != null) requests.stop(0); }

    Reply http(String owner, String method, String path, Object body, String... headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        for (int i = 0; i + 1 < headers.length; i += 2) b.header(headers[i], headers[i + 1]);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    /** a saved record with three steps confirmed one by one and training consent */
    void record(String owner, String id, UUID request, boolean train) throws Exception {
        var rec = new java.util.HashMap<String, Object>(Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-06", "duration_s", 240, "share_mark", true));
        if (request != null) rec.put("request_id", request.toString());
        assertEquals(200, http(owner, "PUT", "/records/" + id, rec).code());
        var steps = List.of(Map.of("label", "손질", "start_s", 0, "end_s", 60, "confirmed", true), Map.of("label", "볶기", "start_s", 60, "end_s", 180, "confirmed", true),
            Map.of("label", "담기", "start_s", 180, "end_s", 240, "confirmed", true));
        assertEquals(201, http(owner, "POST", "/records/" + id + "/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps, "confirm_mode", "step")).code());
        assertEquals(200, http(owner, "PUT", "/records/" + id + "/consent", Map.of("train", train)).code());
    }
    long available(String owner) throws Exception { return http(owner, "GET", "/rewards/me", null).body().path("available").asLong(); }

    @Test @Order(1) void onlyOperatorsOpenCampaigns() throws Exception {
        var c = Map.of("id", "c1", "rules_version", "2026-11-r1", "base_points", 3000, "step_bonus", 1000, "budget", 100000,
            "starts_at", OffsetDateTime.now().minusDays(1).toString(), "ends_at", OffsetDateTime.now().plusDays(30).toString(), "hold_days", 0);
        assertEquals(403, http("u1", "POST", "/admin/rewards/campaigns", c).code());
        assertEquals(401, http(null, "POST", "/admin/rewards/campaigns", c).code());
        assertEquals(201, http("boss", "POST", "/admin/rewards/campaigns", c).code());
        assertEquals(409, http("boss", "POST", "/admin/rewards/campaigns", c).code());
        var big = new java.util.HashMap<String, Object>(c); big.put("id", "big"); big.put("base_points", 60000);
        Reply r = http("boss", "POST", "/admin/rewards/campaigns", big);
        assertEquals(422, r.code(), "over 50,000 per video (the other-income tax floor) is refused by the database");
        assertEquals("rule_violation", r.body().path("error").asText());
    }

    @Test @Order(2) void aFinishedUploadGoesToReview() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리왕")).code());
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "집밥러")).code());
        record("u1", "rec1", r1, true);
        Reply s = http("u1", "POST", "/rewards/submissions", Map.of("client_id", "rec1"));
        assertEquals(200, s.code());
        assertEquals("in_review", s.body().path("state").asText());
        assertEquals(6, s.body().path("checks").size());
        for (JsonNode c : s.body().path("checks")) assertTrue(c.path("passed").asBoolean(), c.toString());
        assertEquals(s.body().path("submission_id").asText(), http("u1", "POST", "/rewards/submissions", Map.of("client_id", "rec1")).body().path("submission_id").asText(),
            "offering the same record again answers the earlier offer");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.submission", Integer.class));
    }

    @Test @Order(3) void whatTheServerSawDecides() throws Exception {
        record("u1", "noup", null, true);
        assertEquals("upload_required", http("u1", "POST", "/rewards/submissions", Map.of("client_id", "noup")).body().path("error").asText());
        record("u1", "busy", r2, true);
        Reply busy = http("u1", "POST", "/rewards/submissions", Map.of("client_id", "busy"));
        assertEquals(409, busy.code());
        assertEquals("analysis_not_finished", busy.body().path("error").asText());
        record("u2", "copy", r3, true);
        Reply copy = http("u2", "POST", "/rewards/submissions", Map.of("client_id", "copy"));
        assertEquals("screened_out", copy.body().path("state").asText(), "someone else's file (same sha256) does not pass G3");
        assertTrue(copy.body().path("reason").asText().contains("G3_first_video"));
        record("u2", "short", r4, true);
        assertTrue(http("u2", "POST", "/rewards/submissions", Map.of("client_id", "short")).body().path("reason").asText().contains("G2_min_duration"));
        assertEquals(404, http("u2", "POST", "/rewards/submissions", Map.of("client_id", "nope")).code());
    }

    @Test @Order(4) void approvedPointsWaitThenBecomeAvailable() throws Exception {
        Reply review = http("boss", "GET", "/admin/rewards/review", null);
        assertEquals(200, review.code());
        assertEquals(1, review.body().size());
        String sub = review.body().get(0).path("submission_id").asText();
        assertEquals(403, http("u1", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).code());
        assertEquals(4000, http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).body().path("points").asLong());
        assertEquals(4000, http("boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null).body().path("points").asLong(), "approving twice pays once");
        JsonNode me = http("u1", "GET", "/rewards/me", null).body();
        assertEquals(4000, me.path("pending").asLong());
        assertEquals(0, me.path("available").asLong());
        record("u1", "rec5", r5, true);
        String sub5 = http("u1", "POST", "/rewards/submissions", Map.of("client_id", "rec5")).body().path("submission_id").asText();
        http("boss", "POST", "/admin/rewards/submissions/" + sub5 + "/approve", null);
        assertEquals(2, http("boss", "POST", "/admin/rewards/release-due", null).body().path("released").asInt());
        assertEquals(8000, available("u1"));
    }

    @Test @Order(5) void aPayoutNeedsAnOwnCheckedAccountAndAnAdult() throws Exception {
        String key1 = "payout-k1-0001";
        assertEquals("payout_method_unverified", http("u1", "POST", "/rewards/payouts", Map.of("amount", 6000), "Idempotency-Key", key1).body().path("error").asText());
        assertEquals(200, http("u1", "PUT", "/rewards/payout-method", Map.of("bank_code", "088", "account_number", "110123456789", "holder_name", "홍길동")).code());
        String stored = sql.queryForObject("SELECT account_enc FROM reward.payout_method", String.class);
        assertFalse(stored.contains("110123456789"), "the account number is stored sealed");
        String u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", String.class);
        assertEquals(200, http("boss", "POST", "/admin/rewards/payout-methods/" + u1 + "/verify", Map.of("account", true, "reason", "1원 인증 확인")).code());
        assertEquals("adult_verification_required", http("u1", "POST", "/rewards/payouts", Map.of("amount", 6000), "Idempotency-Key", key1).body().path("error").asText());
        http("boss", "POST", "/admin/rewards/payout-methods/" + u1 + "/verify", Map.of("adult", true, "reason", "본인인증 성인 확인"));
        assertEquals("below_minimum", http("u1", "POST", "/rewards/payouts", Map.of("amount", 3000), "Idempotency-Key", "payout-small-01").body().path("error").asText());
        assertEquals("insufficient_points", http("u1", "POST", "/rewards/payouts", Map.of("amount", 9000), "Idempotency-Key", "payout-big-0001").body().path("error").asText());
        Reply p = http("u1", "POST", "/rewards/payouts", Map.of("amount", 6000), "Idempotency-Key", key1);
        assertEquals(200, p.code());
        assertEquals("requested", p.body().path("state").asText());
        assertEquals(p.body().path("payout_id").asText(), http("u1", "POST", "/rewards/payouts", Map.of("amount", 6000), "Idempotency-Key", key1).body().path("payout_id").asText(),
            "the same key is the same payout");
        assertEquals(2000, available("u1"), "taken once");
        String id = p.body().path("payout_id").asText();
        assertEquals(0, http("boss", "POST", "/admin/rewards/send-approved", null).body().path("sent").asInt(), "nothing is sent before an operator approves");
        http("boss", "POST", "/admin/rewards/payouts/" + id + "/approve", null);
        assertEquals(1, http("boss", "POST", "/admin/rewards/send-approved", null).body().path("sent").asInt());
        assertEquals("paid", sql.queryForObject("SELECT state FROM reward.payout WHERE id = ?::uuid", String.class, id));
        assertEquals("mock-" + id, sql.queryForObject("SELECT provider_ref FROM reward.payout WHERE id = ?::uuid", String.class, id));
    }

    @Test @Order(6) void aFailedTransferGivesThePointsBack() throws Exception {
        String u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", String.class);
        http("boss", "POST", "/admin/rewards/adjust", Map.of("user_id", u1, "delta", 4000, "key", "test-topup", "reason", "시험 적립"));
        http("u1", "PUT", "/rewards/payout-method", Map.of("bank_code", "000", "account_number", "999999999", "holder_name", "홍길동"));
        assertEquals("payout_method_unverified", http("u1", "POST", "/rewards/payouts", Map.of("amount", 5000), "Idempotency-Key", "payout-k2-0002").body().path("error").asText(),
            "a changed account must be checked again");
        http("boss", "POST", "/admin/rewards/payout-methods/" + u1 + "/verify", Map.of("account", true, "reason", "1원 인증 확인"));
        String id = http("u1", "POST", "/rewards/payouts", Map.of("amount", 5000), "Idempotency-Key", "payout-k2-0002").body().path("payout_id").asText();
        assertEquals(1000, available("u1"));
        http("boss", "POST", "/admin/rewards/payouts/" + id + "/approve", null);
        http("boss", "POST", "/admin/rewards/send-approved", null);
        assertEquals("failed", sql.queryForObject("SELECT state FROM reward.payout WHERE id = ?::uuid", String.class, id));
        assertEquals(6000, available("u1"), "the 5,000 come back once");
        assertEquals(409, http("boss", "POST", "/admin/rewards/payouts/" + id + "/approve", null).code(), "a failed payout cannot be approved again");
        JsonNode rec = http("boss", "GET", "/admin/rewards/reconcile", null).body();
        assertTrue(rec.path("ok").asBoolean(), rec.toString());
        assertEquals(403, http("u1", "GET", "/admin/rewards/reconcile", null).code());
    }

    @Test @Order(7) void extraRewardsAreGivenByHandOncePerAchievement() throws Exception {
        String u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", String.class);
        String u2 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u2'", String.class);
        String rec1 = sql.queryForObject("SELECT id FROM app_service.record WHERE client_id = 'rec1'", String.class);
        String rec2 = sql.queryForObject("SELECT id FROM app_service.record WHERE client_id = 'copy'", String.class);
        long before = available("u1");
        String bid = UUID.randomUUID().toString();
        var streak = new java.util.HashMap<String, Object>(Map.of("bonus_id", bid, "user_id", u1, "kind", "streak_7d", "achievement_key", "week:2026-11-02",
            "record_id", rec1, "evidence_metric", 7, "evidence_note", "11/2~11/8 매일 기록 확인", "points", 2000));
        assertEquals(403, http("u1", "POST", "/admin/rewards/bonuses", streak).code(), "only operators");
        Reply g = http("boss", "POST", "/admin/rewards/bonuses", streak);
        assertEquals(200, g.code(), String.valueOf(g.body()));
        assertEquals("approved", g.body().path("state").asText());
        assertEquals(bid, http("boss", "POST", "/admin/rewards/bonuses", streak).body().path("bonus_id").asText(), "a retry with the same bonus_id answers the first grant");
        streak.put("bonus_id", UUID.randomUUID().toString());
        Reply twice = http("boss", "POST", "/admin/rewards/bonuses", streak);
        assertEquals(409, twice.code());
        assertEquals("bonus_already_granted", twice.body().path("error").asText(), "the same achievement is paid once");
        var other = new java.util.HashMap<String, Object>(streak); other.put("bonus_id", UUID.randomUUID().toString()); other.put("achievement_key", "week:x"); other.put("record_id", rec2);
        assertEquals("record_not_owned", http("boss", "POST", "/admin/rewards/bonuses", other).body().path("error").asText());
        other.remove("record_id"); other.put("points", 60000);
        assertEquals(400, http("boss", "POST", "/admin/rewards/bonuses", other).code(), "over 50,000 per grant is refused");
        var views = new java.util.HashMap<String, Object>(Map.of("user_id", u1, "kind", "external_views", "achievement_key", "https://www.instagram.com/reel/abc",
            "evidence_url", "https://www.instagram.com/reel/abc", "evidence_metric", 15000, "evidence_note", "워터마크·조회수 확인", "points", 1000));
        String vid = http("boss", "POST", "/admin/rewards/bonuses", views).body().path("bonus_id").asText();
        assertEquals("revoked", http("boss", "POST", "/admin/rewards/bonuses/" + vid + "/revoke", Map.of("reason", "워터마크 없음")).body().path("state").asText());
        JsonNode ev = http("boss", "GET", "/admin/rewards/users/" + u1 + "/evidence", null).body();
        assertTrue(ev.path("best_streak_days").isInt() && ev.path("published_posts").isArray() && ev.path("bonuses").size() == 2, ev.toString());
        assertEquals(2, http("u1", "GET", "/rewards/me", null).body().path("bonuses").size());
        assertEquals(403, http("u2", "GET", "/admin/rewards/users/" + u2 + "/evidence", null).code());
        http("boss", "POST", "/admin/rewards/release-due", null);
        assertEquals(before + 2000, available("u1"), "after the hold the extra 2,000 can be withdrawn; the revoked one never");
        assertTrue(http("boss", "GET", "/admin/rewards/reconcile", null).body().path("ok").asBoolean());
    }

    @Test @Order(8) void deletingARewardedAccountKeepsThePaymentHistoryWithoutTheName() throws Exception {
        String u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", String.class);
        long ledger = sql.queryForObject("SELECT count(*) FROM reward.ledger WHERE user_id = ?::uuid", Long.class, u1);
        String pending = http("u1", "POST", "/rewards/payouts", Map.of("amount", 5000), "Idempotency-Key", "payout-k3-0003").body().path("payout_id").asText();
        assertEquals(409, http("u1", "DELETE", "/me", null).code(), "not while a payout is on its way");
        http("boss", "POST", "/admin/rewards/payouts/" + pending + "/cancel", null);
        // S15P31E109-558: the voice (TTS) usage rows pointed at the user row, which stays here: they must go with the account
        sql.update("INSERT INTO app_service.tts_usage(user_id, style, voice, chars) VALUES (?::uuid, 'speed', 'Aoede', 40)", u1);
        assertEquals(204, http("u1", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE user_id = ?::uuid", Integer.class, u1), "voice usage rows are erased even when the user row stays");
        var user = sql.queryForMap("SELECT owner_id, nickname FROM app_service.app_user WHERE id = ?::uuid", u1);
        assertTrue(((String) user.get("owner_id")).startsWith("deleted:"));
        assertTrue(((String) user.get("nickname")).startsWith("deleted-"));
        assertEquals(ledger + 2, sql.queryForObject("SELECT count(*) FROM reward.ledger WHERE user_id = ?::uuid", Long.class, u1), "history kept (+ the cancelled payout and its return)");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.payout_method WHERE user_id = ?::uuid", Integer.class, u1), "bank account erased");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.bonus WHERE user_id = ?::uuid AND evidence_url IS NOT NULL", Integer.class, u1), "extra-reward evidence that could point back to the person is erased");
        assertEquals(2, sql.queryForObject("SELECT count(*) FROM reward.bonus WHERE user_id = ?::uuid", Integer.class, u1), "but the grants themselves stay");
        assertEquals(List.of("삭제된 기록"), sql.queryForList("SELECT DISTINCT dish FROM app_service.record WHERE user_id = ?::uuid", String.class, u1), "only rewarded records stay, without the dish");
        assertEquals(2, sql.queryForObject("SELECT count(*) FROM app_service.record WHERE user_id = ?::uuid", Integer.class, u1));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_revision s JOIN app_service.record r ON r.id = s.record_id WHERE r.user_id = ?::uuid", Integer.class, u1));
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "다시왔어요")).code(), "the same login starts a new, empty account");
        assertEquals(204, http("u2", "DELETE", "/me", null).code(), "someone with only screened-out offers is kept the same way");
        assertTrue(http("boss", "GET", "/admin/rewards/reconcile", null).body().path("ok").asBoolean());
    }

    @Test @Order(9) void anAccountWithoutRewardsIsStillDeletedCompletely() throws Exception {
        assertEquals(201, http("u9", "POST", "/users", Map.of("nickname", "그냥사용자")).code());
        record("u9", "plain", null, false);
        assertEquals(204, http("u9", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE nickname = '그냥사용자'", Integer.class));
    }

    // ---------- S15P31E109-558: one sender per payout, and a payout left in "sending" is asked again ----------
    /** counts how often each payout id reaches the provider; can be told to fail or to take its time */
    static class CountingProvider implements RewardJobs.PayoutProvider {
        final Map<UUID, AtomicInteger> asked = new ConcurrentHashMap<>();
        volatile boolean down;
        volatile long takes;
        public String name() { return "mock"; }
        public RewardJobs.Result send(RewardJobs.Transfer t) {
            asked.computeIfAbsent(t.payoutId(), k -> new AtomicInteger()).incrementAndGet();
            if (takes > 0) try { Thread.sleep(takes); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            if (down) throw new IllegalStateException("provider down");
            return RewardJobs.MOCK.send(t);
        }
        int times(String id) { AtomicInteger n = asked.get(UUID.fromString(id)); return n == null ? 0 : n.get(); }
    }

    /** the same job code with a provider of the test's choosing (the minute job is off here: send-interval is an hour) */
    RewardJobs jobsWith(RewardJobs.PayoutProvider p) {
        return new RewardJobs(sql, app.getBean(Reward.class)) { @Override PayoutProvider provider() { return p; } };
    }

    /** a new person with 5,000 withdrawable points, a checked account at the given bank and an approved payout, ready to be sent */
    String approvedPayout(String owner, String bank) throws Exception {
        assertEquals(201, http(owner, "POST", "/users", Map.of("nickname", owner)).code());
        String user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", String.class, owner);
        assertEquals(200, http("boss", "POST", "/admin/rewards/adjust", Map.of("user_id", user, "delta", 5000, "key", "top-" + owner, "reason", "시험 적립")).code());
        assertEquals(200, http(owner, "PUT", "/rewards/payout-method", Map.of("bank_code", bank, "account_number", "110123456789", "holder_name", "홍길동")).code());
        assertEquals(200, http("boss", "POST", "/admin/rewards/payout-methods/" + user + "/verify", Map.of("account", true, "adult", true, "reason", "시험 확인")).code());
        String id = http(owner, "POST", "/rewards/payouts", Map.of("amount", 5000), "Idempotency-Key", "payout-" + owner + "-0001").body().path("payout_id").asText();
        assertEquals(200, http("boss", "POST", "/admin/rewards/payouts/" + id + "/approve", null).code());
        return id;
    }

    /** as if the payout had entered "sending" this long ago */
    void ageSending(String payout, String sendingFor, String lastTry) {
        sql.update("UPDATE reward.payout SET sending_at = clock_timestamp() - ?::interval, last_try_at = clock_timestamp() - ?::interval WHERE id = ?::uuid", sendingFor, lastTry, payout);
    }
    String state(String payout) { return sql.queryForObject("SELECT state FROM reward.payout WHERE id = ?::uuid", String.class, payout); }

    String stuck;   // a payout whose sender stopped right after the claim, used by the next tests

    @Test @Order(10) void ofTwoCallersForOneApprovedPayoutOnlyOneSendsAndRacingSendersSendEachOnce() throws Exception {
        stuck = approvedPayout("claimer", "088");
        assertTrue(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'mock')", Boolean.class, stuck), "the first caller gets the payout");
        assertFalse(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'mock')", Boolean.class, stuck), "the second caller must not send it as well");
        assertEquals("sending", state(stuck));
        assertNotNull(sql.queryForObject("SELECT sending_at FROM reward.payout WHERE id = ?::uuid", Object.class, stuck), "when it became sending is kept");

        List<String> ids = new ArrayList<>();
        for (int i = 1; i <= 6; i++) ids.add(approvedPayout("racer" + i, "088"));
        var provider = new CountingProvider();
        provider.takes = 60;   // a slow provider keeps the window between "listed" and "claimed" open for the others
        RewardJobs jobs = jobsWith(provider);
        int senders = 4;
        var gate = new CyclicBarrier(senders);
        ExecutorService pool = Executors.newFixedThreadPool(senders);
        try {
            List<Future<Integer>> runs = new ArrayList<>();
            for (int i = 0; i < senders; i++) runs.add(pool.submit(() -> { gate.await(); return jobs.sendApproved(); }));
            int done = 0;
            for (Future<Integer> f : runs) done += f.get();
            assertEquals(6, done, "every payout ended once, in exactly one of the runs");
        } finally { pool.shutdownNow(); }
        for (String id : ids) {
            assertEquals(1, provider.times(id), "payout " + id + " reached the provider once");
            assertEquals("paid", state(id));
        }
        assertEquals(0, provider.times(stuck), "the claimed one is not the job's to send again yet");
        assertTrue(http("boss", "GET", "/admin/rewards/reconcile", null).body().path("ok").asBoolean());
    }

    @Test @Order(11) void aPayoutLeftSendingIsAskedAgainWithTheSameIdAndEndsPaidOnce() throws Exception {
        var provider = new CountingProvider();
        RewardJobs jobs = jobsWith(provider);
        assertEquals(0, jobs.sendApproved());
        assertEquals(0, provider.times(stuck), "just claimed: its sender may still be on the phone with the provider");
        ageSending(stuck, "30 minutes", "11 minutes");
        provider.down = true;
        assertEquals(0, jobs.sendApproved(), "the provider is down: no answer, nothing settled");
        assertEquals(1, provider.times(stuck), "it was asked again, with its own id");
        assertEquals("sending", state(stuck));
        provider.down = false;
        assertEquals(0, jobs.sendApproved());
        assertEquals(1, provider.times(stuck), "asked again only after another 10 minutes (the last try was just now)");
        ageSending(stuck, "45 minutes", "11 minutes");
        assertEquals(1, jobs.sendApproved());
        assertEquals(2, provider.times(stuck));
        assertEquals("paid", state(stuck));
        assertEquals("mock-" + stuck, sql.queryForObject("SELECT provider_ref FROM reward.payout WHERE id = ?::uuid", String.class, stuck));
        assertEquals(0, jobs.sendApproved(), "paid is final");
        assertEquals(2, provider.times(stuck));
    }

    @Test @Order(12) void aStuckPayoutThatTheProviderRefusesGivesThePointsBackOnce() throws Exception {
        String id = approvedPayout("refused", "000");   // the mock provider refuses bank 000
        assertTrue(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'mock')", Boolean.class, id));
        assertEquals(0, available("refused"), "the 5,000 are taken while it is sending");
        ageSending(id, "20 minutes", "20 minutes");
        var provider = new CountingProvider();
        assertEquals(1, jobsWith(provider).sendApproved());
        assertEquals("failed", state(id));
        assertEquals("mock_rejected", sql.queryForObject("SELECT failure_code FROM reward.payout WHERE id = ?::uuid", String.class, id));
        assertEquals(5000, available("refused"), "the provider's answer, not a timer, decides: refused, so the points return");
        assertEquals(0, jobsWith(provider).sendApproved());
        assertEquals(5000, available("refused"), "once");
        assertTrue(http("boss", "GET", "/admin/rewards/reconcile", null).body().path("ok").asBoolean());
    }

    @Test @Order(13) void aStuckPayoutIsLeftAloneWhenAnotherProviderHasItOrTheAccountChanged() throws Exception {
        var provider = new CountingProvider();
        RewardJobs jobs = jobsWith(provider);
        // sent to another provider: asking this one would be a first send there
        String other = approvedPayout("otherpay", "088");
        assertTrue(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'someone-else')", Boolean.class, other));
        ageSending(other, "3 hours", "3 hours");
        // the account changed after the first try: the provider may already have paid the old one
        String moved = approvedPayout("movedacct", "088");
        assertTrue(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'mock')", Boolean.class, moved));
        ageSending(moved, "3 hours", "20 minutes");
        assertEquals(200, http("movedacct", "PUT", "/rewards/payout-method", Map.of("bank_code", "004", "account_number", "999888777666", "holder_name", "홍길동")).code());
        assertEquals(0, jobs.sendApproved());
        assertEquals(0, provider.times(other));
        assertEquals(0, provider.times(moved));
        assertEquals("sending", state(other));
        assertEquals("sending", state(moved), "not failed: nothing says the money did not leave");
        assertEquals(0, available("movedacct"));
        // the operator sees both, counted from when they became sending
        List<String> seen = new ArrayList<>();
        for (JsonNode n : http("boss", "GET", "/admin/rewards/reconcile", null).body().path("stuck_sending")) seen.add(n.path("payout_id").asText());
        assertTrue(seen.contains(other) && seen.contains(moved), seen.toString());
        // the lease: of two callers allowed to ask again, one wins
        ageSending(moved, "3 hours", "20 minutes");
        assertTrue(sql.queryForObject("SELECT reward.reclaim_payout(?::uuid, 'mock', interval '10 minutes')", Boolean.class, moved));
        assertFalse(sql.queryForObject("SELECT reward.reclaim_payout(?::uuid, 'mock', interval '10 minutes')", Boolean.class, moved));
        assertFalse(sql.queryForObject("SELECT reward.reclaim_payout(?::uuid, 'someone-else', interval '0 minutes')", Boolean.class, moved), "only the provider that was asked first");
    }

    @Test @Order(14) void deletingAnAccountWaitsForTheStuckPayoutAndWorksOnceItIsSettled() throws Exception {
        String id = approvedPayout("leaver", "088");
        assertTrue(sql.queryForObject("SELECT reward.claim_payout(?::uuid, 'mock')", Boolean.class, id));
        assertEquals(409, http("leaver", "DELETE", "/me", null).code(), "a payout still sending stops the deletion");
        ageSending(id, "15 minutes", "15 minutes");
        assertEquals(1, jobsWith(new CountingProvider()).sendApproved());
        assertEquals("paid", state(id));
        assertEquals(204, http("leaver", "DELETE", "/me", null).code(), "settled: the person can leave");
    }
}
