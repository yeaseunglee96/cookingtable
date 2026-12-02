package com.robotable.app;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

/**
 * Operator side of rewards (S15P31E109-484). Only callers with the ADMIN role (Caller.Admin) get in; every decision is
 * kept in reward.admin_action and the ledger as "admin:&lt;owner_id&gt;".
 * Bank-account and adult checks are recorded by hand here until an identity-verification provider is connected.
 */
@RestController
@RequestMapping("/api/app/v1/admin/rewards")
class RewardAdmin {
    @org.springframework.beans.factory.annotation.Value("${app.paper-test.enabled:false}") boolean paperTestEnabled;
    private final JdbcTemplate db;
    private final Reward reward;
    private final RewardJobs jobs;

    RewardAdmin(JdbcTemplate db, Reward reward, RewardJobs jobs) { this.db = db; this.reward = reward; this.jobs = jobs; }

    // ---------- campaigns: one row fixes the rules; changing the rules means a new campaign ----------
    record CampaignIn(@NotNull @Pattern(regexp = "[A-Za-z0-9_.-]{1,40}") String id, @NotBlank @Size(max = 40) String rules_version,
                      @Min(1) Long base_points, @Min(0) Long step_bonus, @NotNull @Min(1) Long budget,
                      @NotNull OffsetDateTime starts_at, @NotNull OffsetDateTime ends_at,
                      @Min(1) @Max(3600) Integer min_duration_s, @Min(1) @Max(50) Integer min_steps,
                      @Min(1) @Max(100) Integer daily_cap, @Min(1) @Max(1000) Integer monthly_cap, @Min(0) @Max(90) Integer hold_days,
                      @Pattern(regexp = "legacy_train|recruitment_only") String consent_basis, OffsetDateTime evaluation_expires_at, Boolean paper_test,
                      // S15P31E109-839: "points_per_hour" counts the approved video's length (default 1,000p per hour, by the second)
                      // into a separate point balance; base_points/step_bonus must then be left out and budget is a cap in points
                      @Pattern(regexp = "won_per_video|points_per_hour") String reward_unit,
                      @DecimalMin(value = "0", inclusive = false) @DecimalMax("100000") BigDecimal points_per_hour) {
        boolean perHour() { return "points_per_hour".equals(reward_unit); }
    }

    @PostMapping("/campaigns")
    @ResponseStatus(HttpStatus.CREATED)
    Map<String, Object> campaign(@Caller.Admin String admin, @Valid @RequestBody CampaignIn in) {
        reward.requireOn();
        if (Boolean.TRUE.equals(in.paper_test()) && !paperTestEnabled) throw new Reward.Refusal(HttpStatus.CONFLICT,"paper_test_disabled");
        // S15P31E109-839: a won campaign needs its per-video amount; a points-per-hour campaign must not carry one (no won moves there)
        if (in.perHour() ? (in.base_points() != null || (in.step_bonus() != null && in.step_bonus() != 0)) : (in.base_points() == null || in.points_per_hour() != null))
            throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_reward_unit");
        try {
            db.update("""
                INSERT INTO reward.campaign(id, rules_version, base_points, step_bonus, budget, starts_at, ends_at,
                  min_duration_s, min_steps, daily_cap, monthly_cap, hold_days, consent_basis, evaluation_expires_at, paper_test, reward_unit, points_per_hour)
                VALUES (?,?,?,?,?,?,?, coalesce(?,60), coalesce(?,3), coalesce(?,2), coalesce(?,20), coalesce(?,7), coalesce(?,'legacy_train'), ?, coalesce(?,false), ?, ?)""",
                in.id(), in.rules_version(), in.perHour() ? 0L : in.base_points(), in.step_bonus() == null ? 0 : in.step_bonus(), in.budget(),
                in.starts_at(), in.ends_at(), in.min_duration_s(), in.min_steps(), in.daily_cap(), in.monthly_cap(), in.hold_days(), in.consent_basis(), in.evaluation_expires_at(), in.paper_test(),
                in.perHour() ? "points_per_hour" : "won_per_video", in.perHour() ? (in.points_per_hour() == null ? new BigDecimal(1000) : in.points_per_hour()) : null);
        } catch (DuplicateKeyException e) {
            throw new Reward.Refusal(HttpStatus.CONFLICT, "campaign_exists");
        } catch (DataAccessException e) { throw Reward.refusal(e); }
        db.update("INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (?, 'campaign', ?, ?)", admin, in.id(), in.rules_version());
        return db.queryForMap("SELECT * FROM reward.campaign WHERE id = ?", in.id());
    }

    /**
     * S15P31E109-550: who is asking, for the app to show the operator pages only to operators. Anyone else gets 403 (from
     * Caller). Answers even while rewards are off, so the app can say "rewards are off" instead of "operators only".
     */
    @GetMapping("/me")
    Map<String, Object> me(@Caller.Admin String admin) { return Map.of("operator", admin, "rewards_enabled", reward.enabled); }

    // ---------- review ----------
    @GetMapping("/review")
    List<Map<String, Object>> review(@Caller.Admin String admin) {
        reward.requireOn();
        var rows = db.queryForList("""
            SELECT s.id AS submission_id, s.campaign_id, u.nickname, r.client_id, r.dish, s.request_id, s.duration_s, s.submitted_at, c.reward_unit,
                   CASE WHEN c.reward_unit = 'points_per_hour' THEN reward.time_points(s.duration_s, c.points_per_hour) END AS time_points_if_approved
              FROM reward.submission s JOIN app_service.record r ON r.id = s.record_id JOIN app_service.app_user u ON u.id = s.user_id
              JOIN reward.campaign c ON c.id = s.campaign_id
             WHERE s.state = 'in_review' ORDER BY s.submitted_at LIMIT 100""");
        for (var row : rows) row.put("checks", db.queryForList("SELECT name, passed, value FROM reward.check_result WHERE submission_id = ? ORDER BY name", row.get("submission_id")));
        return rows;
    }

    record ReasonIn(@NotBlank @Size(max = 200) String reason) {}

    // S15P31E109-550: an id that does not exist is 404 no_submission. The database functions would otherwise fail on a
    // NULL row (500) or call it a wrong state (409), and the operator could not tell a typo from a decided submission.
    void requireSubmission(UUID id) {
        if (db.queryForList("SELECT 1 FROM reward.submission WHERE id = ?", Integer.class, id).isEmpty())
            throw new Reward.Refusal(HttpStatus.NOT_FOUND, "no_submission");
    }

    @PostMapping("/submissions/{id}/approve")
    Map<String, Object> approve(@Caller.Admin String admin, @PathVariable UUID id) {
        reward.requireOn();
        requireSubmission(id);
        // S15P31E109-839: a points-per-hour campaign gives no won ("points" null) and its points come back as "time_points"
        try { db.queryForObject("SELECT reward.approve(?::uuid, ?)", Long.class, id, admin); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        var out = new LinkedHashMap<String, Object>();
        out.put("submission_id", id);
        var row = db.queryForMap("SELECT points, time_points, duration_s FROM reward.submission WHERE id = ?", id);
        out.put("points", row.get("points"));
        out.put("time_points", row.get("time_points"));
        out.put("duration_s", row.get("duration_s"));
        return out;
    }

    @PostMapping("/submissions/{id}/reject")
    Map<String, Object> reject(@Caller.Admin String admin, @PathVariable UUID id, @Valid @RequestBody ReasonIn in) {
        reward.requireOn();
        requireSubmission(id);
        try { db.queryForList("SELECT reward.reject(?::uuid, ?, ?)", id, admin, in.reason()); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        return Map.of("submission_id", id, "state", "rejected");
    }

    @PostMapping("/submissions/{id}/revoke")
    Map<String, Object> revoke(@Caller.Admin String admin, @PathVariable UUID id, @Valid @RequestBody ReasonIn in) {
        reward.requireOn();
        requireSubmission(id);
        try { db.queryForList("SELECT reward.revoke(?::uuid, ?, ?)", id, admin, in.reason()); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        return Map.of("submission_id", id, "state", "revoked");
    }

    // ---------- manual checks until an identity provider is connected ----------
    record VerifyIn(Boolean account, Boolean adult, @NotBlank @Size(max = 200) String reason) {}

    @PostMapping("/payout-methods/{userId}/verify")
    @Transactional
    Map<String, Object> verify(@Caller.Admin String admin, @PathVariable UUID userId, @Valid @RequestBody VerifyIn in) {
        reward.requireOn();
        int n = db.update("""
            UPDATE reward.payout_method SET
              verified_at = CASE WHEN ? THEN clock_timestamp() ELSE verified_at END,
              adult_verified_at = CASE WHEN ? THEN clock_timestamp() ELSE adult_verified_at END
             WHERE user_id = ?""", Boolean.TRUE.equals(in.account()), Boolean.TRUE.equals(in.adult()), userId);
        if (n == 0) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "no_payout_method");
        db.update("INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (?, 'verify', ?, ?)", admin, userId.toString(),
            (Boolean.TRUE.equals(in.account()) ? "account " : "") + (Boolean.TRUE.equals(in.adult()) ? "adult " : "") + in.reason());
        return db.queryForMap("SELECT user_id, verified_at IS NOT NULL AS account_verified, adult_verified_at IS NOT NULL AS adult_verified FROM reward.payout_method WHERE user_id = ?", userId);
    }

    // ---------- payouts ----------
    @GetMapping("/payouts")
    List<Map<String, Object>> payouts(@Caller.Admin String admin, @RequestParam(defaultValue = "requested") String state) {
        reward.requireOn();
        return db.queryForList("SELECT id AS payout_id, user_id, amount, tax_withheld, net_paid, state, provider, provider_ref, failure_code, requested_at, settled_at FROM reward.payout WHERE state = ? ORDER BY requested_at LIMIT 200", state);
    }

    @PostMapping("/payouts/{id}/{to:approve|cancel}")
    @Transactional
    Map<String, Object> payoutState(@Caller.Admin String admin, @PathVariable UUID id, @PathVariable String to) {
        reward.requireOn();
        String state = to.equals("approve") ? "approved" : "cancelled";
        try { db.queryForObject("SELECT reward.set_payout_state(?::uuid, ?)", String.class, id, state); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        db.update("INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (?, ?, ?, 'payout')", admin, "payout_" + to, id.toString());
        return Map.of("payout_id", id, "state", state);
    }

    record AdjustIn(@NotNull UUID user_id, @NotNull Long delta, @NotNull @Pattern(regexp = "[A-Za-z0-9_.:-]{1,80}") String key, @NotBlank @Size(max = 200) String reason) {}

    @PostMapping("/adjust")
    Map<String, Object> adjust(@Caller.Admin String admin, @Valid @RequestBody AdjustIn in) {
        reward.requireOn();
        if (in.delta() == 0) throw new Reward.Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "rule_violation");
        try { db.queryForObject("SELECT reward.adjust(?::uuid, ?, ?::bigint, ?, ?)", Boolean.class, in.user_id(), admin, in.delta(), in.key(), in.reason()); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        return db.queryForMap("SELECT user_id, pending, available FROM reward.account WHERE user_id = ?", in.user_id());
    }

    // ---------- extra rewards, given by hand after checking (2026-11-09: 7-day streak, community, external views) ----------
    // The amounts and the exact conditions are not decided yet, so nothing here computes them: the operator enters the
    // points and what they checked. The database keeps one grant per person, kind and achievement key, 1..50,000 points.
    record BonusIn(UUID bonus_id, @Pattern(regexp = "[A-Za-z0-9_.-]{1,40}") String campaign_id, @NotNull UUID user_id,
                   @NotNull @Pattern(regexp = "streak_7d|community_popular|external_views") String kind,
                   @NotBlank @Size(max = 200) String achievement_key, UUID record_id,
                   @Pattern(regexp = "https://\\S{1,500}") String evidence_url, @Min(0) Long evidence_metric,
                   @NotBlank @Size(max = 500) String evidence_note, @NotNull @Min(1) @Max(50_000) Long points) {}

    @PostMapping("/bonuses")
    @Transactional
    Map<String, Object> bonus(@Caller.Admin String admin, @Valid @RequestBody BonusIn in) {
        reward.requireOn();
        String campaign = in.campaign_id();
        if (campaign == null) {
            var open = db.queryForList("SELECT id FROM reward.campaign WHERE starts_at <= clock_timestamp() AND ends_at > clock_timestamp() ORDER BY starts_at DESC LIMIT 1", String.class);
            if (open.isEmpty()) throw new Reward.Refusal(HttpStatus.CONFLICT, "no_open_campaign");
            campaign = open.get(0);
        }
        UUID id = in.bonus_id() == null ? UUID.randomUUID() : in.bonus_id();   // a retry with the same bonus_id answers the first grant
        try {
            db.queryForObject("SELECT reward.grant_bonus(?::uuid, ?, ?::uuid, ?, ?, ?::uuid, ?, ?::bigint, ?, ?::bigint, ?)", Long.class,
                id, campaign, in.user_id(), in.kind(), in.achievement_key(), in.record_id(), in.evidence_url(), in.evidence_metric(),
                in.evidence_note(), in.points(), admin);
        } catch (DuplicateKeyException e) {
            throw new Reward.Refusal(HttpStatus.CONFLICT, "bonus_already_granted");   // two operators at the same moment
        } catch (DataAccessException e) { throw Reward.refusal(e); }
        return db.queryForMap("SELECT id AS bonus_id, campaign_id, user_id, kind, achievement_key, points, state, release_after FROM reward.bonus WHERE id = ?", id);
    }

    @PostMapping("/bonuses/{id}/revoke")
    Map<String, Object> revokeBonus(@Caller.Admin String admin, @PathVariable UUID id, @Valid @RequestBody ReasonIn in) {
        reward.requireOn();
        try { db.queryForList("SELECT reward.revoke_bonus(?::uuid, ?, ?)", id, admin, in.reason()); }
        catch (DataAccessException e) { throw Reward.refusal(e); }
        return Map.of("bonus_id", id, "state", "revoked");
    }

    @GetMapping("/bonuses")
    List<Map<String, Object>> bonuses(@Caller.Admin String admin, @RequestParam(defaultValue = "approved") String state) {
        reward.requireOn();
        return db.queryForList("""
            SELECT b.id AS bonus_id, b.campaign_id, u.nickname, b.user_id, b.kind, b.achievement_key, b.evidence_url, b.evidence_metric,
                   b.evidence_note, b.points, b.state, b.decided_by, b.decided_at, b.release_after
              FROM reward.bonus b JOIN app_service.app_user u ON u.id = b.user_id WHERE b.state = ? ORDER BY b.decided_at DESC LIMIT 200""", state);
    }

    /**
     * What the server already knows that an operator can check a claim against. It decides nothing (the conditions are
     * not set): recording days and the longest run of consecutive days, posts the app published to other platforms,
     * and extra rewards already given. Community popularity has no data source yet.
     */
    @GetMapping("/users/{userId}/evidence")
    Map<String, Object> evidence(@Caller.Admin String admin, @PathVariable UUID userId) {
        reward.requireOn();
        var days = db.queryForList("SELECT DISTINCT recorded_on FROM app_service.record WHERE user_id = ? ORDER BY 1", java.time.LocalDate.class, userId);
        var out = new LinkedHashMap<String, Object>();
        out.put("best_streak_days", Badges.bestStreak(days));
        out.put("recent_record_days", days.size() > 31 ? days.subList(days.size() - 31, days.size()) : days);
        out.put("published_posts", db.queryForList("SELECT provider, target_url, created_at FROM app_service.publish_post WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", userId));
        out.put("bonuses", db.queryForList("SELECT id AS bonus_id, kind, achievement_key, points, state, decided_at FROM reward.bonus WHERE user_id = ? ORDER BY decided_at DESC", userId));
        out.put("community_metric", null);
        return out;
    }

    // ---------- run the daily jobs now, and check the books ----------
    @PostMapping("/release-due")
    Map<String, Object> releaseDue(@Caller.Admin String admin) { reward.requireOn(); return jobs.releaseDue(); }

    @PostMapping("/send-approved")
    Map<String, Object> sendApproved(@Caller.Admin String admin) { reward.requireOn(); return Map.of("sent", jobs.sendApproved()); }

    @GetMapping("/reconcile")
    Map<String, Object> reconcile(@Caller.Admin String admin) {
        reward.requireOn();
        var out = new LinkedHashMap<String, Object>();
        var rows = db.queryForList("SELECT * FROM reward.reconcile");
        out.put("ok", rows.isEmpty());
        out.put("mismatches", rows);
        // S15P31E109-558: counted from when it became "sending" (not from the request, which could be days earlier). The minute job already
        // asks the provider again every 10 minutes, so one still here after an hour needs a person.
        out.put("stuck_sending", db.queryForList("""
            SELECT id AS payout_id, requested_at, sending_at, last_try_at FROM reward.payout
             WHERE state = 'sending' AND coalesce(sending_at, requested_at) < clock_timestamp() - interval '1 hour'"""));
        return out;
    }
}
