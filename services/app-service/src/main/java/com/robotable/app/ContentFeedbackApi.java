package com.robotable.app;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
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
 * 완성된 결과물 피드백 (S15P31E109-539). A person looks at what the app made from a record — the short video, the SNS
 * cards, the blog post or the cafe post — and says whether it was good; when it was not, which things were wrong (reason
 * codes), at which steps, and an optional line. Kept as given in V24 app_service.content_feedback (never updated).
 * <ul>
 *   <li>It is one user's opinion (source 'app_user_feedback'), not a human-reviewed label.</li>
 *   <li>The same answer sent again (same client_feedback_id) is stored once: 201 the first time, 200 duplicate after.</li>
 *   <li>S15P31E109-886: one answer per piece of content, which is one tab (channel) of one record for one person. A second answer
 *       for the same tab, even with another client_feedback_id or another verdict, is not stored: the first is kept and handed back
 *       as 200 duplicate with answered_before = true. The app hides an answered row and never asks again; this keeps a second phone,
 *       an old app version or a double tap from answering the same content twice. Rows from before the rule stay as they were.</li>
 *   <li>step_indexes point into the steps of a step revision of that record (the given one, else the latest); an index
 *       outside those steps is refused, so the dashboard can always show where the problem was.</li>
 * </ul>
 * The rating of the AI's step split itself is RatingApi (S15P31E109-516); this one is about the finished content.
 */
@RestController
@RequestMapping("/api/app/v1")
class ContentFeedbackApi {
    /** the share screen's tab and the kind of content it makes */
    static final Map<String, String> TARGET_OF = Map.of("video", "shorts", "sns", "cards", "blog", "post", "cafe", "post");
    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();

    ContentFeedbackApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    record MadeWith(@Size(max = 20) String tone, @Size(max = 20) String theme, @Size(max = 40) String voice) {}

    record FeedbackIn(@NotNull @Pattern(regexp = "[A-Za-z0-9_.:-]{8,64}") String client_feedback_id,
                      @NotNull @Pattern(regexp = "video|sns|blog|cafe") String channel,
                      @NotNull @Pattern(regexp = "good|bad") String verdict,
                      @Size(max = 10) List<@Pattern(regexp = "[a-z0-9_]{1,40}") String> reasons,
                      @Size(max = 100) List<@NotNull @Min(0) @Max(999) Integer> step_indexes,
                      @Size(max = 1000) String comment, @NotNull OffsetDateTime rated_at,
                      @Min(1) Integer step_revision, @Valid MadeWith made_with, @Size(max = 20) String app_version) {}

    @PostMapping("/records/{clientId}/content-feedback")
    @Transactional
    ResponseEntity<Map<String, Object>> give(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody FeedbackIn in) throws Exception {
        UUID user = app.userId(owner), record = app.recordId(user, clientId);
        boolean bad = in.verdict().equals("bad");
        List<String> reasons = bad && in.reasons() != null ? in.reasons() : List.of();
        List<Integer> steps = bad && in.step_indexes() != null ? List.copyOf(new TreeSet<>(in.step_indexes())) : List.of();
        // the steps the content was made from: the revision the app names, else the latest one this record has
        Integer revision = in.step_revision();
        if (revision == null) revision = db.queryForObject("SELECT max(revision) FROM app_service.step_revision WHERE record_id = ?", Integer.class, record);
        Integer count = revision == null ? null : db.queryForList(
            "SELECT jsonb_array_length(steps) FROM app_service.step_revision WHERE record_id = ? AND revision = ?", Integer.class, record, revision)
            .stream().findFirst().orElse(null);
        if (in.step_revision() != null && count == null) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "no such step revision");
        for (int i : steps)
            if (count == null || i >= count) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "step_indexes must point at steps of the record");
        String comment = in.comment() == null || in.comment().isBlank() ? null : in.comment().strip();
        var made = new LinkedHashMap<String, Object>();
        if (in.made_with() != null) {
            if (in.made_with().tone() != null) made.put("tone", in.made_with().tone());
            if (in.made_with().theme() != null) made.put("theme", in.made_with().theme());
            if (in.made_with().voice() != null) made.put("voice", in.made_with().voice());
        }
        // S15P31E109-886: the lock makes two answers that arrive together agree on which one came first (released at commit or rollback).
        // No unique index on purpose: answers stored before this rule may already hold two for one tab, and none of them is deleted.
        db.queryForObject("SELECT pg_advisory_xact_lock(886, hashtext(?)) IS NULL", Boolean.class, user + "|" + record + "|" + in.channel());
        var kept = db.queryForList("""
            SELECT id AS feedback_id, target, received_at, client_feedback_id FROM app_service.content_feedback
             WHERE user_id = ? AND record_id = ? AND channel = ? ORDER BY received_at, id LIMIT 1""", user, record, in.channel());
        if (!kept.isEmpty()) {
            var first = new LinkedHashMap<String, Object>(kept.get(0));
            boolean same = in.client_feedback_id().equals(first.remove("client_feedback_id"));
            first.put("duplicate", true);
            first.put("answered_before", !same);   // true: another answer for this tab came first and this one was not stored
            return ResponseEntity.ok(first);
        }
        int n = db.update("""
            INSERT INTO app_service.content_feedback(id, user_id, record_id, client_feedback_id, target, channel, verdict, reasons, step_indexes,
              comment, rated_at, step_revision, made_with, app_version, train_consent_at_feedback)
            VALUES (?,?,?,?,?,?,?,?::text[],?::int[],?,?,?,?::jsonb,?,
              coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = ? ORDER BY c.seq DESC LIMIT 1), false))
            ON CONFLICT (user_id, client_feedback_id) DO NOTHING""",
            UUID.randomUUID(), user, record, in.client_feedback_id(), TARGET_OF.get(in.channel()), in.channel(), in.verdict(),
            "{" + String.join(",", reasons) + "}",                                                            // codes are [a-z0-9_] only
            "{" + String.join(",", steps.stream().map(String::valueOf).toList()) + "}",
            comment, in.rated_at(), revision, json.writeValueAsString(made), in.app_version(), record);
        var row = new LinkedHashMap<String, Object>(db.queryForMap(
            "SELECT id AS feedback_id, target, received_at FROM app_service.content_feedback WHERE user_id = ? AND client_feedback_id = ?",
            user, in.client_feedback_id()));
        row.put("duplicate", n == 0);   // the same answer sent again: the first one is kept as it was
        return ResponseEntity.status(n == 1 ? HttpStatus.CREATED : HttpStatus.OK).body(row);
    }
}
