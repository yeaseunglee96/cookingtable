package com.robotable.app;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * The two reward jobs (S15P31E109-484).
 * <ul>
 *   <li>releaseDue: once a day, moves approved points whose hold days are over from pending to available
 *       (reward.release_due re-checks the training consent and claws back instead when it was withdrawn).</li>
 *   <li>sendApproved: payouts an operator approved go approved → sending → paid / failed through the payout provider.
 *       failed gives the points back in the same transaction (reward.set_payout_state).</li>
 * </ul>
 * The only provider is "mock" (no money moves). app.reward.payout-provider=none (default) leaves approved payouts waiting.
 * A payout id is the provider's idempotency key, so a crash between "sending" and the answer can be asked again, never
 * sent twice; payouts stuck in "sending" show in the operator's reconcile view.
 *
 * S15P31E109-558 closed two holes in sendApproved:
 * <ul>
 *   <li>The claim approved → sending is reward.claim_payout, one UPDATE ... WHERE state = 'approved': only the caller whose
 *       UPDATE changed the row sends. (set_payout_state answers "sending" to a second caller as well, so the minute job and the
 *       operator's "send now" could both send the same payout.)</li>
 *   <li>A payout left in "sending" (the server stopped, or the provider threw) used to be looked at by nobody: the points stayed
 *       taken and deleting the account stayed 409. Now it is asked again after {@link #ASK_AGAIN_AFTER} with the same payout id
 *       (the idempotency key), and only the caller that wins reward.reclaim_payout asks. It is never marked failed without the
 *       provider's answer: a failed payout gives the points back, and the provider may already have paid.</li>
 * </ul>
 */
@Component
@EnableScheduling
class RewardJobs {
    private static final Logger log = LoggerFactory.getLogger(RewardJobs.class);

    /** one transfer; the provider must treat payoutId as an idempotency key */
    record Transfer(UUID payoutId, long netAmount, String bankCode, String account, String holder) {}
    record Result(boolean paid, String ref, String failure) {}
    interface PayoutProvider { String name(); Result send(Transfer t); }

    /** test and demo provider: pays everything except bank code 000, which it refuses like a closed account would be */
    static final PayoutProvider MOCK = new PayoutProvider() {
        public String name() { return "mock"; }
        public Result send(Transfer t) { return "000".equals(t.bankCode()) ? new Result(false, null, "mock_rejected") : new Result(true, "mock-" + t.payoutId(), null); }
    };

    private final JdbcTemplate db;
    private final Reward reward;

    RewardJobs(JdbcTemplate db, Reward reward) { this.db = db; this.reward = reward; }

    PayoutProvider provider() { return "mock".equals(reward.provider) ? MOCK : null; }

    @Scheduled(cron = "0 40 4 * * *", zone = "Asia/Seoul")
    void nightly() { if (reward.enabled) log.info("reward release: {}", releaseDue()); }

    @Scheduled(fixedDelayString = "${app.reward.send-interval-ms:60000}", initialDelayString = "${app.reward.send-interval-ms:60000}")
    void everyMinute() { if (reward.enabled && provider() != null) { int n = sendApproved(); if (n > 0) log.info("reward payouts sent: {}", n); } }

    Map<String, Object> releaseDue() {
        return db.queryForMap("SELECT released, revoked FROM reward.release_due()");
    }

    /** a payout that has been "sending" this long without an answer is asked again, with the same payout id */
    static final String ASK_AGAIN_AFTER = "10 minutes";

    /** how many payouts ended paid or failed in this run (a payout still "sending" is not counted) */
    int sendApproved() {
        PayoutProvider p = provider();
        if (p == null) return 0;
        int done = 0;
        List<UUID> ids = db.queryForList("SELECT id FROM reward.payout WHERE state = 'approved' ORDER BY requested_at LIMIT 20", UUID.class);
        for (UUID id : ids) {
            // claim it first: only the caller whose approved → sending really changed the row sends
            if (!Boolean.TRUE.equals(db.queryForObject("SELECT reward.claim_payout(?::uuid, ?)", Boolean.class, id, p.name()))) continue;
            if (ask(p, id, true)) done++;
        }
        // left in "sending" by a crash or a provider error: ask again with the same id (the provider's idempotency key), one caller at a time
        List<UUID> stuck = db.queryForList("""
            SELECT id FROM reward.payout WHERE state = 'sending' AND provider = ?
               AND coalesce(last_try_at, sending_at, requested_at) <= clock_timestamp() - ?::interval
             ORDER BY requested_at LIMIT 20""", UUID.class, p.name(), ASK_AGAIN_AFTER);
        for (UUID id : stuck) {
            if (!Boolean.TRUE.equals(db.queryForObject("SELECT reward.reclaim_payout(?::uuid, ?, ?::interval)", Boolean.class, id, p.name(), ASK_AGAIN_AFTER))) continue;
            if (ask(p, id, false)) done++;
        }
        return done;
    }

    /**
     * Asks the provider about one payout this caller holds (it just claimed it, or just won the right to ask again) and writes the
     * answer. true when the payout ended paid or failed; false when it stays "sending" (provider error, or an account that changed).
     */
    private boolean ask(PayoutProvider p, UUID id, boolean firstTry) {
        var row = db.queryForMap("""
            SELECT p.net_paid, m.bank_code, m.account_enc, m.holder_enc, m.verified_at IS NOT NULL AND m.adult_verified_at IS NOT NULL AS ok
              FROM reward.payout p LEFT JOIN reward.payout_method m ON m.user_id = p.user_id WHERE p.id = ?""", id);
        Result r;
        if (!Boolean.TRUE.equals(row.get("ok"))) {
            // the account changed after the request. Before the first try nothing has left yet, so the payout fails and the points return.
            // After an earlier try the provider may already have paid the old account, so only an operator can settle it.
            if (!firstTry) { log.warn("payout {} stays sending: the account changed after an earlier try, an operator must settle it", id); return false; }
            r = new Result(false, null, "payout_method_unverified");
        } else {
            try {
                r = p.send(new Transfer(id, ((Number) row.get("net_paid")).longValue(), (String) row.get("bank_code"),
                    reward.open((String) row.get("account_enc")), reward.open((String) row.get("holder_enc"))));
            } catch (RuntimeException e) {
                log.warn("payout {} provider error: {}", id, e.getClass().getSimpleName());   // stays "sending": asked again after ASK_AGAIN_AFTER
                return false;
            }
        }
        db.queryForObject("SELECT reward.set_payout_state(?::uuid, ?, ?, ?, ?)", String.class, id, r.paid() ? "paid" : "failed", p.name(), r.ref(), r.failure());
        return true;
    }
}
