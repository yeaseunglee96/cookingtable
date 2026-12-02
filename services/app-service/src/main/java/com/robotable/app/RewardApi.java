package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import tools.jackson.databind.JsonNode;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

/**
 * Rewards for cooking videos, the app side (S15P31E109-484). Cash-equivalent points, 1P = 1 KRW, for a won_per_video campaign.
 * A points_per_hour campaign (S15P31E109-839) instead counts the approved video's length into a separate point balance
 * (GET /me "time_points"); those points have no exchange rate yet and cannot be withdrawn.
 * <ol>
 *   <li>POST /rewards/submissions: offer an uploaded, analysed record. The server reads the video's hash and length from
 *       request-service and the database runs the automatic gates G0~G5 (reward.submit). Passing means "in review".</li>
 *   <li>An operator approves (RewardAdmin): points go to pending, then to available after the campaign's hold days.</li>
 *   <li>PUT /rewards/payout-method, POST /rewards/payouts: an own, verified bank account and an adult check are needed.</li>
 * </ol>
 * Points cannot be given to others or spent anywhere: withdrawal only (db/prototypes/reward_payout_v1/LEGAL_TAX.md).
 */
@RestController
@RequestMapping("/api/app/v1/rewards")
class RewardApi {
    @org.springframework.beans.factory.annotation.Value("${app.paper-test.enabled:false}") boolean paperTestEnabled;
    private final JdbcTemplate db;
    private final AppApi app;
    private final Reward reward;
    private final VideoFacts videos;

    RewardApi(JdbcTemplate db, AppApi app, Reward reward, VideoFacts videos) { this.db = db; this.app = app; this.reward = reward; this.videos = videos; }

    /** 가입 전에는 모집 정책만 공개하며 개인의 종이 제출 여부를 판정하지 않는다. */
    @GetMapping("/paper-test-policy")
    ResponseEntity<Map<String,Object>> paperTestPolicy(@RequestParam String campaign_id) {
        if (!campaign_id.matches("[A-Za-z0-9_.-]{1,40}")) throw new Reward.Refusal(HttpStatus.BAD_REQUEST,"bad_campaign_id");
        var rows=paperTestEnabled && reward.enabled ? db.queryForList("""
            SELECT ends_at FROM reward.campaign WHERE id=? AND paper_test AND consent_basis='recruitment_only'
              AND id=(SELECT id FROM reward.campaign WHERE starts_at<=clock_timestamp() AND ends_at>clock_timestamp()
                AND spent<budget AND (NOT paper_test OR ?) ORDER BY starts_at DESC LIMIT 1)
            """,campaign_id,paperTestEnabled) : java.util.List.<Map<String,Object>>of();
        boolean active=!rows.isEmpty();
        var out=new LinkedHashMap<String,Object>();out.put("active",active);out.put("campaign_id",campaign_id);
        if(active){out.put("ends_at",rows.get(0).get("ends_at"));out.put("effective_consents",true);out.put("consent_evidence_basis","paper_recruitment");out.put("consent_evidence_text","모집 때 종이로 받음");out.put("individual_confirmation","unknown");out.put("retention","indefinite");out.put("training_export",false);}
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(out);
    }

    // ---------- my points ----------
    @GetMapping("/me")
    Map<String, Object> me(@Caller.Owner String owner) {
        reward.requireOn();
        UUID user = app.userId(owner);
        var bal = db.queryForList("SELECT pending, available FROM reward.account WHERE user_id = ?", user);
        var out = new LinkedHashMap<String, Object>();
        out.put("pending", bal.isEmpty() ? 0 : bal.get(0).get("pending"));
        out.put("available", bal.isEmpty() ? 0 : bal.get(0).get("available"));
        out.put("min_payout", reward.minPayout);
        // 구버전이 알 수 없는 필드를 무시하는 상황과 명시 지원을 구분한다.
        out.put("submission_idempotency", "v2");
        out.put("campaign", openCampaign());
        // S15P31E109-839: each row also says its campaign's unit, the video's length and, for a points-per-hour campaign, its points
        out.put("submissions", db.queryForList("""
            SELECT s.id AS submission_id, r.client_id, s.state, s.points, s.reason, s.submitted_at, s.release_after, s.released_at,
                   s.duration_s, s.time_points, c.reward_unit
              FROM reward.submission s JOIN app_service.record r ON r.id = s.record_id JOIN reward.campaign c ON c.id = s.campaign_id
             WHERE s.user_id = ? ORDER BY s.submitted_at DESC LIMIT 50""", user));
        out.put("time_points", timePoints(user));
        // extra rewards an operator gave after checking (7-day streak, community, external views); the operator's notes stay internal
        out.put("bonuses", db.queryForList("""
            SELECT id AS bonus_id, kind, points, state, decided_at, release_after, released_at
              FROM reward.bonus WHERE user_id = ? ORDER BY decided_at DESC LIMIT 50""", user));
        out.put("payouts", db.queryForList("""
            SELECT id AS payout_id, amount, tax_withheld, net_paid, state, failure_code, requested_at, settled_at
              FROM reward.payout WHERE user_id = ? ORDER BY requested_at DESC LIMIT 20""", user));
        var m = db.queryForList("SELECT bank_code, verified_at IS NOT NULL AS account_verified, adult_verified_at IS NOT NULL AS adult_verified FROM reward.payout_method WHERE user_id = ?", user);
        out.put("payout_method", m.isEmpty() ? null : m.get(0));
        return out;
    }

    /**
     * S15P31E109-839: points that grow with the video's length (1 hour = 1,000p by default), kept in reward.point_account,
     * apart from the won balance above. No exchange rate is set, so nothing here can be withdrawn or given away.
     * pending: approved, still within the hold days; confirmed: after them. video_seconds: approved or confirmed video time.
     */
    Map<String, Object> timePoints(UUID user) {
        var out = new LinkedHashMap<String, Object>();
        var bal = db.queryForList("SELECT pending, confirmed FROM reward.point_account WHERE user_id = ?", user);
        out.put("pending", bal.isEmpty() ? java.math.BigDecimal.ZERO : bal.get(0).get("pending"));
        out.put("confirmed", bal.isEmpty() ? java.math.BigDecimal.ZERO : bal.get(0).get("confirmed"));
        out.put("video_seconds", db.queryForObject("""
            SELECT coalesce(sum(duration_s), 0) FROM reward.submission
             WHERE user_id = ? AND time_points IS NOT NULL AND state IN ('approved','released')""", java.math.BigDecimal.class, user));
        out.put("exchange_rate", null);   // decided when the data is sold; not set now
        return out;
    }

    Map<String, Object> openCampaign() {
        var c = db.queryForList("""
            SELECT id, rules_version, reward_unit, points_per_hour, base_points, step_bonus, min_duration_s, min_steps, daily_cap, monthly_cap, hold_days, ends_at, consent_basis, evaluation_expires_at, paper_test
              FROM reward.campaign WHERE starts_at <= clock_timestamp() AND ends_at > clock_timestamp() AND spent < budget AND (NOT paper_test OR ?)
             ORDER BY starts_at DESC LIMIT 1""", paperTestEnabled);
        return c.isEmpty() ? null : c.get(0);
    }

    // ---------- offer a video ----------
    record SubmitIn(@NotNull @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String client_id, @Pattern(regexp = "[A-Za-z0-9_.-]{1,40}") String campaign_id, UUID submission_id,
                    String submission_contract, UUID expected_request_id, JsonNode expected_step_revision) {
        SubmitIn(String client_id, String campaign_id, UUID submission_id) { this(client_id,campaign_id,submission_id,null,null,null); }
    }

    @PostMapping("/submissions")
    @Transactional
    Map<String, Object> submit(@Caller.Owner String owner, @Valid @RequestBody SubmitIn in, HttpServletRequest req) {
        reward.requireOn();
        boolean bound = "v2".equals(in.submission_contract());
        if (in.submission_contract() != null && !bound)
            throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "submission_contract_unsupported");
        if (!bound && (in.expected_request_id() != null || in.expected_step_revision() != null))
            throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "submission_contract_unsupported");
        if (bound && (in.submission_id() == null || in.campaign_id() == null || in.expected_request_id() == null || in.expected_step_revision() == null || !in.expected_step_revision().isIntegralNumber() || !in.expected_step_revision().canConvertToInt() || in.expected_step_revision().intValue() < 1))
            throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "submission_binding_required");
        if (in.submission_id() != null && in.campaign_id() == null)
            throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "campaign_required");
        UUID user = app.userId(owner);
        var rec = db.queryForList("SELECT id, request_id FROM app_service.record WHERE user_id = ? AND client_id = ?", user, in.client_id());
        if (rec.isEmpty()) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "record_not_found");
        UUID record = (UUID) rec.get(0).get("id"), request = (UUID) rec.get(0).get("request_id");
        if (!db.queryForList("SELECT 1 FROM app_service.record_tombstone WHERE user_id=? AND client_id=?",Integer.class,user,in.client_id()).isEmpty())
            throw new Reward.Refusal(HttpStatus.GONE,"record_deleted");
        // UUID 잠금은 같은 키를 서로 다른 기록에서 동시에 사용해도 한 요청씩 검증한다.
        if (in.submission_id() != null) {
            db.queryForObject("SELECT pg_advisory_xact_lock(591, hashtext(?)) IS NULL", Boolean.class, in.submission_id().toString());
            if (matchingSubmission(in.submission_id(), user, record, in.campaign_id())) {
                db.queryForObject("SELECT id FROM app_service.record WHERE id=? FOR UPDATE", UUID.class, record);
                requireNotDeleted(user, in.client_id());
                if (bound) requireStoredBinding(in);
                return submission(in.submission_id());
            }
        }
        // 기존 무키 요청의 재조회 동작은 유지한다.
        var earlier = db.queryForList("SELECT id FROM reward.submission WHERE record_id = ? AND state <> 'screened_out'", UUID.class, record);
        if (!earlier.isEmpty()) {
            if (in.submission_id() != null) throw new Reward.Refusal(HttpStatus.CONFLICT, "submission_conflict");
            return submission(earlier.get(0));
        }
        if (bound && !in.expected_request_id().equals(request)) throw new Reward.Refusal(HttpStatus.CONFLICT, "input_changed");
        if (request == null) throw new Reward.Refusal(HttpStatus.UNPROCESSABLE_CONTENT, "upload_required");
        Map<String, Object> campaign = openCampaign();
        if (campaign == null) throw new Reward.Refusal(HttpStatus.CONFLICT, "no_open_campaign");
        if (in.campaign_id() != null && !in.campaign_id().equals(campaign.get("id")))
            throw new Reward.Refusal(HttpStatus.CONFLICT, "campaign_changed");
        VideoFacts.Facts v = videos.of(request, req.getHeader("Authorization"), req.getHeader(Caller.DEV_HEADER));
        if ("recruitment_only".equals(campaign.get("consent_basis"))) {
            if (db.queryForList("SELECT id FROM app_service.record WHERE id=? AND request_id=? FOR UPDATE", UUID.class, record, request).isEmpty())
                throw new Reward.Refusal(HttpStatus.CONFLICT, bound ? "input_changed" : "evaluation_video_unmatched");
            if (!db.queryForList("SELECT 1 FROM app_service.record_tombstone WHERE user_id=? AND client_id=?",Integer.class,user,in.client_id()).isEmpty())
                throw new Reward.Refusal(HttpStatus.GONE,"record_deleted");
            boolean matched = Boolean.TRUE.equals(db.queryForObject("""
                SELECT EXISTS (SELECT 1 FROM app_service.evaluation_record e
                  JOIN app_service.record_video v ON v.record_id=e.record_id AND v.purpose='evaluation' AND v.campaign_id=e.campaign_id
                 WHERE e.record_id=? AND e.campaign_id=? AND v.superseded_at IS NULL AND v.purged_at IS NULL AND v.sha256=?)
                """, Boolean.class, record, campaign.get("id"), v.sha256()));
            if (!matched) throw new Reward.Refusal(HttpStatus.CONFLICT, "evaluation_video_unmatched");
        }
        UUID id = in.submission_id() != null ? in.submission_id() : UUID.randomUUID();
        if (in.submission_id() != null) {
            // 순서: 요청 UUID → 기록 → 사용자. 외부 영상 조회 중에는 기록 잠금을 잡지 않는다.
            if (db.queryForList("SELECT id FROM app_service.record WHERE id=? AND request_id=? FOR UPDATE", UUID.class, record, request).isEmpty())
                throw new Reward.Refusal(HttpStatus.CONFLICT, bound ? "input_changed" : "submission_conflict");
            requireNotDeleted(user, in.client_id());
            if (matchingSubmission(id, user, record, in.campaign_id())) { if (bound) requireStoredBinding(in); return submission(id); }
            if (!db.queryForList("SELECT id FROM reward.submission WHERE record_id=? AND state <> 'screened_out'", UUID.class, record).isEmpty())
                throw new Reward.Refusal(HttpStatus.CONFLICT, "submission_conflict");
            if (bound) {
                Integer revision = db.queryForObject("SELECT coalesce(max(revision),0) FROM app_service.step_revision WHERE record_id=?", Integer.class, record);
                if (in.expected_step_revision().intValue() != revision) throw new Reward.Refusal(HttpStatus.CONFLICT, "input_changed");
            }
        }
        if ("recruitment_only".equals(campaign.get("consent_basis"))) requireQuality(user, record);
        try {
            db.queryForObject("SELECT reward.submit(?::uuid, ?, ?::uuid, ?::uuid, ?::char(64), ?::numeric)", String.class,
                id, campaign.get("id"), record, request, v.sha256(), v.durationS());
        } catch (DataAccessException e) {
            // 고유 제약 위반 뒤 현재 트랜잭션은 실패 상태이므로 재조회하지 않는다.
            if (in.submission_id() != null && "23505".equals(Reward.sqlState(e)))
                throw new Reward.Refusal(HttpStatus.CONFLICT, "submission_conflict");
            throw Reward.refusal(e);
        }
        if (in.submission_id() != null && !matchingSubmission(id, user, record, in.campaign_id()))
            throw new Reward.Refusal(HttpStatus.CONFLICT, "submission_conflict");
        if (bound) requireStoredBinding(in);
        return submission(id);
    }

    // A dismissed sheet, an old single score, or another reading's rating is not an answer.
    // The score's value never affects eligibility: 1/1 and 5/5 satisfy the same gate.
    private void requireQuality(UUID user, UUID record) {
        boolean rated = Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.result_rating q
              WHERE q.user_id=? AND q.record_id=? AND q.rating_schema='segment_label_v1'
                AND q.scale=5 AND q.segment_score BETWEEN 1 AND 5 AND q.label_score BETWEEN 1 AND 5
                AND q.read_id=(SELECT read_id FROM app_service.step_revision
                               WHERE record_id=? ORDER BY revision DESC LIMIT 1))
            """, Boolean.class, user, record, record));
        if (!rated) throw new Reward.Refusal(HttpStatus.CONFLICT, "quality_rating_required");
    }

    private void requireStoredBinding(SubmitIn in) {
        var row = db.queryForMap("SELECT request_id,step_revision FROM reward.submission WHERE id=?", in.submission_id());
        if (!in.expected_request_id().equals(row.get("request_id")) || !(row.get("step_revision") instanceof Number revision) || in.expected_step_revision().intValue() != revision.intValue())
            throw new Reward.Refusal(HttpStatus.CONFLICT, "input_changed");
    }

    // 다른 소유자·기록·모집의 키는 내용을 공개하지 않고 동일한 충돌로 거절한다.
    private boolean matchingSubmission(UUID id, UUID user, UUID record, String campaign) {
        var rows = db.queryForList("SELECT user_id,record_id,campaign_id FROM reward.submission WHERE id=?", id);
        if (rows.isEmpty()) return false;
        var row = rows.get(0);
        if (!user.equals(row.get("user_id")) || !record.equals(row.get("record_id")) || !campaign.equals(row.get("campaign_id")))
            throw new Reward.Refusal(HttpStatus.CONFLICT, "submission_conflict");
        return true;
    }

    private void requireNotDeleted(UUID user, String clientId) {
        if (!db.queryForList("SELECT 1 FROM app_service.record_tombstone WHERE user_id=? AND client_id=?", Integer.class, user, clientId).isEmpty())
            throw new Reward.Refusal(HttpStatus.GONE, "record_deleted");
    }

    Map<String, Object> submission(UUID id) {
        var out = new LinkedHashMap<String, Object>(db.queryForMap(
            "SELECT id AS submission_id, campaign_id, state, points, reason, submitted_at, release_after FROM reward.submission WHERE id = ?", id));
        out.put("checks", db.queryForList("SELECT name, passed, value FROM reward.check_result WHERE submission_id = ? ORDER BY name", id));
        return out;
    }

    // ---------- where the money goes ----------
    // a new or changed account must be checked again (own name) before any payout; the number itself is stored sealed only
    record MethodIn(@NotNull @Pattern(regexp = "[0-9]{3}") String bank_code,
                    @NotNull @Pattern(regexp = "[0-9]{6,20}") String account_number,
                    @NotNull @Size(min = 1, max = 40) String holder_name) {}

    @PutMapping("/payout-method")
    Map<String, Object> method(@Caller.Owner String owner, @Valid @RequestBody MethodIn in) {
        reward.requireOn();
        UUID user = app.userId(owner);
        String account = reward.seal(in.account_number()), holder = reward.seal(in.holder_name().strip());
        db.update("""
            INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc) VALUES (?,?,?,?)
            ON CONFLICT (user_id) DO UPDATE SET bank_code = EXCLUDED.bank_code, account_enc = EXCLUDED.account_enc,
              holder_enc = EXCLUDED.holder_enc, verified_at = NULL, updated_at = clock_timestamp()""", user, in.bank_code(), account, holder);
        return Map.of("bank_code", in.bank_code(), "account_verified", false,
            "adult_verified", Boolean.TRUE.equals(db.queryForObject("SELECT adult_verified_at IS NOT NULL FROM reward.payout_method WHERE user_id = ?", Boolean.class, user)));
    }

    // ---------- withdraw ----------
    record PayoutIn(@NotNull @Min(1) @Max(10_000_000) Long amount) {}

    @PostMapping("/payouts")
    @Transactional
    Map<String, Object> payout(@Caller.Owner String owner, @RequestHeader("Idempotency-Key") String key, @Valid @RequestBody PayoutIn in) {
        reward.requireOn();
        if (!key.matches("[A-Za-z0-9_.:-]{8,128}")) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_idempotency_key");
        UUID user = app.userId(owner);
        UUID id;
        try {
            id = db.queryForObject("SELECT reward.request_payout(?::uuid, ?::uuid, ?, ?::bigint, ?::bigint)", UUID.class,
                UUID.randomUUID(), user, key, in.amount(), reward.minPayout);
        } catch (DataAccessException e) { throw Reward.refusal(e); }
        var p = db.queryForMap("SELECT id AS payout_id, amount, net_paid, state, requested_at FROM reward.payout WHERE id = ?", id);
        if (((Number) p.get("amount")).longValue() != in.amount()) throw new Reward.Refusal(HttpStatus.CONFLICT, "idempotency_key_reused");
        return p;
    }
}
