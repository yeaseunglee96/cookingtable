package com.robotable.auth;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

/** Enqueue action delivery without logging tokens; the configured SMTP adapter uses an encrypted outbox. */
interface EmailActionSender {
    void send(String email, String purpose, String token);
}

@Service
class EmailRateLimit {
    private final JdbcTemplate db;
    private final Clock clock;
    private final int ipPerMinute;
    EmailRateLimit(JdbcTemplate db, Clock clock, @Value("${auth.email.rate-limit-ip-per-minute:20}") int ipPerMinute) {
        if (ipPerMinute < 1 || ipPerMinute > 10000) throw new IllegalArgumentException("email IP rate limit must be between 1 and 10000");
        this.db = db; this.clock = clock; this.ipPerMinute = ipPerMinute;
    }

    // Separate transaction keeps rejected or failed requests counted. PostgreSQL serializes concurrent updates.
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public boolean allow(String kind, String address, String email) {
        Instant now = clock.instant();
        Instant start = Instant.ofEpochSecond((now.getEpochSecond() / 60) * 60);
        boolean ip = increment(kind + ":ip:" + address, start) <= ipPerMinute;
        boolean account = email == null || increment(kind + ":email:" + email, start) <= 5;
        // Opportunistic bounded cleanup; no raw addresses or email addresses are stored.
        db.update("DELETE FROM auth_service.email_rate_limit WHERE window_start < ?", Timestamp.from(now.minus(Duration.ofHours(2))));
        return ip && account;
    }
    private int increment(String value, Instant start) {
        return db.queryForObject("""
            INSERT INTO auth_service.email_rate_limit(bucket, window_start, attempts) VALUES (?, ?, 1)
            ON CONFLICT (bucket, window_start) DO UPDATE SET attempts = email_rate_limit.attempts + 1
            RETURNING attempts""", Integer.class, Sessions.hash(value), Timestamp.from(start));
    }
}

@Service
class EmailAccounts {
    private static final Pattern EMAIL = Pattern.compile("^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\\.[a-z0-9-]+)+$");
    private final JdbcTemplate db;
    private final Sessions sessions;
    private final Clock clock;
    private final EmailActionSender sender;
    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder(12);
    private final String dummy = encoder.encode(UUID.randomUUID().toString());
    private final SecureRandom random = new SecureRandom();
    EmailAccounts(JdbcTemplate db, Sessions sessions, Clock clock, ObjectProvider<EmailActionSender> sender) {
        this.db = db; this.sessions = sessions; this.clock = clock; this.sender = sender.getIfAvailable();
    }
    boolean enabled() { return sender != null; }
    static String email(String value) {
        if (value == null) return null;
        String v = value.strip().toLowerCase(Locale.ROOT);
        return v.length() <= 254 && EMAIL.matcher(v).matches() ? v : null;
    }
    static boolean password(String value) {
        return value != null && value.length() >= 12 && value.getBytes(StandardCharsets.UTF_8).length <= 72;
    }
    record Account(UUID owner, String hash, boolean verified) {}
    private Account account(String email) {
        List<Account> rows = db.query("SELECT owner_id, password_hash, verified_at IS NOT NULL FROM auth_service.email_account WHERE email=? FOR UPDATE",
            (rs, i) -> new Account(rs.getObject(1, UUID.class), rs.getString(2), rs.getBoolean(3)), email);
        return rows.isEmpty() ? null : rows.get(0);
    }
    @Transactional
    public void signup(String email, String password) {
        String hash = encoder.encode(password);
        db.update("""
            INSERT INTO auth_service.email_account(email, owner_id, password_hash) VALUES (?, ?, ?)
            ON CONFLICT (email) DO NOTHING""", email, UUID.randomUUID(), hash);
        Account a = account(email);
        if (!a.verified()) {
            // An unverified address can restart enrollment; never modify an established account.
            db.update("UPDATE auth_service.email_account SET password_hash=? WHERE email=?", hash, email);
            issue(email, "verify", Duration.ofHours(1));
        }
    }
    @Transactional
    public void recovery(String email) {
        Account a = account(email);
        if (a != null && a.verified()) issue(email, "reset", Duration.ofMinutes(30));
    }
    private void issue(String email, String purpose, Duration ttl) {
        byte[] bytes = new byte[32]; random.nextBytes(bytes);
        String token = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
        db.update("DELETE FROM auth_service.email_action_token WHERE email=? AND purpose=?", email, purpose);
        db.update("INSERT INTO auth_service.email_action_token(token_hash,email,purpose,expires_at) VALUES (?,?,?,?)",
            Sessions.hash(token), email, purpose, Timestamp.from(clock.instant().plus(ttl)));
        sender.send(email, purpose, token);
    }
    @Transactional
    public boolean verify(String token, String password) {
        String email = consume(token, "verify");
        if (email == null) return false;
        Account a = account(email);
        if (a == null || a.verified() || !encoder.matches(password, a.hash())) return false;
        db.update("UPDATE auth_service.email_account SET verified_at=? WHERE email=? AND verified_at IS NULL", Timestamp.from(clock.instant()), email);
        return true;
    }
    @Transactional
    public boolean reset(String token, String password) {
        String email = consume(token, "reset");
        if (email == null) return false;
        Account a = account(email);
        if (a == null || !a.verified()) return false;
        db.update("UPDATE auth_service.email_account SET password_hash=? WHERE email=?", encoder.encode(password), email);
        db.update("UPDATE auth_service.refresh_token SET revoked_at=? WHERE owner_id=? AND revoked_at IS NULL", Timestamp.from(clock.instant()), a.owner());
        db.update("DELETE FROM auth_service.email_action_token WHERE email=? AND purpose='reset'", email);
        return true;
    }
    private String consume(String token, String purpose) {
        if (token == null || !token.matches("[A-Za-z0-9_-]{43}")) return null;
        List<String> rows = db.query("""
            UPDATE auth_service.email_action_token SET consumed_at=?
            WHERE token_hash=? AND purpose=? AND consumed_at IS NULL AND expires_at>?
            RETURNING email""", (rs, i) -> rs.getString(1), Timestamp.from(clock.instant()), Sessions.hash(token), purpose, Timestamp.from(clock.instant()));
        return rows.isEmpty() ? null : rows.get(0);
    }
    @Transactional
    public Sessions.Tokens login(String email, String password) {
        Account a = account(email);
        boolean valid = encoder.matches(password, a == null ? dummy : a.hash());
        return a != null && a.verified() && valid ? sessions.loginOwner(a.owner()) : null;
    }
}

@RestController
@RequestMapping("/api/auth/email")
class EmailAccountsApi {
    private final EmailAccounts accounts;
    private final EmailRateLimit limit;
    EmailAccountsApi(EmailAccounts accounts, EmailRateLimit limit) { this.accounts = accounts; this.limit = limit; }
    record Body(String email, String password, String token, Boolean web) {}
    @GetMapping("/capabilities") ResponseEntity<?> capabilities() { return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("enabled", accounts.enabled())); }
    private ResponseEntity<?> error(HttpStatus status, String code) { return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).body(Map.of("error", code)); }
    private ResponseEntity<?> check(String operation, HttpServletRequest request, String email) {
        if (!accounts.enabled()) return error(HttpStatus.SERVICE_UNAVAILABLE, "unavailable");
        if (!limit.allow(operation, request.getRemoteAddr(), email)) return error(HttpStatus.TOO_MANY_REQUESTS, "rate_limited");
        return null;
    }
    private ResponseEntity<?> accepted() { return ResponseEntity.accepted().cacheControl(CacheControl.noStore()).build(); }
    @PostMapping("/signup") ResponseEntity<?> signup(@RequestBody(required=false) Body body, HttpServletRequest request) {
        String email = body == null ? null : EmailAccounts.email(body.email());
        ResponseEntity<?> rejected = check("signup", request, email); if (rejected != null) return rejected;
        if (email == null || !EmailAccounts.password(body.password())) return error(HttpStatus.BAD_REQUEST, "invalid_input");
        accounts.signup(email, body.password()); return accepted();
    }
    @PostMapping("/recovery") ResponseEntity<?> recovery(@RequestBody(required=false) Body body, HttpServletRequest request) {
        String email = body == null ? null : EmailAccounts.email(body.email());
        ResponseEntity<?> rejected = check("recovery", request, email); if (rejected != null) return rejected;
        if (email == null) return error(HttpStatus.BAD_REQUEST, "invalid_input");
        accounts.recovery(email); return accepted();
    }
    @PostMapping("/verify") ResponseEntity<?> verify(@RequestBody(required=false) Body body, HttpServletRequest request) {
        ResponseEntity<?> rejected = check("verify", request, null); if (rejected != null) return rejected;
        return body != null && EmailAccounts.password(body.password()) && accounts.verify(body.token(), body.password()) ? ResponseEntity.noContent().cacheControl(CacheControl.noStore()).build() : error(HttpStatus.BAD_REQUEST, "invalid_token");
    }
    @PostMapping("/reset") ResponseEntity<?> reset(@RequestBody(required=false) Body body, HttpServletRequest request) {
        ResponseEntity<?> rejected = check("reset", request, null); if (rejected != null) return rejected;
        if (body == null || !EmailAccounts.password(body.password())) return error(HttpStatus.BAD_REQUEST, "invalid_input");
        return accounts.reset(body.token(), body.password()) ? ResponseEntity.noContent().cacheControl(CacheControl.noStore()).build() : error(HttpStatus.BAD_REQUEST, "invalid_token");
    }
    @PostMapping("/login") ResponseEntity<?> login(@RequestBody(required=false) Body body, HttpServletRequest request) {
        String email = body == null ? null : EmailAccounts.email(body.email());
        ResponseEntity<?> rejected = check("login", request, email); if (rejected != null) return rejected;
        if (email == null || !EmailAccounts.password(body.password())) return error(HttpStatus.UNAUTHORIZED, "invalid_credentials");
        Sessions.Tokens tokens = accounts.login(email, body.password());
        return tokens == null ? error(HttpStatus.UNAUTHORIZED, "invalid_credentials") : AuthApi.tokenResponse(tokens, Boolean.TRUE.equals(body.web()));
    }
}
