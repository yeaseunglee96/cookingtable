package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.SQLException;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.IntFunction;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * S15P31E109-560: the reward ledger under requests that arrive at the same time. Every call below is the real database
 * function on its own connection (its own transaction), started together behind a gate, on a disposable PostgreSQL 16
 * migrated by the real Flyway scripts. After each case the books must still balance: the reconcile view is empty, no
 * balance is negative, no campaign spends past its budget, and every point that left an account is in a live payout.
 * The server is started only to run Flyway (rewards off, so no background job touches the rows).
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class RewardConcurrencyTest {
    static final int THREADS = 8;
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    ExecutorService pool;
    int seq;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").setServerConfig("lc_messages", "C").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE race");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/race",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.reward.enabled=false", "--spring.datasource.hikari.maximum-pool-size=" + (THREADS * 2 + 2));
        sql = app.getBean(JdbcTemplate.class);   // pooled; each call borrows its own connection, so threads never share one
        pool = Executors.newFixedThreadPool(THREADS * 2);
    }
    @AfterAll void stop() throws Exception { if (pool != null) pool.shutdownNow(); if (app != null) app.close(); if (pg != null) pg.close(); }
    @AfterEach void booksBalance() { assertBooksBalance(); }

    // ---------- helpers ----------

    /** what one call returned: "ok:<value>" or "err:<sqlstate>:<message>" */
    String call(String q, Object... args) {
        try { return "ok:" + sql.queryForObject(q, Object.class, args); }
        catch (DataAccessException e) {
            Throwable t = e; while (t != null && !(t instanceof SQLException)) t = t.getCause();
            if (t == null) throw e;
            String m = t.getMessage().lines().findFirst().orElse("").replaceFirst("^ERROR: ", "");
            return "err:" + ((SQLException) t).getSQLState() + ":" + m;
        }
    }
    /** runs n calls at the same moment and returns what each one got */
    List<String> together(int n, IntFunction<String> task) throws Exception {
        CountDownLatch ready = new CountDownLatch(n), go = new CountDownLatch(1);
        List<Future<String>> fs = new ArrayList<>();
        for (int i = 0; i < n; i++) { int k = i; fs.add(pool.submit(() -> { ready.countDown(); go.await(); return task.apply(k); })); }
        ready.await(); go.countDown();
        List<String> out = new ArrayList<>(); for (Future<String> f : fs) out.add(f.get(60, TimeUnit.SECONDS));
        return out;
    }
    /**
     * Holds a row lock on another connection, starts n calls one after another (each queues behind the lock, in that order),
     * then lets go. Without this the calls rarely overlap closely enough to show a race; with it the overlap is certain.
     */
    List<String> queuedBehind(String lockSql, Object lockArg, int n, IntFunction<String> task) throws Exception {
        try (var c = pg.getDatabase("postgres", "race").getConnection()) {
            c.setAutoCommit(false);
            try (var st = c.prepareStatement(lockSql)) { st.setObject(1, lockArg); st.executeQuery().close(); }
            List<Future<String>> fs = new ArrayList<>();
            for (int i = 0; i < n; i++) { int k = i; fs.add(pool.submit(() -> task.apply(k))); Thread.sleep(300); }
            c.rollback();
            List<String> out = new ArrayList<>(); for (Future<String> f : fs) out.add(f.get(60, TimeUnit.SECONDS));
            return out;
        }
    }
    static long count(List<String> rs, String prefix) { return rs.stream().filter(r -> r.startsWith(prefix)).count(); }
    static String sha(String s) throws Exception { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8))); }

    UUID user() {
        UUID u = UUID.randomUUID(); int n = ++seq;
        sql.update("INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES (?, ?, ?)", u, "race-" + n, "race" + n);
        return u;
    }
    /** a saved record with three steps confirmed one by one and the given training consent */
    UUID record(UUID u, boolean train) {
        UUID r = UUID.randomUUID();
        sql.update("INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s) VALUES (?, ?, ?, '김치찌개', current_date, 120)", r, u, "c" + r);
        sql.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?, 1, ?)", r, train);
        sql.update("INSERT INTO app_service.step_revision(record_id, revision, analyzer, steps, fixed_count, confirm_mode) VALUES (?, 1, 'example-split', '[{},{},{}]'::jsonb, 0, 'step')", r);
        return r;
    }
    String campaign(long base, long budget) {
        String id = "race-" + (++seq);
        sql.update("INSERT INTO reward.campaign(id, rules_version, base_points, budget, daily_cap, monthly_cap, hold_days, starts_at, ends_at) "
                 + "VALUES (?, 'race', ?, ?, 100, 1000, 7, now() - interval '1 day', now() + interval '1 day')", id, base, budget);
        return id;
    }
    /** a submission that passed every automatic check and waits for the operator */
    UUID inReview(String campaign, UUID u) throws Exception {
        UUID s = UUID.randomUUID(), r = record(u, true);
        assertEquals("ok:in_review", call("SELECT reward.submit(?, ?, ?, NULL, ?, 120)", s, campaign, r, sha(s.toString())));
        return s;
    }
    /** a user who can take out money: verified account, adult, and the given points available */
    UUID payee(long points) {
        UUID u = user();
        sql.update("INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc, verified_at, adult_verified_at) VALUES (?, '004', 'x', 'x', now(), now())", u);
        if (points > 0) assertEquals("ok:true", call("SELECT reward.adjust(?, 'admin:race', ?, ?, 'seed')", u, points, "seed-" + u));
        return u;
    }
    long available(UUID u) { return sql.queryForObject("SELECT available FROM reward.account WHERE user_id = ?", Long.class, u); }

    void assertBooksBalance() {
        assertEquals(List.of(), sql.queryForList("SELECT * FROM reward.reconcile"), "reconcile view is empty");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.account WHERE pending < 0 OR available < 0", Integer.class), "no negative balance");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.campaign WHERE spent > budget", Integer.class), "no campaign over budget");
        // every point that left an account for a payout is in a payout that is still live (or paid); failed and cancelled ones came back once
        assertEquals(sql.queryForObject("SELECT coalesce(sum(amount), 0) FROM reward.payout WHERE state NOT IN ('failed','cancelled')", Long.class),
                     sql.queryForObject("SELECT coalesce(-sum(delta), 0) FROM reward.ledger WHERE kind IN ('payout','payout_reverse')", Long.class),
                     "money taken out = live payouts");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM (SELECT payout_id FROM reward.ledger WHERE kind = 'payout_reverse' GROUP BY payout_id HAVING count(*) > 1) x", Integer.class), "a payout is given back at most once");
    }

    // ---------- ④ payouts ----------

    @Test void payoutRequestsNeverTakeMoreThanTheBalance() throws Exception {
        UUID u = payee(10_000);
        List<String> rs = together(THREADS, i -> call("SELECT reward.request_payout(?, ?, ?, 5000)", UUID.randomUUID(), u, "k-" + i));
        assertEquals(2, count(rs, "ok:"), rs.toString());
        assertEquals(THREADS - 2, count(rs, "err:23514:insufficient points"), rs.toString());
        assertEquals(0, available(u));
    }

    @Test void theSameIdempotencyKeyMakesOnePayout() throws Exception {
        UUID u = payee(5_000);
        List<String> rs = together(THREADS, i -> call("SELECT reward.request_payout(?, ?, 'same-key', 5000)", UUID.randomUUID(), u));
        assertEquals(1, new HashSet<>(rs).size(), "every call got the same payout: " + rs);
        assertTrue(rs.get(0).startsWith("ok:"), rs.toString());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.payout WHERE user_id = ?", Integer.class, u));
        assertEquals(0, available(u));
    }

    UUID sendingPayout(UUID u) {
        UUID p = UUID.randomUUID();
        assertEquals("ok:" + p, call("SELECT reward.request_payout(?, ?, ?, 5000)", p, u, "k-" + p));
        assertEquals("ok:approved", call("SELECT reward.set_payout_state(?, 'approved')", p));
        return p;
    }

    @Test void paidAndFailedAtOnceSettleOnceAndGiveBackAtMostOnce() throws Exception {
        for (int round = 0; round < 20; round++) {
            UUID u = payee(5_000), p = sendingPayout(u);
            assertEquals("ok:true", call("SELECT reward.claim_payout(?, 'mock')", p));
            List<String> rs = together(4, i -> i % 2 == 0
                ? call("SELECT reward.set_payout_state(?, 'paid', 'mock', ?)", p, "ref-" + p)
                : call("SELECT reward.set_payout_state(?, 'failed', 'mock', NULL, 'bank_down')", p));
            String state = sql.queryForObject("SELECT state FROM reward.payout WHERE id = ?", String.class, p);
            assertEquals(2, count(rs, "ok:" + state), "the two calls asking for the final state agree: " + rs);
            assertEquals(2, count(rs, "err:23514:illegal payout transition"), "the other two are refused: " + rs);
            assertEquals(state.equals("failed") ? 5_000 : 0, available(u), "given back only when it failed");
        }
    }

    @Test void cancelAndSendAtOnceDoOnlyOne() throws Exception {
        for (int round = 0; round < 20; round++) {
            UUID u = payee(5_000), p = sendingPayout(u);
            List<String> rs = together(2, i -> i == 0
                ? call("SELECT reward.claim_payout(?, 'mock')", p)
                : call("SELECT reward.set_payout_state(?, 'cancelled')", p));
            String state = sql.queryForObject("SELECT state FROM reward.payout WHERE id = ?", String.class, p);
            if (state.equals("sending")) {
                assertEquals("ok:true", rs.get(0)); assertTrue(rs.get(1).startsWith("err:23514:illegal payout transition"), rs.toString());
                assertEquals(0, available(u));
            } else {
                assertEquals("cancelled", state); assertEquals("ok:false", rs.get(0), "the sender did not pick it up"); assertEquals("ok:cancelled", rs.get(1));
                assertEquals(5_000, available(u));
            }
        }
    }

    // ---------- ② operator decisions and the budget ----------

    @Test void approvalsStopAtTheBudget() throws Exception {
        String c = campaign(1_000, 3_000);
        List<UUID> subs = new ArrayList<>(); for (int i = 0; i < THREADS; i++) subs.add(inReview(c, user()));
        List<String> rs = together(THREADS, i -> call("SELECT reward.approve(?, 'admin:race')", subs.get(i)));
        assertEquals(3, count(rs, "ok:1000"), rs.toString());
        assertEquals(THREADS - 3, count(rs, "err:23514:budget exhausted"), rs.toString());
        assertEquals(3_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
    }

    @Test void approvingTheSameSubmissionAtOnceAccruesOnce() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID s = inReview(c, user());
        List<String> rs = together(THREADS, i -> call("SELECT reward.approve(?, 'admin:race')", s));
        assertEquals(List.of("ok:1000"), rs.stream().distinct().toList());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.ledger WHERE submission_id = ?", Integer.class, s));
        assertEquals(1_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
    }

    @Test void bonusesAndApprovalsShareOneBudget() throws Exception {
        String c = campaign(1_000, 5_000);
        List<UUID> subs = new ArrayList<>(), users = new ArrayList<>();
        for (int i = 0; i < 5; i++) { subs.add(inReview(c, user())); users.add(user()); }
        List<String> rs = together(10, i -> i < 5
            ? call("SELECT reward.approve(?, 'admin:race')", subs.get(i))
            : call("SELECT reward.grant_bonus(?, ?, ?, 'streak_7d', 'week:race', NULL, NULL, 7, 'seven days', 1000, 'admin:race')",
                   UUID.randomUUID(), c, users.get(i - 5)));
        assertEquals(5, count(rs, "ok:1000"), rs.toString());
        assertEquals(5_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
    }

    /** the operator's screen retries with the same bonus id; a retry that lands at the same moment must get the same answer */
    @Test void theSameBonusIdAtOnceGrantsOnceAndAnswersTheSame() throws Exception {
        // repeated: the later call can see the first one commit at any point of grant_bonus (the first run on merged master
        // found it between the id check and the achievement check)
        for (int round = 0; round < 10; round++) {
            String c = campaign(1_000, 100_000);
            UUID u = user(), b = UUID.randomUUID();
            List<String> rs = together(THREADS, i -> call("SELECT reward.grant_bonus(?, ?, ?, 'streak_7d', 'week:same', NULL, NULL, 7, 'seven days', 1000, 'admin:race')", b, c, u));
            assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.bonus WHERE user_id = ?", Integer.class, u));
            assertEquals(1_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
            assertEquals(List.of("ok:1000"), rs.stream().distinct().toList(), "every retry answers like the first");
        }
    }

    /** the app resends a submission with the same id when the network drops; two copies at the same moment must agree */
    @Test void theSameSubmissionIdAtOnceSubmitsOnceAndAnswersTheSame() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID u = user(), r = record(u, true), s = UUID.randomUUID();
        String h = sha(s.toString());
        List<String> rs = together(THREADS, i -> call("SELECT reward.submit(?, ?, ?, NULL, ?, 120)", s, c, r, h));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id = ?", Integer.class, r));
        assertEquals(List.of("ok:in_review"), rs.stream().distinct().toList(), "every resend answers like the first");
    }

    @Test void theSameBonusIdQueuedAtTheCampaignAnswersTheSame() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID u = user(), b = UUID.randomUUID();
        List<String> rs = queuedBehind("SELECT 1 FROM reward.campaign WHERE id = ? FOR UPDATE", c, 3,
            i -> call("SELECT reward.grant_bonus(?, ?, ?, 'streak_7d', 'week:queued', NULL, NULL, 7, 'seven days', 1000, 'admin:race')", b, c, u));
        assertEquals(1_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
        assertEquals(List.of("ok:1000"), rs.stream().distinct().toList(), "every retry answers like the first");
    }

    @Test void theSameAchievementWithTwoIdsIsRefusedWithTheUsualCode() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID u = user();
        List<String> rs = queuedBehind("SELECT 1 FROM reward.campaign WHERE id = ? FOR UPDATE", c, 3,
            i -> call("SELECT reward.grant_bonus(?, ?, ?, 'streak_7d', 'week:twice', NULL, NULL, 7, 'seven days', 1000, 'admin:race')", UUID.randomUUID(), c, u));
        assertEquals(1, count(rs, "ok:1000"), rs.toString());
        assertEquals(2, count(rs, "err:23505:bonus already granted"), "the API maps this message to 409 bonus_exists: " + rs);
        assertEquals(1_000L, sql.queryForObject("SELECT spent FROM reward.campaign WHERE id = ?", Long.class, c));
    }

    @Test void theSameSubmissionIdQueuedAtTheRecordAnswersTheSame() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID u = user(), r = record(u, true), s = UUID.randomUUID();
        String h = sha(s.toString());
        List<String> rs = queuedBehind("SELECT 1 FROM app_service.record WHERE id = ? FOR UPDATE", r, 3,
            i -> call("SELECT reward.submit(?, ?, ?, NULL, ?, 120)", s, c, r, h));
        assertEquals(List.of("ok:in_review"), rs.stream().distinct().toList(), "every resend answers like the first");
    }

    /** what the app can actually do: the same record sent twice (two new ids) at the same moment */
    @Test void theSameRecordTwiceAtOnceIsReviewedOnce() throws Exception {
        String c = campaign(1_000, 100_000);
        UUID u = user(), r = record(u, true);
        List<String> rs = together(THREADS, i -> { UUID s = UUID.randomUUID(); try { return call("SELECT reward.submit(?, ?, ?, NULL, ?, 120)", s, c, r, sha(s.toString())); } catch (Exception e) { throw new RuntimeException(e); } });
        assertEquals(1, count(rs, "ok:in_review"), rs.toString());
        assertEquals(THREADS - 1, count(rs, "ok:screened_out"), rs.toString());
        assertEquals("G3_first_video", sql.queryForObject("SELECT string_agg(DISTINCT reason, ',') FROM reward.submission WHERE record_id = ? AND state = 'screened_out'", String.class, r));
    }

    // ---------- ③ the daily release ----------

    UUID approvedLongAgo(String c, boolean keepConsent) throws Exception {
        UUID u = user(), r = record(u, true), s = UUID.randomUUID();
        assertEquals("ok:in_review", call("SELECT reward.submit(?, ?, ?, NULL, ?, 120)", s, c, r, sha(s.toString())));
        assertEquals("ok:1000", call("SELECT reward.approve(?, 'admin:race', now() - interval '8 days')", s));
        if (!keepConsent) sql.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?, 2, false)", r);
        return s;
    }

    @Test void twoReleaseRunsAtOnceReleaseEachOnce() throws Exception {
        String c = campaign(1_000, 100_000);
        for (int i = 0; i < 6; i++) approvedLongAgo(c, true);
        List<String> rs = together(4, i -> call("SELECT sum(released) FROM reward.release_due()"));
        assertEquals(6, rs.stream().mapToLong(x -> Long.parseLong(x.substring(3))).sum(), rs.toString());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM reward.submission WHERE campaign_id = ? AND state <> 'released'", Integer.class, c));
    }

    /**
     * The daily release takes back a submission whose consent was withdrawn, which touches the campaign, while still holding the
     * accounts it released before. An operator approving at the same moment holds the campaign and wants an account. Each round
     * runs both together; a deadlock (40P01) would throw away one of them.
     */
    @Test void releaseAndApprovalAtOnceDoNotDeadlock() throws Exception {
        List<String> all = new ArrayList<>();
        for (int round = 0; round < 10; round++) {
            String c = campaign(1_000, 1_000_000);
            List<UUID> due = new ArrayList<>(), review = new ArrayList<>();
            for (int i = 0; i < 6; i++) due.add(approvedLongAgo(c, i % 2 == 0));
            // the same people have a new video waiting: approving it wants the account the release is holding
            for (UUID d : due) review.add(inReview(c, sql.queryForObject("SELECT user_id FROM reward.submission WHERE id = ?", UUID.class, d)));
            List<String> rs = together(7, i -> i == 0 ? call("SELECT sum(released) FROM reward.release_due()") : call("SELECT reward.approve(?, 'admin:race')", review.get(i - 1)));
            all.addAll(rs);
        }
        assertEquals(0, count(all, "err:40P01"), "deadlocks: " + count(all, "err:40P01") + " " + all.stream().filter(x -> x.startsWith("err:")).toList());
        assertEquals(0, count(all, "err:"), all.stream().filter(x -> x.startsWith("err:")).toList().toString());
    }

    /**
     * The same meeting made certain: the approval queues first at the campaign, then the release locks the account of the
     * person it releases and queues at the campaign to take back a withdrawn one. When the campaign is let go the approval
     * gets it and wants that account.
     */
    @Test void releaseAndApprovalQueuedAtTheCampaignDoNotDeadlock() throws Exception {
        String c = campaign(1_000, 1_000_000);
        UUID x = approvedLongAgo(c, true), y = approvedLongAgo(c, true);
        // the release walks submissions in the database's uuid order (Java's UUID.compareTo differs): the kept one must come first
        boolean xFirst = sql.queryForObject("SELECT ?::uuid < ?::uuid", Boolean.class, x, y);
        UUID kept = xFirst ? x : y, gone = xFirst ? y : x;
        sql.update("INSERT INTO app_service.consent_event(record_id, seq, train) SELECT record_id, 2, false FROM reward.submission WHERE id = ?", gone);
        UUID waiting = inReview(c, sql.queryForObject("SELECT user_id FROM reward.submission WHERE id = ?", UUID.class, kept));
        List<String> rs = queuedBehind("SELECT 1 FROM reward.campaign WHERE id = ? FOR UPDATE", c, 2,
            i -> i == 0 ? call("SELECT reward.approve(?, 'admin:race')", waiting) : call("SELECT sum(released) FROM reward.release_due()"));
        assertEquals(0, count(rs, "err:"), rs.toString());
    }
}
