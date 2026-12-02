package com.robotable.app;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/**
 * 계정 삭제의 앱 서버 몫 (S15P31E109-542, 설계 S15P31E109-522 db/prototypes/account_deletion_v1).
 * The login service records a deletion request and its worker calls every service in order: block everywhere first,
 * then purge. Both calls can be repeated and give the same result, so the worker simply retries on any failure.
 * <ul>
 *   <li>block: adds the owner to owner_tombstone. From then on every user API refuses their remaining access token with
 *       410 (Caller) and the database refuses a new app_user row for that owner_id (V18 trigger).</li>
 *   <li>purge: only after block (409 otherwise). Removes what DELETE /me removes, rewards pseudonymized as before.
 *       A payout still on its way is 409 and the worker tries again later.</li>
 * </ul>
 * Caller.Deletion: a token from the login service with roles DELETION whose sub is this owner (403 for any other).
 */
@RestController
@RequestMapping("/api/app/v1/internal/owners")
class OwnerDeletionApi {
    private final JdbcTemplate db;
    private final AppApi app;

    OwnerDeletionApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    static void same(String allowed, String ownerId) {
        if (allowed == null || !allowed.equalsIgnoreCase(ownerId)) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
    }

    @PostMapping("/{ownerId}/block")
    Map<String, Object> block(@Caller.Deletion String allowed, @PathVariable String ownerId) {
        same(allowed, ownerId);
        db.update("INSERT INTO app_service.owner_tombstone(owner_id) VALUES (?) ON CONFLICT DO NOTHING", ownerId);
        return Map.of("result", "done", "blocked_at",
            db.queryForObject("SELECT blocked_at FROM app_service.owner_tombstone WHERE owner_id = ?", java.sql.Timestamp.class, ownerId).toInstant().toString());
    }

    @PostMapping("/{ownerId}/purge")
    @Transactional
    Map<String, Object> purge(@Caller.Deletion String allowed, @PathVariable String ownerId) {
        same(allowed, ownerId);
        if (db.queryForList("SELECT 1 FROM app_service.owner_tombstone WHERE owner_id = ? FOR UPDATE", Integer.class, ownerId).isEmpty())
            throw new ResponseStatusException(HttpStatus.CONFLICT, "not_blocked");
        List<UUID> users = db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, ownerId);
        for (UUID u : users) app.purgeUser(u);   // a rewarded user stays pseudonymized (owner_id 'deleted:…'), so a repeat finds none
        db.update("UPDATE app_service.owner_tombstone SET purged_at = coalesce(purged_at, clock_timestamp()) WHERE owner_id = ?", ownerId);
        return Map.of("result", "done", "users_removed", users.size());
    }
}
