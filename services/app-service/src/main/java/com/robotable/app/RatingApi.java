package com.robotable.app;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/**
 * 앱 평가 모달 결과 (S15P31E109-516). A person looks at how a video was split and labelled and says whether they like it.
 * The rating is kept as given (V12 app_service.result_rating, never updated) so a later model-improvement pipeline can use it.
 * <ul>
 *   <li>What was rated: the draft shown first (kept here, it is stored nowhere else) and the step revision confirmed at that time.</li>
 *   <li>What made it: analyzer, the model that actually answered, prompt and pipeline versions (unknown stays null).</li>
 *   <li>Source: always 'app_user_rating', never a human-reviewed label. The training consent at rating time is kept, and
 *       the export (view rating_export) checks the latest consent again.</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/app/v1")
class RatingApi {
    static final Set<String> EDIT_OPS = Set.of("rename", "move", "split", "merge", "delete", "add");
    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();

    RatingApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    record RatingIn(@NotNull @Pattern(regexp = "[A-Za-z0-9_.:-]{8,64}") String client_rating_id,
                    @Min(1) @Max(5) Integer score, @NotNull Integer scale,
                    @Size(max = 10) List<@Pattern(regexp = "[a-z0-9_]{1,40}") String> reasons,
                    @Size(max = 1000) String comment, @NotNull OffsetDateTime rated_at,
                    @Min(1) Integer rated_revision,
                    @Size(max = 100) List<Map<String, Object>> draft_steps,
                    @Size(max = 200) List<Map<String, Object>> edits, @Size(max = 20) String edits_version,
                    @Size(max = 80) String analyzer, @Size(max = 120) String model,
                    @Size(max = 80) String prompt_version, @Size(max = 80) String pipeline_version,
                    UUID request_id, @Size(max = 80) String artifact_id, @Size(max = 20) String app_version, UUID read_id,
                    @Size(max = 100) List<Map<String, Object>> problem_steps,
                    @Min(1) @Max(5) Integer segment_score, @Min(1) @Max(5) Integer label_score,
                    @Pattern(regexp = "legacy_single_v1|segment_label_v1") String rating_schema) {}

    @PostMapping("/records/{clientId}/ratings")
    @Transactional
    ResponseEntity<Map<String, Object>> rate(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody RatingIn in) throws Exception {
        UUID user = app.userId(owner), record = app.recordId(user, clientId);
        boolean dual = "segment_label_v1".equals(in.rating_schema());
        if (dual ? (in.score()!=null || in.scale()!=5 || in.segment_score()==null || in.label_score()==null || in.read_id()==null)
                : (in.segment_score()!=null || in.label_score()!=null || in.score()==null || !List.of(2, 3, 5).contains(in.scale()) || in.score()>in.scale()))
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "dual ratings require both 1..5 scores, scale 5 and read_id without legacy score; legacy ratings require score 1..scale");
        BigDecimal duration = db.queryForObject("SELECT duration_s FROM app_service.record WHERE id = ?", BigDecimal.class, record);
        // S15P31E109-526: with a read_id the server takes the draft and the conditions from the reading, not from the app
        List<Map<String, Object>> draft = in.draft_steps();
        String analyzer = in.analyzer(), model = in.model(), promptVersion = in.prompt_version(), pipelineVersion = in.pipeline_version();
        if (in.read_id() != null) {
            Map<String, Object> rd = app.readDraft(user, in.read_id(), clientId);
            if (draft != null && !ReadTrailApi.stepsSha(draft).equals(rd.get("steps_sha256")))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "draft_steps differ from the draft registered for this reading");
            draft = json.readValue((String) rd.get("steps"), new tools.jackson.core.type.TypeReference<List<Map<String, Object>>>() {});
            analyzer = (String) rd.get("analyzer"); model = (String) rd.get("model");
            promptVersion = (String) rd.get("prompt_version"); pipelineVersion = (String) rd.get("postprocess_version");
        } else if (draft == null) {
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "send read_id or draft_steps");
        }
        checkDraft(draft, duration.doubleValue());
        checkProblemSteps(in.problem_steps(), duration.doubleValue());
        String problemSteps = in.problem_steps() == null || in.problem_steps().isEmpty() ? null : json.writeValueAsString(in.problem_steps());
        List<Map<String, Object>> edits = in.edits() == null ? List.of() : in.edits();
        for (Map<String, Object> e : edits)
            if (!(e.get("op") instanceof String op) || !EDIT_OPS.contains(op))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "each edit needs op: " + EDIT_OPS);
        if (in.rated_revision() != null && db.queryForList("SELECT 1 FROM app_service.step_revision WHERE record_id = ? AND revision = ?",
                Integer.class, record, in.rated_revision()).isEmpty())
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "no such step revision");
        if (dual && in.rated_revision()!=null && db.queryForList("SELECT 1 FROM app_service.step_revision WHERE record_id=? AND revision=? AND read_id=?",
                Integer.class, record, in.rated_revision(), in.read_id()).isEmpty())
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT,"revision belongs to another reading");
        String schema=dual ? "segment_label_v1" : "legacy_single_v1";
        String payload=json.writeValueAsString(in);
        String reasons = "{" + String.join(",", in.reasons() == null ? List.of() : in.reasons()) + "}";   // codes are [a-z0-9_] only
        int n = db.update("""
            INSERT INTO app_service.result_rating(id, user_id, record_id, client_rating_id, score, scale, reasons, comment, rated_at,
              rated_revision, draft_steps, edits, edits_version, analyzer, model, prompt_version, pipeline_version, request_id,
              artifact_id, app_version, train_consent_at_rating, read_id, problem_steps, segment_score, label_score, rating_schema, request_payload)
            VALUES (?,?,?,?,?,?,?::text[],?,?,?,?::jsonb,?::jsonb,coalesce(?,'v1'),?,?,?,?,?,?,?,
              coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = ? ORDER BY c.seq DESC LIMIT 1), false), ?, ?::jsonb, ?, ?, ?, ?::jsonb)
            ON CONFLICT (user_id, client_rating_id) DO NOTHING""",
            UUID.randomUUID(), user, record, in.client_rating_id(), in.score(), in.scale(), reasons, in.comment(), in.rated_at(),
            in.rated_revision(), json.writeValueAsString(draft), json.writeValueAsString(edits), in.edits_version(),
            analyzer, model, promptVersion, pipelineVersion, in.request_id(), in.artifact_id(), in.app_version(), record, in.read_id(), problemSteps, in.segment_score(), in.label_score(), schema, payload);
        if(n==0 && !Boolean.TRUE.equals(db.queryForObject("SELECT record_id=? AND request_payload=?::jsonb FROM app_service.result_rating WHERE user_id=? AND client_rating_id=?",
                Boolean.class,record,payload,user,in.client_rating_id())))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"rating id already used for different input or unverifiable legacy request");
        var row = new LinkedHashMap<String, Object>(db.queryForMap(
            "SELECT id AS rating_id, received_at, train_consent_at_rating, score, scale, segment_score, label_score, rating_schema, read_id, rated_revision FROM app_service.result_rating WHERE user_id = ? AND client_rating_id = ? AND record_id = ?",
            user, in.client_rating_id(), record));
        row.put("duplicate", n == 0);   // the same rating sent again: the first one is kept as it was
        return ResponseEntity.status(n == 1 ? HttpStatus.CREATED : HttpStatus.OK).body(row);
    }

    // the draft shown before any edit: [{label, start_s, end_s}] in time order, ending at most StepBounds.END_TOLERANCE_S past the video, labels 1..60 characters
    static void checkDraft(List<Map<String, Object>> steps, double duration) {
        double last = 0;
        for (Map<String, Object> s : steps) {
            Object label = s.get("label"), a = s.get("start_s"), b = s.get("end_s");
            if (!(label instanceof String l) || l.isBlank() || l.length() > 60 || !(a instanceof Number na) || !(b instanceof Number nb))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "draft step needs label, start_s, end_s");
            double x = na.doubleValue(), y = nb.doubleValue();
            if (x < last - 1e-6 || y <= x || y > StepBounds.endLimit(duration))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "draft steps must be in order, inside the video");
            last = y;
        }
    }

    // V25: which steps the person said were wrong: [{index, start_s, end_s}], index from 0, each span inside the video
    static void checkProblemSteps(List<Map<String, Object>> steps, double duration) {
        if (steps == null) return;
        for (Map<String, Object> s : steps) {
            if (!(s.get("index") instanceof Integer i) || i < 0 || i >= 100 || !(s.get("start_s") instanceof Number a) || !(s.get("end_s") instanceof Number b)
                    || a.doubleValue() < 0 || b.doubleValue() <= a.doubleValue() || b.doubleValue() > StepBounds.endLimit(duration))
                throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "problem step needs index, start_s, end_s inside the video");
        }
    }

    @GetMapping("/records/{clientId}/ratings")
    List<Map<String, Object>> mine(@Caller.Owner String owner, @PathVariable String clientId) {
        UUID user = app.userId(owner), record = app.recordId(user, clientId);
        var rows = db.queryForList("""
            SELECT id AS rating_id, client_rating_id, score, scale, segment_score, label_score, rating_schema, read_id, reasons, comment, rated_at, rated_revision, received_at
              FROM app_service.result_rating WHERE record_id = ? ORDER BY received_at""", record);
        for (var r : rows) r.put("reasons", list(r.get("reasons")));
        return rows;
    }

    // a PostgreSQL text[] as a plain list for JSON
    static List<Object> list(Object v) {
        try { return v instanceof java.sql.Array a ? java.util.Arrays.asList((Object[]) a.getArray()) : List.of(); }
        catch (java.sql.SQLException e) { throw new IllegalStateException(e); }
    }

    record ExportIn(@NotNull @Size(min = 1, max = 300) String destination, @Size(min = 1, max = 80) String purpose,
                    OffsetDateTime since, @Min(1) @Max(2000) Integer limit) {}

    /**
     * For the model-improvement pipeline (operators only): ratings whose record still has training consent now, without
     * nickname or owner id, oldest first from `since`. Every row says label_trust = user_rating_not_reviewed_gt.
     * S15P31E109-530: a POST, because every export is recorded (export_batch / export_item: which rating, under which
     * consent, to which destination). A later withdrawal then shows up in /admin/exports/action-needed and the
     * pre-training check. There is no unrecorded way to take ratings out.
     * S15P31E109-565: each row also carries the conditions of its reading (read_requested_model … read_state) and
     * latest_revision. edits_source says where the edits come from: "app" (the app sent them), "derived" (worked out by
     * StepDiff from draft_steps and final_steps, in derived_edits) or "unknown" (no steps were saved at rating time).
     */
    @PostMapping("/admin/ratings/export")
    @Transactional
    Map<String, Object> export(@Caller.Admin String admin, @Valid @RequestBody ExportIn in) throws Exception {
        int n = in.limit() == null ? 500 : in.limit();
        UUID batch = UUID.randomUUID();
        db.queryForList("SELECT rating_id FROM app_service.begin_rating_export(?,?,?,?,?::timestamptz,?)",
            batch, in.purpose() == null ? "model_improvement" : in.purpose(), in.destination(), admin, in.since(), n);
        var rows = db.queryForList("""
            SELECT v.* FROM app_service.rating_export v JOIN app_service.export_item i ON i.item_ref = v.rating_id::text AND i.batch_id = ?
             ORDER BY v.rated_at, v.rating_id""", batch);
        for (var r : rows) r.put("reasons", list(r.get("reasons")));
        for (var r : rows) {
            r.putAll(editsOf(r.get("draft_steps"), r.get("final_steps"), r.get("edits")));
            for (String k : List.of("draft_steps", "final_steps", "edits", "problem_steps", "read_log_seconds", "read_log_recipe", "read_ingredients")) {
                Object v = r.get(k);
                if (v != null) r.put(k, json.readTree(v.toString()));   // jsonb comes back as text: hand it on as JSON
            }
        }
        db.queryForObject("SELECT app_service.finish_export(?, true, NULL)", String.class, batch);   // handed over in this answer
        return Map.of("source", "app_user_rating", "label_trust", "user_rating_not_reviewed_gt", "batch_id", batch, "count", rows.size(), "rows", rows);
    }

    // S15P31E109-565: the app sends no edits (always []), which would read as "nothing changed"; say where the edits come from
    Map<String, Object> editsOf(Object draftText, Object finalText, Object editsText) throws Exception {
        var t = new tools.jackson.core.type.TypeReference<List<Map<String, Object>>>() {};
        List<Map<String, Object>> appEdits = editsText == null ? List.of() : json.readValue(editsText.toString(), t);
        Map<String, Object> out = new LinkedHashMap<>();
        if (!appEdits.isEmpty()) { out.put("edits_source", "app"); out.put("derived_edits", null); out.put("derived_edits_version", null); }
        else if (finalText == null || draftText == null) { out.put("edits_source", "unknown"); out.put("derived_edits", null); out.put("derived_edits_version", null); }
        else {
            out.put("edits_source", "derived");
            out.put("derived_edits", StepDiff.edits(json.readValue(draftText.toString(), t), json.readValue(finalText.toString(), t)));
            out.put("derived_edits_version", StepDiff.VERSION);
        }
        return out;
    }
}
