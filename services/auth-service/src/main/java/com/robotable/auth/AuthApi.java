package com.robotable.auth;

import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.CookieValue;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Public endpoints under /api/auth (Nginx keeps the prefix).
 *
 * Web (/app/ on the same origin) keeps the refresh token in an HttpOnly cookie limited to /api/auth with
 * SameSite=Strict, so page scripts never see it and other sites cannot send it. Phone apps send it in the JSON body and
 * keep it in the platform's secure storage.
 */
@RestController
@RequestMapping("/api/auth")
public class AuthApi {
    static final String COOKIE = "robotable_rt";
    private final SigningKeys keys;
    private final Sessions sessions;

    public AuthApi(SigningKeys keys, Sessions sessions) {
        this.keys = keys;
        this.sessions = sessions;
    }

    /** Public keys for request-service and app-service. Short cache so a key change is picked up within minutes. */
    @GetMapping("/.well-known/jwks.json")
    public ResponseEntity<Map<String, Object>> jwks() {
        return ResponseEntity.ok().cacheControl(CacheControl.maxAge(Duration.ofMinutes(5)).cachePublic()).body(keys.jwks());
    }

    public record RefreshBody(String refresh_token) {}

    @PostMapping("/token/refresh")
    public ResponseEntity<Map<String, Object>> refresh(@CookieValue(name = COOKIE, required = false) String cookie,
                                                       @RequestBody(required = false) RefreshBody body) {
        boolean web = cookie != null;
        Sessions.Tokens t = sessions.refresh(web ? cookie : body == null ? null : body.refresh_token());
        return tokenResponse(t, web);
    }

    @PostMapping("/logout")
    public ResponseEntity<Void> logout(@CookieValue(name = COOKIE, required = false) String cookie,
                                       @RequestBody(required = false) RefreshBody body) {
        sessions.logout(cookie != null ? cookie : body == null ? null : body.refresh_token());
        return ResponseEntity.noContent().header(HttpHeaders.SET_COOKIE, cookie(null, Duration.ZERO).toString()).build();
    }

    /**
     * "Delete my account" for the login side (S15P31E109-364): proven by the same refresh token as refresh/logout
     * (cookie on the web, body in apps). The app deletes its own data first (app-service DELETE /me needs an access
     * token), then calls this. Access tokens already issued stay valid until they expire (up to an hour).
     */
    @DeleteMapping("/me")
    public ResponseEntity<Void> deleteMe(@CookieValue(name = COOKIE, required = false) String cookie,
                                         @RequestBody(required = false) RefreshBody body) {
        sessions.deleteOwner(cookie != null ? cookie : body == null ? null : body.refresh_token());
        return ResponseEntity.noContent().cacheControl(CacheControl.noStore())
            .header(HttpHeaders.SET_COOKIE, cookie(null, Duration.ZERO).toString()).build();
    }

    /** Shared by refresh and, later, the OAuth2 callback. Never cached: the body holds credentials. */
    static ResponseEntity<Map<String, Object>> tokenResponse(Sessions.Tokens t, boolean web) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("access_token", t.access().value());
        out.put("token_type", "Bearer");
        out.put("expires_in", t.access().expiresInSeconds());
        var reply = ResponseEntity.ok().cacheControl(CacheControl.noStore());
        if (web) reply.header(HttpHeaders.SET_COOKIE, cookie(t.refreshToken(), Duration.ofSeconds(t.refreshExpiresInSeconds())).toString());
        else {
            out.put("refresh_token", t.refreshToken());
            out.put("refresh_expires_in", t.refreshExpiresInSeconds());
        }
        return reply.body(out);
    }

    static ResponseCookie cookie(String value, Duration maxAge) {
        return ResponseCookie.from(COOKIE, value == null ? "" : value)
            .httpOnly(true).secure(true).sameSite("Strict").path("/api/auth").maxAge(maxAge).build();
    }

    @ExceptionHandler(Sessions.InvalidRefreshToken.class)
    ResponseEntity<Map<String, String>> invalid() {
        // one answer for missing, expired, revoked and reused tokens, so a caller learns nothing about which it was
        return ResponseEntity.status(HttpStatus.UNAUTHORIZED).cacheControl(CacheControl.noStore())
            .header(HttpHeaders.SET_COOKIE, cookie(null, Duration.ZERO).toString()).body(Map.of("error", "invalid_refresh_token"));
    }
}
