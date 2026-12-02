package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/**
 * 학습용 내보내기 기록 운영자 API (S15P31E109-530, 설계 S15P31E109-523). Operators only (Caller.Admin).
 * <ul>
 *   <li>action-needed: copies of records whose consent is now off, whose record is gone, or whose person deleted the
 *       account, that have not yet reached what the policy asks (exclude: taken out of training, decided 2026-11-09).</li>
 *   <li>training-check: right before training starts, use/skip for every item of a batch; the counts are kept.</li>
 *   <li>copies: the pipeline says a copy was taken out of training (excluded) or deleted. Only forward; going back is 409.</li>
 * </ul>
 * No nickname or owner id is returned; record ids are the app's internal UUIDs.
 */
@RestController
@RequestMapping("/api/app/v1/admin/exports")
class ExportAdmin {
    private final JdbcTemplate db;

    ExportAdmin(JdbcTemplate db) { this.db = db; }

    @GetMapping("/action-needed")
    Map<String, Object> actionNeeded(@Caller.Admin String admin) {
        var rows = db.queryForList("""
            SELECT batch_id, kind, destination, item_ref, record_id, now_state, copy_state, required
              FROM app_service.export_action_needed ORDER BY batch_id, item_ref""");
        String policy = db.queryForList("SELECT on_withdrawal FROM app_service.export_policy", String.class).stream().findFirst().orElse("delete");
        return Map.of("policy", policy, "count", rows.size(), "rows", rows);
    }

    @GetMapping("/{batchId}")
    Map<String, Object> batch(@Caller.Admin String admin, @PathVariable UUID batchId) {
        var b = db.queryForList("SELECT id AS batch_id, kind, purpose, destination, exported_by, state, exported_at, item_count, manifest_sha256 FROM app_service.export_batch WHERE id = ?", batchId);
        if (b.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var out = new LinkedHashMap<String, Object>(b.get(0));
        // server_deleted_at (V20): when the copy in this server's export folder was deleted (video exports: 30 days, or consent withdrawn); copy_state is about the delivered copy
        out.put("items", db.queryForList("""
            SELECT s.item_ref, s.record_id, s.consent_seq, s.copy_state, s.now_state, i.server_deleted_at
              FROM app_service.export_item_status s JOIN app_service.export_item i ON i.batch_id = s.batch_id AND i.item_ref = s.item_ref
             WHERE s.batch_id = ? ORDER BY s.item_ref""", batchId));
        out.put("checks", db.queryForList("SELECT purpose, checked_by, checked_at, allowed_count, excluded_count FROM app_service.export_check WHERE batch_id = ? ORDER BY id", batchId));
        return out;
    }

    record CheckIn(@NotBlank @Size(max = 80) String purpose) {}

    @PostMapping("/{batchId}/training-check")
    @Transactional
    Map<String, Object> trainingCheck(@Caller.Admin String admin, @PathVariable UUID batchId, @Valid @RequestBody CheckIn in) {
        if (db.queryForList("SELECT 1 FROM app_service.export_batch WHERE id = ?", Integer.class, batchId).isEmpty())
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        List<Map<String, Object>> rows;
        try {
            rows = db.queryForList("SELECT item_ref, record_id, decision, reason FROM app_service.training_check(?,?,?)", batchId, in.purpose(), admin);
        } catch (DataIntegrityViolationException e) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "the batch is not complete (still writing or failed)");
        }
        long use = rows.stream().filter(r -> "use".equals(r.get("decision"))).count();
        return Map.of("batch_id", batchId, "use", use, "skip", rows.size() - use, "items", rows);
    }

    record CopyIn(@NotBlank @Size(max = 120) String item_ref, @NotBlank @Pattern(regexp = "excluded|deleted") String state) {}

    @PostMapping("/{batchId}/copies")
    @Transactional
    Map<String, Object> copy(@Caller.Admin String admin, @PathVariable UUID batchId, @Valid @RequestBody CopyIn in) {
        List<String> r;
        try {
            r = db.queryForList("SELECT app_service.mark_copy(?,?,?,?)", String.class, batchId, in.item_ref(), in.state(), admin);
        } catch (DataIntegrityViolationException e) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "a copy state only goes forward: present -> excluded -> deleted");
        }
        if (r.isEmpty() || r.get(0) == null) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return Map.of("batch_id", batchId, "item_ref", in.item_ref(), "copy_state", r.get(0));
    }
}
