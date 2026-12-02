package com.robotable.auth;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import jakarta.servlet.http.HttpServletRequest;

/**
 * 이메일 주인을 확인하지 않는 아이디(이메일)·비밀번호 계정. S15P31E109-570(장효준, 브랜치 feat/S15P31E109-570-direct-auth의
 * a88dfe2c0b)에서 그대로 옮겼다(S15P31E109-835). 평가자 시험 계정처럼 우리가 미리 만들어 나눠 주는 계정에만 쓴다.
 */
@Service
class LocalAccountStore {
    private static final Pattern EMAIL = Pattern.compile("^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\\.[a-z0-9-]+)+$");
    private final JdbcTemplate db;
    private final Sessions sessions;
    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder(12);
    private final String dummy = encoder.encode(UUID.randomUUID().toString());
    LocalAccountStore(JdbcTemplate db, Sessions sessions) { this.db = db; this.sessions = sessions; }
    static String email(String value) {
        if (value == null) return null;
        String normalized = value.strip().toLowerCase(Locale.ROOT);
        return normalized.length() <= 254 && EMAIL.matcher(normalized).matches() ? normalized : null;
    }
    static boolean password(String value) {
        if (value == null) return false;
        int bytes = value.getBytes(StandardCharsets.UTF_8).length;
        return value.length() >= 12 && bytes <= 72;
    }
    record Account(UUID owner, String hash) {}
    @Transactional
    Sessions.Tokens signup(String email, String password) {
        UUID owner = UUID.randomUUID();
        int inserted = db.update("INSERT INTO auth_service.local_account(email,password_hash,owner_id) VALUES (?,?,?) ON CONFLICT (email) DO NOTHING", email, encoder.encode(password), owner);
        return inserted == 0 ? null : sessions.loginOwner(owner);
    }
    @Transactional
    Sessions.Tokens login(String email, String password) {
        List<Account> rows = db.query("SELECT owner_id,password_hash FROM auth_service.local_account WHERE email=? FOR UPDATE", (rs, n) -> new Account(rs.getObject(1, UUID.class), rs.getString(2)), email);
        Account a = rows.isEmpty() ? null : rows.get(0);
        // an unknown address still pays for one BCrypt check, so the reply time does not tell which addresses exist
        boolean valid = encoder.matches(password, a == null ? dummy : a.hash());
        return a != null && valid ? sessions.loginOwner(a.owner()) : null;
    }
}

/**
 * The app's "시험용 이메일 로그인" button (apps/cooking_app/src/app/login.tsx) shows only when capabilities answers enabled=true.
 * Off by default (auth.local-test-enabled). The 570 branch also needed the local-direct-auth profile; that is replaced by the
 * signup allow-list below, so turning it on in production is one switch plus the list of addresses we hand out.
 *
 * Changes from 570 (S15P31E109-835):
 * - Signup takes only the addresses in auth.local-signup-allow: an exact address, or "@domain" for every address at that
 *   domain, comma separated. Empty means nobody can sign up; login still works for accounts that already exist.
 * - The per-minute limit is the DB-backed EmailRateLimit the email login uses (per observed peer and per address, shared by
 *   every instance and kept across restarts) instead of a map in this process. Behind the proxy every phone can look like one
 *   peer, so the peer bucket (auth.email.rate-limit-ip-per-minute, 20 by default) is shared by everyone; each address also
 *   has its own 5 a minute, so one evaluator's typos use at most 5 of the shared 20.
 */
@RestController
@RequestMapping("/api/auth/local")
class LocalAccounts {
    private final LocalAccountStore store;
    private final EmailRateLimit limit;
    private final boolean enabled;
    private final List<String> signupAllow;
    LocalAccounts(LocalAccountStore store, EmailRateLimit limit,
                  @Value("${auth.local-test-enabled:false}") boolean enabled,
                  @Value("${auth.local-signup-allow:}") String signupAllow) {
        this.store = store; this.limit = limit; this.enabled = enabled;
        this.signupAllow = Arrays.stream(signupAllow.split(",")).map(s -> s.strip().toLowerCase(Locale.ROOT)).filter(s -> !s.isEmpty()).toList();
    }
    boolean signupAllowed(String email) {
        for (String entry : signupAllow) if (entry.startsWith("@") ? email.endsWith(entry) : email.equals(entry)) return true;
        return false;
    }
    record Credentials(String email, String password, Boolean web) {}
    @GetMapping("/capabilities")
    ResponseEntity<Map<String, Boolean>> capabilities() {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("enabled", enabled));
    }
    @PostMapping("/signup")
    ResponseEntity<?> signup(@RequestBody(required=false) Credentials body, HttpServletRequest request) {
        if (!enabled) return error(HttpStatus.NOT_FOUND, "unavailable");
        String email = body == null ? null : LocalAccountStore.email(body.email());
        if (!limit.allow("local-signup", request.getRemoteAddr(), email)) return error(HttpStatus.TOO_MANY_REQUESTS, "rate_limited");
        if (email == null || !LocalAccountStore.password(body.password())) return error(HttpStatus.BAD_REQUEST, "invalid_input");
        if (!signupAllowed(email)) return error(HttpStatus.FORBIDDEN, "signup_closed");
        Sessions.Tokens tokens = store.signup(email, body.password());
        return tokens == null ? error(HttpStatus.CONFLICT, "email_taken") : AuthApi.tokenResponse(tokens, Boolean.TRUE.equals(body.web()));
    }
    @PostMapping("/login")
    ResponseEntity<?> login(@RequestBody(required=false) Credentials body, HttpServletRequest request) {
        if (!enabled) return error(HttpStatus.NOT_FOUND, "unavailable");
        String email = body == null ? null : LocalAccountStore.email(body.email());
        if (!limit.allow("local-login", request.getRemoteAddr(), email)) return error(HttpStatus.TOO_MANY_REQUESTS, "rate_limited");
        if (email == null || !LocalAccountStore.password(body.password())) return error(HttpStatus.UNAUTHORIZED, "invalid_credentials");
        Sessions.Tokens tokens = store.login(email, body.password());
        return tokens == null ? error(HttpStatus.UNAUTHORIZED, "invalid_credentials") : AuthApi.tokenResponse(tokens, Boolean.TRUE.equals(body.web()));
    }
    private ResponseEntity<Map<String,String>> error(HttpStatus status, String code) {
        return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).body(Map.of("error", code));
    }
}
