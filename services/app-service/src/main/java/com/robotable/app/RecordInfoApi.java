package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/**
 * 기록의 레시피 정보 (S15P31E109-972). 카드의 재료·인분·난이도·한 줄 소개·팁은 휴대폰에만 있어서, 로그아웃(휴대폰을 비움)하고 같은 계정으로 다시 로그인하면
 * 되살린 기록의 카드가 비어 있었다(갤럭시 S22, 2026-11-20). 앱이 기록을 서버에 보낸 뒤 이 정보를 따로 올리고, 기록을 되살리는 휴대폰이 받는다.
 * <ul>
 *   <li>{@code PUT /records/{clientId}/info}: 앱이 보낸 일곱 칸을 그대로 적는다(아래 {@link InfoIn}). 이 사람의 기록이어야 하고 지운 기록이 아니어야 한다
 *       (404 {@code record_not_found}, 410 {@code record_deleted}). 같은 기록에 다시 보내면 바꾼다. 모두 빈 칸인 정보도 그대로 적는다(사람이 지운 글이 되살아나면 안 된다). 204.</li>
 *   <li>{@code GET /records}: 각 기록의 {@code info}에 적어 둔 일곱 칸이 그대로 있다. 한 번도 받지 못한 기록은 {@code null}이다.
 *       다른 사람의 정보는 목록에 나오지 않는다(목록이 자기 기록만 답한다).</li>
 *   <li>기록을 지울 때({@code DELETE /records/{clientId}})와 계정을 지울 때({@code AppApi.purgeUserRows}) 함께 지운다.</li>
 * </ul>
 * 기록 행의 PUT 본문에는 이 칸들을 넣지 않는다: 그 본문은 칸마다 검사해서 모르는 칸을 400으로 거절하므로, 새 칸을 보내는 새 앱이 아직 고쳐지지 않은 서버를 만나면 모든 기록 보내기가 깨진다.
 * 이 호출은 따로이므로 옛 서버는 404로만 답하고, 앱은 그 실행 동안 더 묻지 않는다. 정보는 V57 app_service.record_info에 (사용자, 앱의 기록 id)당 한 줄 들어간다.
 */
@RestController
@RequestMapping("/api/app/v1")
class RecordInfoApi {
    private static final String ID = "[A-Za-z0-9_-]{1,64}";

    /**
     * 앱이 보내는 일곱 칸(apps/cooking_app/src/lib/infosync.ts InfoWire). 글자 수 한도는 카드의 입력 칸과 같다(재료 300 · 한 줄 소개 60 · 팁 120, 인분·난이도는 고르는 칩 20).
     * 모든 칸이 있어야 한다: 비운 칸은 빈 글자("")이고, 빠진 칸이나 null은 400이다. serv_confirmed·level_confirmed는 사람이 인분·난이도를 직접 골랐는지(기본 칩이 아닌지)이다.
     */
    record InfoIn(@NotNull @Size(max = 300) String ingr, @NotNull @Size(max = 20) String serv, @NotNull @Size(max = 20) String level,
                  @NotNull @Size(max = 60) String note, @NotNull @Size(max = 120) String tip,
                  @NotNull Boolean serv_confirmed, @NotNull Boolean level_confirmed) {}

    /** GET /records가 기록마다 함께 읽는 열(record_info를 i로 이은 LEFT JOIN). 정보가 없으면 모두 null이다 */
    static final String LIST_COLUMNS = "i.ingr AS info_ingr, i.serv AS info_serv, i.level AS info_level, i.note AS info_note, i.tip AS info_tip, "
        + "i.serv_confirmed AS info_serv_confirmed, i.level_confirmed AS info_level_confirmed";

    /** 목록의 한 줄(LIST_COLUMNS)을 앱이 보낸 모양 그대로의 {@code info}로 돌린다. 정보가 없으면 null */
    static Map<String, Object> wire(Map<String, Object> row) {
        if (row.get("info_ingr") == null) return null;   // 열이 모두 NOT NULL이라 이 하나로 "줄이 있다"를 알 수 있다
        Map<String, Object> info = new LinkedHashMap<>();
        info.put("ingr", row.get("info_ingr")); info.put("serv", row.get("info_serv")); info.put("level", row.get("info_level"));
        info.put("note", row.get("info_note")); info.put("tip", row.get("info_tip"));
        info.put("serv_confirmed", row.get("info_serv_confirmed")); info.put("level_confirmed", row.get("info_level_confirmed"));
        return info;
    }

    private final JdbcTemplate db;
    private final AppApi app;
    private final TransactionTemplate tx;

    RecordInfoApi(JdbcTemplate db, AppApi app, PlatformTransactionManager txm) {
        this.db = db; this.app = app; this.tx = new TransactionTemplate(txm);
    }

    @PutMapping("/records/{clientId}/info")
    ResponseEntity<Void> put(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody InfoIn in) {
        if (!clientId.matches(ID)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        // PostgreSQL text cannot hold a NUL character: it would be a 500 at the insert, so it is refused here like any other text the table cannot keep
        if (hasNul(in.ingr()) || hasNul(in.serv()) || hasNul(in.level()) || hasNul(in.note()) || hasNul(in.tip()))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "a NUL character cannot be stored");
        UUID user = app.userId(owner);
        tx.executeWithoutResult(s -> store(user, clientId, in));
        return ResponseEntity.noContent().build();
    }

    private static boolean hasNul(String text) { return text.indexOf('\u0000') >= 0; }

    private void store(UUID user, String clientId, InfoIn in) {
        // The record row is locked first. DELETE /records/{clientId} locks the same row before it removes the info, so an info can never be added to a
        // record that is being deleted: either this runs first (and the delete removes what it added) or the delete has committed (and the deletion mark is seen here: 410).
        List<UUID> found = db.queryForList("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ? FOR UPDATE", UUID.class, user, clientId);
        if (app.deleted(user, clientId)) throw new Reward.Refusal(HttpStatus.GONE, "record_deleted");
        // a code of its own: a plain 404 is what a server without this call answers too, and the app stops asking for the rest of the run on that
        if (found.isEmpty()) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "record_not_found");
        db.update("""
            INSERT INTO app_service.record_info(user_id, client_id, ingr, serv, level, note, tip, serv_confirmed, level_confirmed) VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT (user_id, client_id) DO UPDATE SET ingr = EXCLUDED.ingr, serv = EXCLUDED.serv, level = EXCLUDED.level, note = EXCLUDED.note, tip = EXCLUDED.tip,
              serv_confirmed = EXCLUDED.serv_confirmed, level_confirmed = EXCLUDED.level_confirmed, updated_at = clock_timestamp()""",
            user, clientId, in.ingr(), in.serv(), in.level(), in.note(), in.tip(), in.serv_confirmed(), in.level_confirmed());
    }

    // the same {"error": code} answer PUT /records gives for a deleted record (Reward.Answers does it for the controllers it lists)
    @ExceptionHandler(Reward.Refusal.class)
    ResponseEntity<Map<String, Object>> refused(Reward.Refusal r) { return ResponseEntity.status(r.status).body(Map.of("error", r.code)); }
}
