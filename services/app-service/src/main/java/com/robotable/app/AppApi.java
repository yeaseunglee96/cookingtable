package com.robotable.app;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/**
 * App-service endpoints (design: services/app-service/openapi.yaml, S15P31E109-263).
 * Who is calling comes only from {@link Caller} (@Owner parameter); see there for the local test mode.
 */
@RestController
@RequestMapping("/api/app/v1")
class AppApi {
    static final int RECORD_POINTS = 100, FIX_POINTS = 50, MARK_POINTS = 20;

    private final JdbcTemplate db;
    private final Missions missions;
    private final Badges badges;
    private final JsonMapper json = JsonMapper.builder().build();

    AppApi(JdbcTemplate db, Missions missions, Badges badges) { this.db = db; this.missions = missions; this.badges = badges; }

    // S15P31E109-923: every record counts as consented to training (장효준 결정 2026-11-17); production sets TRAINING_CONSENT_BY_DEFAULT=true
    @org.springframework.beans.factory.annotation.Value("${app.training.consent-by-default:false}")
    boolean consentByDefault;

    // S15P31E109-562: removes the videos kept for delivery when consent is withdrawn or an account is purged. Field injection (not the
    // constructor) because tests build AppApi by hand; absent there, nothing to sweep.
    @org.springframework.beans.factory.annotation.Autowired(required = false)
    VideoRetention retention;

    // badges earned by now that were not given yet (key "badge:<id>" makes each one count once)
    void awardBadges(UUID user, LocalDate on, List<Map<String, Object>> out) {
        for (Badges.Badge b : badges.earned(user)) award(user, "badge", b.points(), null, "badge:" + b.id(), on, b.title(), out);
    }

    record NewUser(@NotBlank @Size(min = 2, max = 20) String nickname) {}
    record RecordIn(@NotBlank @Size(max = 60) String dish, @NotNull LocalDate recorded_on,
                    @NotNull @DecimalMin(value = "0", inclusive = false) BigDecimal duration_s, Boolean share_mark, UUID request_id) {}
    // confirmed = the person pressed "맞아요" on that step (not just "not marked wrong"), S15P31E109-309 v1 5절
    record Step(@NotBlank @Size(max = 60) String label, @NotNull @DecimalMin("0") BigDecimal start_s, @NotNull @DecimalMin("0") BigDecimal end_s, Boolean wrong, Boolean edited, Boolean confirmed) {}
    // which AI result was fixed (both null when the app made the split itself, analyzer "app-placeholder") and on what device / capture;
    // only model, OS and app version of the device: no device id, location or contacts
    record Device(@Size(max = 60) String model, @NotBlank @Size(max = 20) String os, @Size(max = 20) String app_version) {}
    record Capture(@Min(1) @Max(10000) Integer width_px, @Min(1) @Max(10000) Integer height_px, @Pattern(regexp = "portrait|landscape") String orientation,
                   @DecimalMin(value = "0", inclusive = false) @DecimalMax("240") BigDecimal fps) {}
    // S15P31E109-558: at most 100 steps, the same limit as the reading's draft (step_read_draft) and the rating's draft_steps; before, any length was stored
    record StepsIn(@NotNull @Min(0) Integer base_revision, @NotBlank @Size(max = 80) String analyzer, @NotEmpty @Size(max = 100) List<@Valid Step> steps,
                   UUID request_id, @Size(max = 80) String artifact_id, @Valid Device device, @Valid Capture capture,
                   @Pattern(regexp = "all|step") String confirm_mode, UUID read_id) {}

    // ---------- users ----------
    @PostMapping("/users")
    @ResponseStatus(HttpStatus.CREATED)
    Map<String, Object> createUser(@Caller.Owner String owner, @Valid @RequestBody NewUser in) {
        UUID id = UUID.randomUUID();
        try {
            db.update("INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES (?,?,?)", id, owner, in.nickname());
        } catch (DuplicateKeyException e) {
            // S15P31E109-690: tell the two 409s apart. A phone that kept the last login's nickname gets nickname_taken for the new
            // login and must choose another nickname; only already_registered means "this login has an account, go on to /me".
            boolean registered = !db.queryForList("SELECT 1 FROM app_service.app_user WHERE owner_id = ?", Integer.class, owner).isEmpty();
            throw new Reward.Refusal(HttpStatus.CONFLICT, registered ? "already_registered" : "nickname_taken");
        }
        return Map.of("user_id", id, "nickname", in.nickname(), "points", 0);
    }

    UUID userId(String owner) {
        List<UUID> ids = db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        if (ids.isEmpty()) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        return ids.get(0);
    }

    // ---------- records ----------
    // saving the same clientId again updates it; the record's points are given once (dedupe_key)
    @PutMapping("/records/{clientId}")
    @Transactional
    Map<String, Object> putRecord(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody RecordIn in) {
        if (!clientId.matches("[A-Za-z0-9_-]{1,64}")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = userId(owner);
        // S15P31E109-639: a record the person deleted (on any of their phones) is not made again by a phone that still has it
        if (deleted(user, clientId)) throw new Reward.Refusal(HttpStatus.GONE, "record_deleted");
        boolean mark = in.share_mark() == null || in.share_mark();
        UUID id = db.queryForObject("""
            INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s, share_mark, request_id)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT (user_id, client_id) DO UPDATE SET dish = EXCLUDED.dish, recorded_on = EXCLUDED.recorded_on,
              duration_s = EXCLUDED.duration_s, share_mark = EXCLUDED.share_mark, request_id = COALESCE(EXCLUDED.request_id, app_service.record.request_id)
            RETURNING id""", UUID.class, UUID.randomUUID(), user, clientId, in.dish(), in.recorded_on(), in.duration_s(), mark, in.request_id());
        // S15P31E109-923: with app.training.consent-by-default (on in production) every record is used for training; a record seen for the
        // first time gets its train=true event here (the app no longer asks, and an older app that never sends consent is covered too).
        // A record that has events keeps them as they are. Off (the default for tests and local runs), a record starts with no consent.
        if (consentByDefault)
            db.update("INSERT INTO app_service.consent_event(record_id, seq, train) SELECT ?, 1, true WHERE NOT EXISTS (SELECT 1 FROM app_service.consent_event WHERE record_id = ?)", id, id);
        List<Map<String, Object>> awarded = new ArrayList<>();
        // S15P31E109-844: the app registers the record when an analysis starts (sendOriginal), before there are any steps. Its points
        // wait for the steps (postSteps), so an analysis that fails leaves a record that earns nothing. A record that has steps
        // already (saved again from a phone) is given what it has not had yet.
        if (Boolean.TRUE.equals(db.queryForObject("SELECT " + hasSteps("?"), Boolean.class, id)))
            awardRecord(user, id, in.recorded_on(), mark, awarded);
        return Map.of("record_id", id, "awarded", awarded);
    }

    // the record's own points: 요리 기록, 공유물 앱 표시, the missions of its week it finishes, the badges. Each only once (dedupe_key).
    void awardRecord(UUID user, UUID record, LocalDate on, boolean mark, List<Map<String, Object>> awarded) {
        award(user, "record", RECORD_POINTS, record, "record:" + record, on, "요리 기록", awarded);
        if (mark) award(user, "share_mark", MARK_POINTS, record, "mark:" + record, on, "공유물 앱 표시", awarded);
        for (Missions.Def d : missions.week(on))
            if (missions.progress(user, d, on) >= d.goal())
                award(user, "mission", d.points(), record, "mission:" + Missions.monday(on) + ":" + d.id(), on, "미션 · " + d.title(), awarded);
        awardBadges(user, on, awarded);
    }

    /**
     * S15P31E109-844: SQL for "this record has steps" (rec: the record id column, or ? for a parameter). Points, the ranking, missions,
     * badges and /me count only such records; a record whose analysis failed has none (QA, eval1 2026-11-16: 100 points with no record).
     */
    static String hasSteps(String rec) {
        return "EXISTS (SELECT 1 FROM app_service.step_revision hs WHERE hs.record_id = " + rec + ")";
    }

    /** SQL for "the person has not deleted this record" (alias: the app_service.record alias in the query). */
    static String notDeleted(String alias) {
        return "NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = " + alias + ".user_id AND t.client_id = " + alias + ".client_id)";
    }

    // a point event is added only the first time its dedupe key is seen
    void award(UUID user, String kind, int points, UUID record, String key, LocalDate on, String title, List<Map<String, Object>> out) {
        int n = db.update("""
            INSERT INTO app_service.score_event(user_id, kind, points, record_id, dedupe_key, occurred_on)
            VALUES (?,?,?,?,?,?) ON CONFLICT (user_id, dedupe_key) DO NOTHING""", user, kind, points, record, key, on);
        if (n == 1) out.add(Map.of("kind", kind, "title", title, "points", points));
    }

    // S15P31E109-639: a deleted record is not found any more (steps, consent, ratings, feedback): nothing new is added to it
    UUID recordId(UUID user, String clientId) {
        List<UUID> ids = db.queryForList("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ?", UUID.class, user, clientId);
        if (ids.isEmpty() || deleted(user, clientId)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return ids.get(0);
    }

    // S15P31E109-639: did this person delete the record (DELETE /records/{clientId})? True also for one the server never received
    boolean deleted(UUID user, String clientId) {
        return Boolean.TRUE.equals(db.queryForObject(
            "SELECT EXISTS (SELECT 1 FROM app_service.record_tombstone WHERE user_id = ? AND client_id = ?)", Boolean.class, user, clientId));
    }

    // ---------- user step edits: a new revision every time, never overwritten ----------
    @PostMapping("/records/{clientId}/steps")
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    Map<String, Object> postSteps(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody StepsIn in) throws Exception {
        UUID user = userId(owner), record = recordId(user, clientId);
        BigDecimal duration = db.queryForObject("SELECT duration_s FROM app_service.record WHERE id = ? FOR UPDATE", BigDecimal.class, record);
        checkSteps(in.steps(), duration);
        Integer latest = db.queryForObject("SELECT coalesce(max(revision), 0) FROM app_service.step_revision WHERE record_id = ?", Integer.class, record);
        if (!latest.equals(in.base_revision())) throw new ResponseStatusException(HttpStatus.CONFLICT, "steps changed on another device");
        int fixed = (int) in.steps().stream().filter(s -> Boolean.TRUE.equals(s.wrong()) || Boolean.TRUE.equals(s.edited())).count();
        int revision = latest + 1;
        if ((in.request_id() == null) != (in.artifact_id() == null))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "request_id and artifact_id go together");
        // S15P31E109-526: steps first made by an AI reading carry its read_id; the analyzer then comes from the reading, not the app
        String analyzer = in.analyzer();
        if (in.read_id() != null) analyzer = (String) readDraft(user, in.read_id(), clientId).get("analyzer");
        db.update("INSERT INTO app_service.step_revision(record_id, revision, analyzer, steps, fixed_count, request_id, artifact_id, device, capture, confirm_mode, read_id) VALUES (?,?,?,?::jsonb,?,?,?,?::jsonb,?::jsonb,?,?)",
            record, revision, analyzer, json.writeValueAsString(in.steps()), fixed, in.request_id(), in.artifact_id(),
            in.device() == null ? null : json.writeValueAsString(in.device()), in.capture() == null ? null : json.writeValueAsString(in.capture()), in.confirm_mode(), in.read_id());
        List<Map<String, Object>> awarded = new ArrayList<>();
        LocalDate on = db.queryForObject("SELECT recorded_on FROM app_service.record WHERE id = ?", LocalDate.class, record);
        // S15P31E109-844: the record has steps now, so its own points come here (once; a later revision adds nothing)
        awardRecord(user, record, on, Boolean.TRUE.equals(db.queryForObject("SELECT share_mark FROM app_service.record WHERE id = ?", Boolean.class, record)), awarded);
        if (fixed > 0) award(user, "fix", FIX_POINTS, record, "fix:" + record, on, "단계 고침", awarded);
        awardBadges(user, on, awarded);
        return Map.of("revision", revision, "fixed_count", fixed, "awarded", awarded);
    }

    // 모집 평가로 등록된 기록에만 사람의 단계 이력을 저장하며 기존 revision 충돌 규칙을 유지한다.
    @PostMapping("/records/{clientId}/evaluation-steps")
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    Map<String, Object> postEvaluationSteps(@Caller.Owner String owner, @PathVariable String clientId,
                                             @RequestParam("campaign_id") String campaignId,
                                             @Valid @RequestBody StepsIn in) throws Exception {
        UUID user = userId(owner), record = recordId(user, clientId);
        db.queryForObject("SELECT id FROM app_service.record WHERE id = ? FOR UPDATE", UUID.class, record);
        Boolean linked = db.queryForObject("SELECT EXISTS (SELECT 1 FROM app_service.evaluation_record WHERE record_id = ? AND campaign_id = ?)", Boolean.class, record, campaignId);
        if (!Boolean.TRUE.equals(linked)) throw new ResponseStatusException(HttpStatus.CONFLICT, "evaluation_record_required");
        return postSteps(owner, clientId, in);
    }

    /**
     * S15P31E109-526: a reading this person made, with the draft the app registered for it. 422 when the reading is not
     * theirs (or does not exist), has no draft yet, or was made for another record. analyzer = "read:" + the model that answered.
     */
    Map<String, Object> readDraft(UUID user, UUID readId, String clientId) {
        List<Map<String, Object>> rows = db.queryForList("""
            SELECT r.requested_model, r.model, r.prompt_version, coalesce(d.record_client_id, r.record_client_id) AS client_id,
                   d.steps::text AS steps, d.steps_sha256, d.postprocess_version
              FROM app_service.step_read r LEFT JOIN app_service.step_read_draft d ON d.read_id = r.id
             WHERE r.id = ? AND r.user_id = ?""", readId, user);
        if (rows.isEmpty()) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "no such reading");
        Map<String, Object> r = new java.util.LinkedHashMap<>(rows.get(0));
        if (r.get("steps") == null) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the reading has no draft yet");
        if (r.get("client_id") != null && !r.get("client_id").equals(clientId))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the reading belongs to another record");
        r.put("analyzer", "read:" + (r.get("model") != null ? r.get("model") : r.get("requested_model")));
        return r;
    }

    // steps must be in time order, not overlap, have positive length and stay inside the video
    static void checkSteps(List<Step> steps, BigDecimal duration) {
        BigDecimal prevEnd = BigDecimal.ZERO;
        for (Step s : steps) {
            if (s.end_s().compareTo(s.start_s()) <= 0 || s.start_s().compareTo(prevEnd) < 0 || s.end_s().compareTo(StepBounds.endLimit(duration)) > 0)
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "steps out of order, overlapping or past the end");
            prevEnd = s.end_s();
        }
    }

    // ---------- me ----------
    @GetMapping("/me")
    Map<String, Object> me(@Caller.Owner String owner) {
        UUID user = userId(owner);
        String nickname = db.queryForObject("SELECT nickname FROM app_service.app_user WHERE id = ?", String.class, user);
        // S15P31E109-844: points given to a record that never got steps (before 844, at the start of a failed analysis) are not counted
        Integer points = db.queryForObject("SELECT coalesce(sum(e.points), 0) FROM app_service.score_event e WHERE e.user_id = ? AND (e.record_id IS NULL OR "
            + hasSteps("e.record_id") + ")", Integer.class, user);
        List<String> badges = db.queryForList("SELECT substr(dedupe_key, 7) FROM app_service.score_event WHERE user_id = ? AND kind = 'badge' ORDER BY id", String.class, user);
        // S15P31E109-639: the records the person still has (the connect message "기록 N편"), not the ones deleted on a phone
        // -844: and only records with steps, the ones a new phone restores (state.tsx skips a server record with no steps)
        Integer records = db.queryForObject("SELECT count(*) FROM app_service.record r WHERE r.user_id = ? AND " + notDeleted("r") + " AND " + hasSteps("r.id"),
            Integer.class, user);
        return Map.of("user_id", user, "nickname", nickname, "points", points, "badges", badges, "records", records);
    }

    // ---------- 기록 되살리기 (S15P31E109-351) ----------
    // every record of mine with its latest steps and consent, so a new phone can rebuild 기록장 after logging in.
    // Only the recipe comes back here. An AI split may now upload the original to request-service (AnalysisOriginalProcessor); its 360p feed copy is FeedApi (S15P31E109-912).
    // S15P31E109-639: a record the person deleted is not in the list. "deleted" names them, so a phone that still has one removes it too.
    @GetMapping("/records")
    Map<String, Object> records(@Caller.Owner String owner) throws Exception {
        UUID user = userId(owner);
        List<Map<String, Object>> rows = db.queryForList("""
            SELECT r.id, r.created_at, r.client_id, r.dish, r.recorded_on, r.duration_s, r.share_mark,
                   coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.id ORDER BY c.seq DESC LIMIT 1), false) AS train,
                   s.revision AS step_revision, s.steps::text AS steps, s.confirm_mode, s.read_id,
                   (SELECT e.campaign_id FROM app_service.evaluation_record e WHERE e.record_id = r.id) AS evaluation_campaign_id,
                   EXISTS (SELECT 1 FROM app_service.record_cover c WHERE c.user_id = r.user_id AND c.client_id = r.client_id) AS has_cover,
                   %s
            FROM app_service.record r
            LEFT JOIN LATERAL (SELECT revision, steps, confirm_mode, read_id FROM app_service.step_revision WHERE record_id = r.id ORDER BY revision DESC LIMIT 1) s ON true
            LEFT JOIN app_service.record_info i ON i.user_id = r.user_id AND i.client_id = r.client_id
            WHERE r.user_id = ?
              AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = r.user_id AND t.client_id = r.client_id)
            ORDER BY r.recorded_on, r.created_at""".formatted(RecordInfoApi.LIST_COLUMNS), user);   // S15P31E109-972: i = the recipe info the app sent (RecordInfoApi)
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> r : rows) {
            Map<String, Object> m = new java.util.LinkedHashMap<>();
            m.put("record_id",r.get("id")); m.put("created_at",r.get("created_at"));
            m.put("client_id", r.get("client_id")); m.put("dish", r.get("dish")); m.put("recorded_on", r.get("recorded_on").toString());
            m.put("duration_s", r.get("duration_s")); m.put("share_mark", r.get("share_mark")); m.put("train", r.get("train"));
            m.put("step_revision", r.get("step_revision") == null ? 0 : r.get("step_revision"));
            m.put("steps", r.get("steps") == null ? List.of() : json.readTree((String) r.get("steps")));
            m.put("confirm_mode", r.get("confirm_mode")); m.put("read_id", r.get("read_id")); m.put("evaluation_campaign_id", r.get("evaluation_campaign_id"));
            m.put("has_cover", r.get("has_cover"));   // S15P31E109-692: GET /records/{clientId}/cover has a picture for this record
            m.put("info", RecordInfoApi.wire(r));   // S15P31E109-972: the recipe info the app sent with PUT /records/{clientId}/info, as it sent it; null when none was sent
            out.add(m);
        }
        List<String> deleted = db.queryForList("SELECT client_id FROM app_service.record_tombstone WHERE user_id = ? ORDER BY deleted_at, client_id", String.class, user);
        return Map.of("records", out, "deleted", deleted);
    }

    // ---------- 기록 지우기 (S15P31E109-639) ----------
    // The person deleted this record on a phone. The server keeps the id as deleted (record_tombstone), so the record is left out of
    // GET /records for every phone of the account and a phone that still has it cannot make it again (PUT answers 410). The record's
    // row, its points and its step history stay as they were. It is no longer used for training: the consent is taken back in the
    // history (once), which also sends its delivered video away (VideoRetention). A record the server never received can be deleted too,
    // because a send that was on its way when the person deleted it may still arrive. Asking again is fine (204 every time).
    @DeleteMapping("/records/{clientId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    void deleteRecord(@Caller.Owner String owner, @PathVariable String clientId) {
        if (!clientId.matches("[A-Za-z0-9_-]{1,64}")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = userId(owner);
        db.update("INSERT INTO app_service.record_tombstone(user_id, client_id) VALUES (?,?) ON CONFLICT (user_id, client_id) DO NOTHING", user, clientId);
        // the row lock is the one consent changes and video registration take, so "consent is on" cannot change between this check and the insert
        List<UUID> found = db.queryForList("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ? FOR UPDATE", UUID.class, user, clientId);
        if (!found.isEmpty()) {
            UUID record = found.get(0);
            boolean on = Boolean.TRUE.equals(db.queryForObject(
                "SELECT coalesce((SELECT train FROM app_service.consent_event WHERE record_id = ? ORDER BY seq DESC LIMIT 1), false)", Boolean.class, record));
            if (on) {
                int seq = db.queryForObject("SELECT coalesce(max(seq), 0) + 1 FROM app_service.consent_event WHERE record_id = ?", Integer.class, record);
                db.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?,?,false)", record, seq);
            }
        }
        // S15P31E109-692: the record's cover photo (a still from the person's video) goes with it. It is removed after the row lock above, which
        // PUT /records/{clientId}/cover also takes, so a cover added a moment before is removed too and none can be added after.
        db.update("DELETE FROM app_service.record_cover WHERE user_id = ? AND client_id = ?", user, clientId);
        // S15P31E109-972: so does the recipe info (what the person wrote: ingredients, a line about the dish, a tip). Same lock as PUT /records/{clientId}/info takes.
        db.update("DELETE FROM app_service.record_info WHERE user_id = ? AND client_id = ?", user, clientId);
        if (retention != null) retention.afterCommit();
    }

    // ---------- 닉네임 바꾸기 (S15P31E109-351) ----------
    @PatchMapping("/me")
    Map<String, Object> rename(@Caller.Owner String owner, @Valid @RequestBody NewUser in) {
        UUID user = userId(owner);
        try {
            db.update("UPDATE app_service.app_user SET nickname = ? WHERE id = ?", in.nickname(), user);
        } catch (DuplicateKeyException e) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "nickname already used");
        }
        return Map.of("nickname", in.nickname());
    }

    // ---------- 계정 삭제 (S15P31E109-351) ----------
    // removes everything this service keeps about me: records with their consent history and step revisions, points,
    // follows, friends (both directions), friend code and the user row. Logging in again starts a new, empty account.
    // S15P31E109-484: someone who took part in rewards has payment history that must be kept (who was paid how much for
    // which video, under which consent). Then the user row and the rewarded records stay, without name or owner id: the
    // nickname and owner_id become "deleted-…", rewarded records lose their dish name, the bank account is erased, and
    // everything else is deleted as before. A payout still on its way stops the deletion (409) until it is settled.
    @DeleteMapping("/me")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    void deleteMe(@Caller.Owner String owner) {
        purgeUser(userId(owner));
    }

    // S15P31E109-542: the same removal for the login service's deletion worker (OwnerDeletionApi.purge)
    void purgeUser(UUID user) {
        purgeUserRows(user);
        // S15P31E109-562: records are gone now, so every video registered for them has no owner left; delete them from request-service once this commit is through
        if (retention != null) retention.afterCommit();
    }

    private void purgeUserRows(UUID user) {
        // S15P31E109-938: every reward table that points at the user row keeps it (pseudonymised below). Before, a bonus, an account or a
        // time-point row without a submission, or a recruitment payment (participation_payout, V55), was not counted, so the user row DELETE
        // was refused by the foreign key and the whole deletion failed with 500. AccountDeleteCoverageIntegrationTest checks this list against
        // every foreign key that points at app_user or record.
        boolean rewarded = Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM reward.submission WHERE user_id = ?) OR EXISTS (SELECT 1 FROM reward.ledger WHERE user_id = ?)
                OR EXISTS (SELECT 1 FROM reward.payout WHERE user_id = ?) OR EXISTS (SELECT 1 FROM reward.bonus WHERE user_id = ?)
                OR EXISTS (SELECT 1 FROM reward.account WHERE user_id = ?) OR EXISTS (SELECT 1 FROM reward.point_account WHERE user_id = ?)
                OR EXISTS (SELECT 1 FROM reward.point_ledger WHERE user_id = ?)
                OR EXISTS (SELECT 1 FROM app_service.participation_payout WHERE user_id = ? AND state IN ('paid','sent'))""",
            Boolean.class, user, user, user, user, user, user, user, user));
        if (rewarded && Boolean.TRUE.equals(db.queryForObject(
                "SELECT EXISTS (SELECT 1 FROM reward.payout WHERE user_id = ? AND state IN ('requested','approved','sending'))", Boolean.class, user)))
            throw new ResponseStatusException(HttpStatus.CONFLICT, "payout in progress");
        // records that a reward (a submission or an extra reward) points at stay, with their consent history, as evidence of what was paid for
        // S15P31E109-938: so do recruitment videos the operator paid for or sent money for (participation_payout, V55)
        String kept = "SELECT record_id FROM reward.submission WHERE user_id = ? UNION SELECT record_id FROM reward.bonus WHERE user_id = ? AND record_id IS NOT NULL"
            + " UNION SELECT record_id FROM app_service.participation_payout WHERE user_id = ? AND state IN ('paid','sent')";
        Object[] keptArgs = {user, user, user};
        // S15P31E109-938: the payment decisions that are not evidence of a payment (held, rejected) go with their records, and so does the
        // history of every record that goes; a kept record keeps its history. The rows point at the record (and the user), so they go first.
        db.update("DELETE FROM app_service.participation_payout_event WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = ? AND id NOT IN (" + kept + "))",
            args(user, keptArgs));
        db.update("DELETE FROM app_service.participation_payout WHERE user_id = ? AND state NOT IN ('paid','sent')", user);
        // S15P31E109-774: registering reserved the planned videos in the campaign's counter (ParticipationApi.register). The registration goes
        // here, so its videos go back to the counter with it; before, the remaining count others saw stayed short and the campaign could close
        // early. The UPDATE takes the counter row lock that register takes too. greatest(…, 0): a counter already fixed by hand must not stop
        // the deletion (CHECK reserved_count >= 0).
        // S15P31E109-938: a registration whose campaign paid for one of the kept videos stays, because the dashboard finds the paid videos
        // through it (ParticipationPayouts.CANDIDATES); its name and phone (participation_contact) go, and the dashboard shows "탈퇴한 참여자".
        // S15P31E109-938 (장효준 결정 2026-11-17): while a video of that campaign is paid but the money not yet sent, the name and phone stay
        // so the operator can still send it (Naver Pay needs them); ParticipationPayouts.decide deletes them when the last paid one is sent.
        db.update("""
            DELETE FROM app_service.participation_contact WHERE registration_id IN (
              SELECT g.id FROM app_service.participation_registration g WHERE g.user_id = ?
                 AND NOT EXISTS (SELECT 1 FROM app_service.participation_payout p WHERE p.user_id = g.user_id AND p.campaign_id = g.campaign_id AND p.state = 'paid'))""", user);
        for (var gone : db.queryForList("""
                DELETE FROM app_service.participation_registration g WHERE g.user_id = ?
                   AND NOT EXISTS (SELECT 1 FROM app_service.participation_payout p WHERE p.user_id = g.user_id AND p.campaign_id = g.campaign_id AND p.state IN ('paid','sent'))
                RETURNING campaign_id, planned_video_count""", user))
            if (gone.get("planned_video_count") != null)
                db.update("UPDATE app_service.participation_capacity SET reserved_count = greatest(reserved_count - ?, 0) WHERE campaign_id = ?",
                    gone.get("planned_video_count"), gone.get("campaign_id"));
        db.update("DELETE FROM app_service.usage_consent_event WHERE user_id = ?", user);   // optional public-use choices are personal data
        db.update("DELETE FROM app_service.result_rating WHERE user_id = ?", user);   // S15P31E109-516: ratings point at step revisions
        db.update("DELETE FROM app_service.content_feedback WHERE user_id = ?", user);   // S15P31E109-539: so does feedback on finished content
        db.update("DELETE FROM app_service.publish_link WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.publish_post WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.publish_media WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.read_usage WHERE user_id = ?", user);
        // S15P31E109-558: the voice (TTS) usage rows cascade only when the user row goes; for a kept (pseudonymised) user they would stay
        db.update("DELETE FROM app_service.tts_usage WHERE user_id = ?", user);
        // S15P31E109-549: the recorded voice and its jobs (the user row may stay, pseudonymised, for rewards)
        db.update("DELETE FROM app_service.voice_job WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.my_voice WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.consent_event WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = ?) AND record_id NOT IN (" + kept + ")", args(user, keptArgs));
        db.update("DELETE FROM app_service.step_revision WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = ?)", user);
        // S15P31E109-919: a server-original reading (AnalysisOriginalProcessor, V49) is bound to its read, record, upload and owner id. The
        // binding pointed at the readings deleted below (analysis_result_binding_read_id_fkey), so the whole deletion failed with 500 and
        // nothing was removed (14 accounts in production on 2026-11-17). It names the account's original and record, so it goes with them;
        // the originals themselves are removed from request-service after commit (retention.afterCommit). The table only forbids UPDATE.
        db.update("""
            DELETE FROM app_service.analysis_result_binding
             WHERE read_id IN (SELECT id FROM app_service.step_read WHERE user_id = ?)
                OR record_id IN (SELECT id FROM app_service.record WHERE user_id = ?)""", user, user);
        // S15P31E109-526: readings and their drafts (usage rows pointing at them are already gone above)
        db.update("DELETE FROM app_service.step_read_draft WHERE read_id IN (SELECT id FROM app_service.step_read WHERE user_id = ?)", user);
        db.update("DELETE FROM app_service.step_read_log WHERE read_id IN (SELECT id FROM app_service.step_read WHERE user_id = ?)", user);   // V25
        db.update("DELETE FROM app_service.step_read WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.score_event WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.record WHERE user_id = ? AND id NOT IN (" + kept + ")", args(user, keptArgs));
        db.update("DELETE FROM app_service.record_tombstone WHERE user_id = ?", user);   // S15P31E109-639: the deleted-record marks go with the account
        db.update("DELETE FROM app_service.record_cover WHERE user_id = ?", user);   // S15P31E109-692: so do the cover photos (the user row may stay, pseudonymised, for rewards)
        db.update("DELETE FROM app_service.record_info WHERE user_id = ?", user);   // S15P31E109-972: and the recipe info the person wrote (same reason: the user row may stay)
        // S15P31E109-938: the hide choices for the explore feed cascade only when the user row goes; for a kept (pseudonymised) user they would stay
        db.update("DELETE FROM app_service.feed_visibility_event WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.follow WHERE user_id = ?", user);
        db.update("DELETE FROM app_service.friendship WHERE user_id = ? OR friend_id = ?", user, user);
        db.update("DELETE FROM app_service.friend_code WHERE user_id = ?", user);
        // the bank account goes in both cases: it can be saved before any reward (RewardApi.method), and then it blocked the user row DELETE
        db.update("DELETE FROM reward.payout_method WHERE user_id = ?", user);
        if (!rewarded) {
            db.update("DELETE FROM app_service.app_user WHERE id = ?", user);
            return;
        }
        // an external post address or the operator's note can point back to the person: keep kind, points and dates only
        db.update("UPDATE reward.bonus SET evidence_url = NULL, evidence_note = '탈퇴로 근거 삭제' WHERE user_id = ?", user);
        db.update("UPDATE app_service.record SET dish = '삭제된 기록', client_id = 'deleted-' || id WHERE user_id = ?", user);
        db.update("UPDATE app_service.app_user SET owner_id = 'deleted:' || id, nickname = 'deleted-' || substr(replace(id::text, '-', ''), 1, 8) WHERE id = ?", user);
    }

    private static Object[] args(Object first, Object[] rest) {
        Object[] all = new Object[rest.length + 1];
        all[0] = first;
        System.arraycopy(rest, 0, all, 1, rest.length);
        return all;
    }

    // ---------- training consent: every change is a new row, the latest one counts ----------
    record ConsentIn(@NotNull Boolean train) {}

    @PutMapping("/records/{clientId}/consent")
    @Transactional
    Map<String, Object> consent(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody ConsentIn in) {
        UUID record = recordId(userId(owner), clientId);
        db.queryForObject("SELECT id FROM app_service.record WHERE id = ? FOR UPDATE", UUID.class, record);
        // S15P31E109-923: the recruitment evaluation records are used for training too (the block "evaluation_training_blocked" is lifted)
        int seq = db.queryForObject("SELECT coalesce(max(seq), 0) + 1 FROM app_service.consent_event WHERE record_id = ?", Integer.class, record);
        db.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?,?,?)", record, seq, in.train());
        // S15P31E109-562: withdrawing consent deletes the video kept for delivery as soon as this commit is through (VideoRetention)
        if (!in.train() && retention != null) retention.afterCommit();
        return Map.of("train", in.train(), "seq", seq);
    }

    // ---------- this week's missions ----------
    @GetMapping("/missions/current")
    List<Map<String, Object>> currentMissions(@Caller.Owner String owner, @RequestParam(required = false) LocalDate day) {
        UUID user = userId(owner);
        LocalDate d = day == null ? LocalDate.now() : day;
        return missions.week(d).stream().map(m -> Map.<String, Object>of("id", m.id(), "title", m.title(), "hint", m.hint(), "goal", m.goal(), "points", m.points(),
            "my_progress", missions.progress(user, m, d), "participants", missions.participants(m, d))).toList();
    }

    // ---------- weekly ranking (S15P31E109-328: change vs last week, this week's records, rewards) ----------
    /** 1위 황금 국자 +500P, 2위 +300P, 3위 +200P, 4~10위 +100P. Paid once (dedupe key) for a finished week, not counted in later rankings. */
    static final List<Map<String, Object>> REWARDS = List.of(
        Map.of("from", 1, "to", 1, "points", 500, "title", "황금 국자"), Map.of("from", 2, "to", 2, "points", 300, "title", "은 국자"),
        Map.of("from", 3, "to", 3, "points", 200, "title", "동 국자"), Map.of("from", 4, "to", 10, "points", 100, "title", "10위 안"));

    static int rewardFor(int rank) {
        for (Map<String, Object> r : REWARDS) if (rank >= (int) r.get("from") && rank <= (int) r.get("to")) return (int) r.get("points");
        return 0;
    }

    // S15P31E109-922: the week's score is the number of records the person saved that week and can still see (with steps, not deleted).
    // It was the sum of points (S15P31E109-844); the app no longer has points, missions or badges. "score" keeps its name (and "records"
    // the same number) so an older app still reads the reply. The score events stay in the database; nothing is deleted.
    List<Map<String, Object>> ranks(LocalDate monday) {
        LocalDate next = monday.plusDays(7);
        return db.queryForList("""
            SELECT rank() OVER (ORDER BY w.score DESC) AS rank, u.id AS user_id, u.nickname, w.score, w.score AS records, w.last_on
            FROM (SELECT r.user_id, count(*) AS score, max(r.recorded_on) AS last_on FROM app_service.record r
                   WHERE r.recorded_on >= ? AND r.recorded_on < ? AND %1$s AND %2$s
                   GROUP BY r.user_id) w
            JOIN app_service.app_user u ON u.id = w.user_id
            ORDER BY w.score DESC, u.nickname""".formatted(hasSteps("r.id"), notDeleted("r")), monday, next);
    }

    // a finished week pays its rewards the first time anyone looks at a later week (idempotent through the dedupe key)
    void payRewards(LocalDate finishedMonday) {
        if (finishedMonday.plusDays(7).isAfter(LocalDate.now())) return;   // the week is not over yet
        for (Map<String, Object> r : ranks(finishedMonday)) {
            int rank = ((Number) r.get("rank")).intValue(), pts = rewardFor(rank);
            if (pts > 0) db.update("""
                INSERT INTO app_service.score_event(user_id, kind, points, record_id, dedupe_key, occurred_on)
                VALUES (?, 'weekly', ?, NULL, ?, ?) ON CONFLICT (user_id, dedupe_key) DO NOTHING""",
                r.get("user_id"), pts, "weekly:" + finishedMonday, finishedMonday.plusDays(7));
        }
    }

    @GetMapping("/ranking/weekly")
    Map<String, Object> ranking(@Caller.Owner String owner, @RequestParam(required = false) LocalDate week,
                                @RequestParam(defaultValue = "20") int limit, @RequestParam(defaultValue = "all") String scope) {
        UUID me = userId(owner);
        LocalDate monday = (week == null ? LocalDate.now() : week).with(java.time.DayOfWeek.MONDAY);
        LocalDate before = monday.minusDays(7);
        // S15P31E109-922: no weekly rewards any more (they were 요리 점수); payRewards stays for the weeks already paid
        Map<Object, Object> lastRank = new java.util.HashMap<>();
        // 친구 탭: only me and my friends, ranked among ourselves (rewards stay with the whole ranking)
        boolean friends = "friends".equals(scope);
        java.util.Set<Object> circle = new java.util.HashSet<>(db.queryForList("SELECT friend_id FROM app_service.friendship WHERE user_id = ?", UUID.class, me));
        circle.add(me);
        java.util.function.UnaryOperator<List<Map<String, Object>>> pick = list -> friends ? rerank(list.stream().filter(r -> circle.contains(r.get("user_id"))).toList()) : list;
        for (Map<String, Object> r : pick.apply(ranks(before))) lastRank.put(r.get("user_id"), r.get("rank"));
        List<Map<String, Object>> rows = pick.apply(ranks(monday));
        java.util.function.Function<Map<String, Object>, Map<String, Object>> view = r -> {
            Object was = lastRank.get(r.get("user_id"));
            Map<String, Object> m = new java.util.LinkedHashMap<>();
            m.put("rank", r.get("rank")); m.put("nickname", r.get("nickname")); m.put("score", r.get("score"));
            m.put("records", r.get("records")); m.put("last_on", r.get("last_on") == null ? null : r.get("last_on").toString());
            // change: + moved up, - moved down, null = not ranked last week (NEW)
            m.put("change", was == null ? null : ((Number) was).intValue() - ((Number) r.get("rank")).intValue());
            m.put("reward", 0);
            return m;
        };
        Map<String, Object> mine = rows.stream().filter(r -> me.equals(r.get("user_id"))).findFirst().map(view)
            // nothing earned this week: no place yet (was "last + 1", which told a brand-new user they were 7th; S15P31E109-352)
            .orElseGet(() -> { Map<String, Object> m = new java.util.HashMap<>(); m.put("rank", null); m.put("score", 0); m.put("records", 0); m.put("reward", 0); return m; });
        List<Map<String, Object>> top = rows.stream().limit(Math.max(1, Math.min(limit, 100))).map(view).toList();
        return Map.of("week_start", monday, "top", top, "me", mine, "rewards", List.of(), "scope", friends ? "friends" : "all");
    }

    // ranks again inside a smaller group, ties share a place like SQL rank()
    static List<Map<String, Object>> rerank(List<Map<String, Object>> rows) {
        List<Map<String, Object>> out = new ArrayList<>();
        Object prev = null; int place = 0;
        for (int i = 0; i < rows.size(); i++) {
            Map<String, Object> r = new java.util.HashMap<>(rows.get(i));
            if (!r.get("score").equals(prev)) place = i + 1;
            prev = r.get("score");
            r.put("rank", place);
            out.add(r);
        }
        return out;
    }

    // ---------- 친구 (S15P31E109-329) ----------
    static final String CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";   // no 0/O, 1/I to avoid misreading
    private final java.security.SecureRandom random = new java.security.SecureRandom();

    String codeOf(UUID user) {
        List<String> have = db.queryForList("SELECT code FROM app_service.friend_code WHERE user_id = ?", String.class, user);
        if (!have.isEmpty()) return have.get(0);
        for (int tries = 0; tries < 20; tries++) {
            StringBuilder c = new StringBuilder();
            for (int i = 0; i < 6; i++) c.append(CODE_CHARS.charAt(random.nextInt(CODE_CHARS.length())));
            if (db.update("INSERT INTO app_service.friend_code(user_id, code) VALUES (?, ?) ON CONFLICT DO NOTHING", user, c.toString()) == 1) return c.toString();
            have = db.queryForList("SELECT code FROM app_service.friend_code WHERE user_id = ?", String.class, user);
            if (!have.isEmpty()) return have.get(0);
        }
        throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
    }

    @GetMapping("/friends")
    Map<String, Object> friends(@Caller.Owner String owner) {
        UUID me = userId(owner);
        List<String> names = db.queryForList("""
            SELECT u.nickname FROM app_service.friendship f JOIN app_service.app_user u ON u.id = f.friend_id
            WHERE f.user_id = ? ORDER BY u.nickname""", String.class, me);
        return Map.of("code", codeOf(me), "friends", names);
    }

    // 친구 끊기: removes both directions; unknown names are fine (nothing to remove)
    @DeleteMapping("/friends/{nickname}")
    @Transactional
    Map<String, Object> removeFriend(@Caller.Owner String owner, @PathVariable String nickname) {
        UUID me = userId(owner);
        List<UUID> them = db.queryForList("SELECT id FROM app_service.app_user WHERE nickname = ?", UUID.class, nickname);
        int n = them.isEmpty() ? 0 : db.update("DELETE FROM app_service.friendship WHERE (user_id = ? AND friend_id = ?) OR (user_id = ? AND friend_id = ?)", me, them.get(0), them.get(0), me);
        return Map.of("removed", n > 0);
    }

    record FriendIn(@NotBlank @Size(min = 6, max = 6) String code) {}
    // 친구 코드 시도 제한 (S15P31E109-352): a 6-letter code from 32 letters cannot be guessed quickly if one account may try
    // only a few codes a minute (wrong and right tries both count)
    static final int FRIEND_TRIES_PER_MINUTE = 10;
    private final java.util.concurrent.ConcurrentHashMap<UUID, long[]> friendTries = new java.util.concurrent.ConcurrentHashMap<>();
    void limitFriendTries(UUID me) {
        long now = System.currentTimeMillis() / 60000;
        long[] t = friendTries.compute(me, (k, v) -> v == null || v[0] != now ? new long[] { now, 1 } : new long[] { now, v[1] + 1 });
        if (t[1] > FRIEND_TRIES_PER_MINUTE) throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "too many friend code tries");
    }

    @PostMapping("/friends")
    @Transactional
    Map<String, Object> addFriend(@Caller.Owner String owner, @Valid @RequestBody FriendIn in) {
        UUID me = userId(owner);
        limitFriendTries(me);
        List<UUID> them = db.queryForList("SELECT user_id FROM app_service.friend_code WHERE code = ?", UUID.class, in.code().toUpperCase());
        if (them.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        UUID other = them.get(0);
        if (other.equals(me)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        db.update("INSERT INTO app_service.friendship(user_id, friend_id) VALUES (?, ?), (?, ?) ON CONFLICT DO NOTHING", me, other, other, me);
        return Map.of("nickname", db.queryForObject("SELECT nickname FROM app_service.app_user WHERE id = ?", String.class, other));
    }

    // ---------- "따라 했어요" (S15P31E109-328) ----------
    record FollowIn(@NotBlank @Size(max = 40) String card_key) {}

    @PostMapping("/follows")
    Map<String, Object> follow(@Caller.Owner String owner, @Valid @RequestBody FollowIn in) {
        if (!in.card_key().matches("[A-Za-z0-9_-]{1,40}")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        int n = db.update("INSERT INTO app_service.follow(user_id, card_key) VALUES (?, ?) ON CONFLICT DO NOTHING", userId(owner), in.card_key());
        return Map.of("card_key", in.card_key(), "new", n == 1);
    }

    // how many different people followed each card; public numbers only, no names
    @GetMapping("/follows/counts")
    Map<String, Object> followCounts(@Caller.Owner String owner) {
        userId(owner);
        Map<String, Object> out = new java.util.TreeMap<>();
        for (Map<String, Object> r : db.queryForList("SELECT card_key, count(*) AS n FROM app_service.follow GROUP BY card_key")) out.put((String) r.get("card_key"), r.get("n"));
        return out;
    }
}
