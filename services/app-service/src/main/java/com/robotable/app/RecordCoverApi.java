package com.robotable.app;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/**
 * 기록의 대표 사진 (S15P31E109-692). A phone that restores its records (GET /records, S15P31E109-351) gets the steps but no pictures,
 * because pictures only lived on the phone that made them. So the app sends one small JPEG per record (about 480 px wide, tens of KB)
 * after the record itself is on the server, and a phone that restores the record downloads it.
 * <ul>
 *   <li>{@code PUT /records/{clientId}/cover} with {@code Content-Type: image/jpeg}: the record must be this person's and not deleted
 *       (404 not found, 410 {@code record_deleted}). The body is at most 300 KB (413) and must start like a JPEG file (422), whatever
 *       the Content-Type says. Sending again replaces it. 204.</li>
 *   <li>{@code GET /records/{clientId}/cover}: the person's own cover, or 404. Never cached by a shared cache.</li>
 *   <li>It is deleted with the record ({@code DELETE /records/{clientId}}) and with the account (AppApi.purgeUserRows).</li>
 *   <li>{@code GET /records} says which records have one ({@code has_cover}), so a phone asks only for covers that exist.</li>
 * </ul>
 * One person keeps at most {@code app.cover.max-per-user} covers (default 1000, 409 {@code cover_limit} for a new one beyond that),
 * so the table cannot grow without limit. The pictures are stored in V34 app_service.record_cover.
 */
@RestController
@RequestMapping("/api/app/v1")
class RecordCoverApi {
    /** the biggest cover: the app's 480 px / quality 0.7 JPEG is about 40 KB, so this leaves room and still bounds what one request can store */
    static final int MAX_BYTES = 300 * 1024;
    private static final String ID = "[A-Za-z0-9_-]{1,64}";

    private final JdbcTemplate db;
    private final AppApi app;
    private final TransactionTemplate tx;
    private final int maxPerUser;

    RecordCoverApi(JdbcTemplate db, AppApi app, PlatformTransactionManager txm, @Value("${app.cover.max-per-user:1000}") int maxPerUser) {
        this.db = db; this.app = app; this.tx = new TransactionTemplate(txm); this.maxPerUser = maxPerUser;
    }

    /** the first bytes of a JPEG file (FF D8 FF), and room for more than that: the Content-Type and a file name are only labels */
    static boolean isJpeg(byte[] b) {
        return b != null && b.length >= 4 && (b[0] & 0xFF) == 0xFF && (b[1] & 0xFF) == 0xD8 && (b[2] & 0xFF) == 0xFF;
    }

    private static ResponseStatusException tooBig() {
        return new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "a cover is at most " + MAX_BYTES / 1024 + " KB");
    }

    // the body is read here, before any transaction opens, so a slow sender does not hold a database connection; and only up to one
    // byte over the limit, so a huge body is refused without being read to the end
    @PutMapping(value = "/records/{clientId}/cover", consumes = "image/jpeg")
    ResponseEntity<Void> put(@Caller.Owner String owner, @PathVariable String clientId, HttpServletRequest req) throws IOException {
        if (!clientId.matches(ID)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        if (req.getContentLengthLong() > MAX_BYTES) throw tooBig();
        byte[] jpeg = req.getInputStream().readNBytes(MAX_BYTES + 1);
        if (jpeg.length > MAX_BYTES) throw tooBig();
        if (!isJpeg(jpeg)) throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT, "the cover must be a JPEG file");
        tx.executeWithoutResult(s -> store(user, clientId, jpeg));
        return ResponseEntity.noContent().build();
    }

    private void store(UUID user, String clientId, byte[] jpeg) {
        // The record row is locked first. DELETE /records/{clientId} locks the same row before it removes the cover, so a cover can
        // never be added to a record that is being deleted: either this runs first (and the delete removes what it added) or the
        // delete has committed (and the deletion mark is seen here: 410).
        List<UUID> found = db.queryForList("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ? FOR UPDATE", UUID.class, user, clientId);
        if (app.deleted(user, clientId)) throw new Reward.Refusal(HttpStatus.GONE, "record_deleted");
        if (found.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "no such record");
        boolean had = Boolean.TRUE.equals(db.queryForObject(
            "SELECT EXISTS (SELECT 1 FROM app_service.record_cover WHERE user_id = ? AND client_id = ?)", Boolean.class, user, clientId));
        if (!had && db.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, user) >= maxPerUser)
            throw new ResponseStatusException(HttpStatus.CONFLICT, "cover_limit");
        db.update("""
            INSERT INTO app_service.record_cover(user_id, client_id, jpeg) VALUES (?,?,?)
            ON CONFLICT (user_id, client_id) DO UPDATE SET jpeg = EXCLUDED.jpeg, updated_at = clock_timestamp()""", user, clientId, jpeg);
    }

    @GetMapping("/records/{clientId}/cover")
    ResponseEntity<byte[]> get(@Caller.Owner String owner, @PathVariable String clientId) {
        if (!clientId.matches(ID)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        List<byte[]> rows = db.queryForList("SELECT jpeg FROM app_service.record_cover WHERE user_id = ? AND client_id = ?", byte[].class, user, clientId);
        if (rows.isEmpty() || app.deleted(user, clientId)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        // a person's own picture: not for a shared cache, and the Content-Type is the one the bytes were checked for
        return ResponseEntity.ok().contentType(MediaType.IMAGE_JPEG).cacheControl(CacheControl.noCache().cachePrivate())
            .header("X-Content-Type-Options", "nosniff").body(rows.get(0));
    }

    // the same {"error": code} answer PUT /records gives for a deleted record (Reward.Answers does it for the controllers it lists)
    @ExceptionHandler(Reward.Refusal.class)
    ResponseEntity<Map<String, Object>> refused(Reward.Refusal r) { return ResponseEntity.status(r.status).body(Map.of("error", r.code)); }
}
