package com.robotable.app;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/**
 * 판독 1회 ID (S15P31E109-526). One AI reading (StepReader, POST /read/steps) gets a read_id; the app turns the answer into
 * steps (lib/readsteps.ts) and registers the draft it showed first, once. Step revisions and ratings then point at the
 * read_id, so a later model-improvement pipeline can follow one reading to its edits, ratings and consent.
 * <ul>
 *   <li>The draft is kept as given (V13 step_read_draft, never updated). The same draft sent again is a duplicate (200);
 *       a different one is refused (409).</li>
 *   <li>Someone else's reading, or one that does not exist, is 404 here and 422 where a read_id is attached to steps or a
 *       rating (AppApi.readDraft), so a read_id cannot be borrowed.</li>
 *   <li>The operator trail carries no nickname or owner id; label_trust says these are user edits, not reviewed labels.</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/app/v1")
class ReadTrailApi {
    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();

    ReadTrailApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    record DraftIn(@NotNull @Size(min = 1, max = 100) List<Map<String, Object>> steps,
                   @NotBlank @Size(max = 40) String postprocess_version,
                   @Size(max = 80) String record_id, OffsetDateTime shown_at) {}

    /** one fixed text form of {label, start_s, end_s} steps, so 50 and 50.0 count as the same draft */
    static String stepsSha(List<Map<String, Object>> steps) {
        StringBuilder b = new StringBuilder();
        for (Map<String, Object> s : steps)
            b.append(s.get("label")).append('\t').append(num(s.get("start_s"))).append('\t').append(num(s.get("end_s"))).append('\n');
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b.toString().getBytes(StandardCharsets.UTF_8))); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
    static String num(Object v) { return new BigDecimal(String.valueOf(v)).stripTrailingZeros().toPlainString(); }

    @PostMapping("/reads/{readId}/draft")
    @Transactional
    ResponseEntity<Map<String, Object>> draft(@Caller.Owner String owner, @PathVariable UUID readId, @Valid @RequestBody DraftIn in) throws Exception {
        UUID user = app.userId(owner);
        List<Map<String, Object>> reads = db.queryForList(
            "SELECT state, seconds, record_client_id FROM app_service.step_read WHERE id = ? AND user_id = ? FOR UPDATE", readId, user);
        if (reads.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);   // not saying whether it is someone else's
        Map<String, Object> r = reads.get(0);
        if (!"ok".equals(r.get("state"))) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the reading did not give steps");
        RatingApi.checkDraft(in.steps(), ((Number) r.get("seconds")).doubleValue());
        String sha = stepsSha(in.steps());
        String client = in.record_id() != null ? in.record_id() : (String) r.get("record_client_id");
        if (in.record_id() != null && r.get("record_client_id") != null && !in.record_id().equals(r.get("record_client_id")))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the reading was made for another record");
        var prior=db.queryForList("SELECT steps::text AS steps,postprocess_version,record_client_id FROM app_service.step_read_draft WHERE read_id=?",readId);
        if (!prior.isEmpty()) {
            var existing=prior.get(0);
            List<Map<String,Object>> oldSteps=json.readValue((String)existing.get("steps"),new tools.jackson.core.type.TypeReference<List<Map<String,Object>>>(){});
            if (!ReviewApi.sameSteps(oldSteps,in.steps()) || !java.util.Objects.equals(existing.get("postprocess_version"),in.postprocess_version()) ||
                !java.util.Objects.equals(existing.get("record_client_id"),client))
                throw new ResponseStatusException(HttpStatus.CONFLICT, "another draft is already registered for this reading");
            return ResponseEntity.ok(answer(readId, true));
        }
        List<Map<String, Object>> keep = new ArrayList<>();
        for (Map<String, Object> s : in.steps()) {
            var m = new LinkedHashMap<String, Object>();
            m.put("label", s.get("label")); m.put("start_s", s.get("start_s")); m.put("end_s", s.get("end_s"));
            keep.add(m);
        }
        db.update("""
            INSERT INTO app_service.step_read_draft(read_id, steps, steps_sha256, postprocess_version, record_client_id, shown_at)
            VALUES (?,?::jsonb,?,?,?,?)""", readId, json.writeValueAsString(keep), sha, in.postprocess_version(), client, in.shown_at());
        return ResponseEntity.status(HttpStatus.CREATED).body(answer(readId, false));
    }

    Map<String, Object> answer(UUID readId, boolean duplicate) {
        var m = new LinkedHashMap<String, Object>(db.queryForMap(
            "SELECT read_id, steps_sha256, registered_at FROM app_service.step_read_draft WHERE read_id = ?", readId));
        m.put("duplicate", duplicate);
        return m;
    }

    /** operators only: one reading followed to its draft, step revisions, ratings, consent. No nickname or owner id. */
    @GetMapping("/admin/reads/{readId}")
    Map<String, Object> trail(@Caller.Admin String admin, @PathVariable UUID readId) throws Exception {
        List<Map<String, Object>> reads = db.queryForList("""
            SELECT id AS read_id, state, model, requested_model, effort, prompt_version, prompt_sha256, seconds, frames, every_s,
                   read_at, finished_at
              FROM app_service.step_read WHERE id = ?""", readId);
        if (reads.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        Map<String, Object> read = new LinkedHashMap<>(reads.get(0));
        read.put("usage", db.queryForMap("""
            SELECT count(*)::int AS calls, coalesce(sum(input_tokens), 0)::bigint AS input_tokens, coalesce(sum(output_tokens), 0)::bigint AS output_tokens,
                   count(*) FILTER (WHERE NOT ok)::int AS failed_calls
              FROM app_service.read_usage WHERE read_id = ?""", readId));
        var out = new LinkedHashMap<String, Object>();
        out.put("read", read);
        List<Map<String, Object>> drafts = db.queryForList(
            "SELECT steps::text AS steps, steps_sha256, postprocess_version, shown_at, registered_at FROM app_service.step_read_draft WHERE read_id = ?", readId);
        Map<String, Object> draft = drafts.isEmpty() ? null : new LinkedHashMap<>(drafts.get(0));
        if (draft != null) draft.put("steps", json.readTree((String) draft.get("steps")));
        out.put("draft", draft);
        List<Map<String, Object>> revs = db.queryForList("""
            SELECT record_id, revision, submitted_at, fixed_count, confirm_mode, steps::text AS steps
              FROM app_service.step_revision WHERE read_id = ? ORDER BY record_id, revision""", readId);
        for (var r : revs) r.put("steps", json.readTree((String) r.get("steps")));
        out.put("revisions", revs);
        List<Map<String, Object>> ratings = db.queryForList("""
            SELECT id AS rating_id, record_id, score, scale, segment_score, label_score, rating_schema, reasons, rated_revision, rated_at
              FROM app_service.result_rating WHERE read_id = ? ORDER BY rated_at, id""", readId);
        for (var r : ratings) r.put("reasons", RatingApi.list(r.get("reasons")));
        out.put("ratings", ratings);
        Object record = !revs.isEmpty() ? revs.get(0).get("record_id") : !ratings.isEmpty() ? ratings.get(0).get("record_id") : null;
        out.put("record_id", record);
        List<Map<String, Object>> consent = record == null ? List.of() : db.queryForList(
            "SELECT train, seq, changed_at FROM app_service.consent_event WHERE record_id = ? ORDER BY seq DESC LIMIT 1", record);
        out.put("consent", consent.isEmpty() ? null : consent.get(0));
        // S15P31E109-530: where this record went for training, under which consent, and whether it may still be used
        out.put("exports", record == null ? List.of() : db.queryForList("""
            SELECT s.batch_id, b.kind, b.exported_at, s.item_ref, s.consent_seq, s.copy_state, s.now_state
              FROM app_service.export_item_status s JOIN app_service.export_batch b ON b.id = s.batch_id
             WHERE s.record_id = ? ORDER BY b.exported_at""", record));
        out.put("label_trust", "user_edit_not_reviewed_gt");
        return out;
    }
}
