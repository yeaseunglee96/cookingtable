package com.robotable.auth;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Owner links and refresh tokens.
 *
 * A successful provider login maps (provider, provider subject) to a stable owner_id UUID and starts a session family.
 * Each refresh returns a new refresh token and retires the old one; presenting a retired token again means a copy is in
 * someone else's hands, so the whole family is revoked. Raw refresh tokens exist only in the response; the table keeps
 * their SHA-256.
 */
@Service
public class Sessions {
    public static final List<String> PROVIDERS = List.of("kakao", "naver", "google");
    private static final SecureRandom RANDOM = new SecureRandom();
    private final JdbcTemplate db;
    private final TokenIssuer issuer;
    private final Duration refreshTtl;
    private final Clock clock;

    public Sessions(JdbcTemplate db, TokenIssuer issuer, @Value("${auth.refresh-token-ttl:P14D}") Duration refreshTtl, Clock clock) {
        this.db = db;
        this.issuer = issuer;
        this.refreshTtl = refreshTtl;
        this.clock = clock;
    }

    public record Tokens(UUID ownerId, TokenIssuer.AccessToken access, String refreshToken, long refreshExpiresInSeconds) {}

    /** Thrown for any refresh token that cannot be used; callers answer 401 without saying which case it was. */
    public static class InvalidRefreshToken extends RuntimeException {
        InvalidRefreshToken() { super("invalid refresh token"); }
    }

    /** Called after the provider has confirmed the login (OAuth2 callback). */
    @Transactional
    public Tokens login(String provider, String providerSubject) {
        return loginOwner(linkOwner(provider, providerSubject));
    }

    /** (provider, account) → our owner_id, created on first login. The app flow links first and starts the session later. */
    @Transactional
    public UUID linkOwner(String provider, String providerSubject) {
        if (!PROVIDERS.contains(provider)) throw new IllegalArgumentException("unknown provider");
        if (providerSubject == null || providerSubject.isBlank() || providerSubject.length() > 255) throw new IllegalArgumentException("bad provider subject");
        return db.queryForObject("""
            INSERT INTO auth_service.owner_link (provider, provider_subject, owner_id) VALUES (?, ?, ?)
            ON CONFLICT (provider, provider_subject) DO UPDATE SET last_login_at = now()
            RETURNING owner_id""", UUID.class, provider, providerSubject, UUID.randomUUID());
    }

    /** A new login (session family) for an owner the provider has already confirmed. */
    @Transactional
    public Tokens loginOwner(UUID owner) {
        return start(owner, UUID.randomUUID());
    }

    @Transactional(noRollbackFor = InvalidRefreshToken.class)
    public Tokens refresh(String rawRefreshToken) {
        byte[] hash = hash(rawRefreshToken);
        Row row = live(hash);
        db.update("UPDATE auth_service.refresh_token SET rotated_at = ? WHERE token_hash = ?", Timestamp.from(clock.instant()), hash);
        return start(row.ownerId(), row.familyId());
    }

    /** Ends the login that this refresh token belongs to. Unknown or already-revoked tokens are ignored. */
    @Transactional
    public void logout(String rawRefreshToken) {
        if (rawRefreshToken == null || rawRefreshToken.isBlank()) return;
        List<UUID> family = db.queryForList("SELECT family_id FROM auth_service.refresh_token WHERE token_hash = ?", UUID.class, hash(rawRefreshToken));
        family.forEach(this::revokeFamily);
    }

    /**
     * Removes everything this service keeps about the owner of a live refresh token (S15P31E109-364): every provider link,
     * every session and any unused app login code. The next provider login starts a new owner_id. A token that could not
     * refresh (unknown, expired, revoked, already rotated) cannot delete either; a rotated one ends its family as in refresh.
     */
    @Transactional(noRollbackFor = InvalidRefreshToken.class)
    public void deleteOwner(String rawRefreshToken) {
        UUID owner = live(hash(rawRefreshToken)).ownerId();
        db.update("DELETE FROM auth_service.email_account WHERE owner_id = ?", owner);
        db.update("DELETE FROM auth_service.local_account WHERE owner_id = ?", owner);
        db.update("DELETE FROM auth_service.app_login_code WHERE owner_id = ?", owner);
        db.update("DELETE FROM auth_service.refresh_token WHERE owner_id = ?", owner);
        db.update("DELETE FROM auth_service.owner_link WHERE owner_id = ?", owner);
    }

    private record Row(UUID familyId, UUID ownerId, Instant expiresAt, boolean rotated, boolean revoked) {}

    /** The row of a refresh token that may still be used, locked; anything else is InvalidRefreshToken. */
    private Row live(byte[] hash) {
        List<Row> rows = db.query("SELECT family_id, owner_id, expires_at, rotated_at, revoked_at FROM auth_service.refresh_token WHERE token_hash = ? FOR UPDATE",
            (rs, i) -> new Row(rs.getObject(1, UUID.class), rs.getObject(2, UUID.class), rs.getTimestamp(3).toInstant(),
                rs.getTimestamp(4) != null, rs.getTimestamp(5) != null), hash);
        if (rows.isEmpty()) throw new InvalidRefreshToken();
        Row row = rows.get(0);
        if (row.revoked() || !row.expiresAt().isAfter(clock.instant())) throw new InvalidRefreshToken();
        if (row.rotated()) {
            // reuse of a retired token: end this login everywhere (kept even though the exception is thrown)
            revokeFamily(row.familyId());
            throw new InvalidRefreshToken();
        }
        return row;
    }

    private Tokens start(UUID owner, UUID family) {
        byte[] secret = new byte[32];
        RANDOM.nextBytes(secret);
        String raw = Base64.getUrlEncoder().withoutPadding().encodeToString(secret);
        Instant now = clock.instant();
        db.update("INSERT INTO auth_service.refresh_token (token_hash, family_id, owner_id, issued_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            hash(raw), family, owner, Timestamp.from(now), Timestamp.from(now.plus(refreshTtl)));
        return new Tokens(owner, issuer.issue(owner), raw, refreshTtl.toSeconds());
    }

    private void revokeFamily(UUID family) {
        db.update("UPDATE auth_service.refresh_token SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL", Timestamp.from(clock.instant()), family);
    }

    static byte[] hash(String raw) {
        if (raw == null) throw new InvalidRefreshToken();
        try {
            return MessageDigest.getInstance("SHA-256").digest(raw.getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
