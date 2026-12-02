package com.robotable.auth;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Clock;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Phone app half of the login (3단계): the one-time code from the deep link + the app's PKCE verifier → tokens in JSON.
 *
 * The code is deleted on the first try whatever the outcome, so it can be tried once; a copy taken by another app that
 * registered the same scheme is useless without the verifier, which never left the real app. After this the app uses
 * the existing /token/refresh and /logout with {"refresh_token": "..."} in the body.
 */
@RestController
@RequestMapping("/api/auth/app")
public class AppLogin {
    private final JdbcTemplate db;
    private final Sessions sessions;
    private final Clock clock;

    public AppLogin(JdbcTemplate db, Sessions sessions, Clock clock) {
        this.db = db;
        this.sessions = sessions;
        this.clock = clock;
    }

    public record TokenBody(String code, String code_verifier) {}

    private record Code(UUID owner, String challenge, Instant expiresAt) {}

    @PostMapping("/token")
    public ResponseEntity<Map<String, Object>> token(@RequestBody(required = false) TokenBody body) {
        if (body == null || body.code() == null || body.code().length() > 100 || !isVerifier(body.code_verifier())) return invalid();
        List<Code> rows = db.query("DELETE FROM auth_service.app_login_code WHERE code_hash = ? RETURNING owner_id, app_challenge, expires_at",
            (rs, i) -> new Code(rs.getObject(1, UUID.class), rs.getString(2), rs.getTimestamp(3).toInstant()), OAuthLogin.sha256(body.code()));
        if (rows.isEmpty()) return invalid();
        Code c = rows.get(0);
        String s256 = Base64.getUrlEncoder().withoutPadding().encodeToString(OAuthLogin.sha256(body.code_verifier()));
        if (!c.expiresAt().isAfter(clock.instant())
            || !MessageDigest.isEqual(s256.getBytes(StandardCharsets.US_ASCII), c.challenge().getBytes(StandardCharsets.US_ASCII))) return invalid();
        return AuthApi.tokenResponse(sessions.loginOwner(c.owner()), false);
    }

    /** RFC 7636: 43–128 characters of A–Z a–z 0–9 - . _ ~ */
    static boolean isVerifier(String v) {
        return v != null && v.length() >= 43 && v.length() <= 128
            && v.chars().allMatch(ch -> ch < 0x80 && Character.isLetterOrDigit(ch) || ch == '-' || ch == '.' || ch == '_' || ch == '~');
    }

    /** One answer for unknown, used, expired and wrong-verifier codes (OAuth's invalid_grant). */
    private static ResponseEntity<Map<String, Object>> invalid() {
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).cacheControl(CacheControl.noStore()).body(Map.of("error", "invalid_grant"));
    }
}
