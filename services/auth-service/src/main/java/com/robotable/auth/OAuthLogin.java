package com.robotable.auth;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.CookieValue;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Kakao/Naver/Google login for the web app (authorization code flow).
 *
 * start: make a random state and PKCE verifier, keep them server-side for 10 minutes, bind the state to this browser
 * with a short HttpOnly cookie, and send the browser to the provider.
 * callback: the state must exist, be unused, belong to this provider and match the browser cookie (stops login CSRF);
 * then the code is exchanged server-to-server and the provider's account id becomes our owner_id. The browser gets
 * only our refresh cookie and is sent back to /app/; the app asks /token/refresh for an access token.
 * Every failure looks the same to the browser (/app/?login=failed) and no provider token is stored.
 *
 * Phone app (3단계): the app makes its own verifier and starts with app_redirect=<the one configured deep link> and
 * app_challenge=S256(verifier). The provider part is unchanged. At the end the browser gets no cookie: it is sent to the
 * deep link with a one-time code (60 s) that only {@link AppLogin} can trade, and only together with that verifier.
 */
@RestController
@RequestMapping("/api/auth/oauth2")
public class OAuthLogin {
    static final String STATE_COOKIE = "robotable_oauth";
    static final Duration ATTEMPT_TTL = Duration.ofMinutes(10);
    static final String DEFAULT_RETURN = "/app/";
    static final Duration APP_CODE_TTL = Duration.ofSeconds(60);
    private static final Logger log = LoggerFactory.getLogger(OAuthLogin.class);
    private static final SecureRandom RANDOM = new SecureRandom();
    private final Providers providers;
    private final Sessions sessions;
    private final JdbcTemplate db;
    private final Clock clock;
    private final String appRedirect;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).followRedirects(HttpClient.Redirect.NEVER).build();
    private final JsonMapper json = JsonMapper.builder().build();

    public OAuthLogin(Providers providers, Sessions sessions, JdbcTemplate db, Clock clock,
                      @Value("${auth.app-redirect:}") String appRedirect) {
        this.providers = providers;
        this.sessions = sessions;
        this.db = db;
        this.clock = clock;
        this.appRedirect = appRedirect.strip();
    }

    @GetMapping("/authorization/{provider}")
    public ResponseEntity<Void> start(@PathVariable String provider, @RequestParam(name = "return_to", required = false) String returnTo,
                                      @RequestParam(name = "app_redirect", required = false) String appRedirectParam,
                                      @RequestParam(name = "app_challenge", required = false) String appChallenge) {
        var p = providers.get(provider).orElse(null);
        if (p == null) return ResponseEntity.notFound().build();
        boolean app = appRedirectParam != null || appChallenge != null;
        // exactly the one configured deep link, never a caller-chosen address; anything else is refused before the provider
        if (app && (appRedirect.isEmpty() || !appRedirect.equals(appRedirectParam) || !isChallenge(appChallenge)))
            return ResponseEntity.badRequest().cacheControl(CacheControl.noStore()).build();
        String state = random(32), verifier = random(48);
        db.update("DELETE FROM auth_service.oauth_attempt WHERE expires_at < ?", Timestamp.from(clock.instant()));
        db.update("INSERT INTO auth_service.oauth_attempt (state_hash, provider, code_verifier, return_to, expires_at, app_challenge) VALUES (?, ?, ?, ?, ?, ?)",
            sha256(state), provider, verifier, app ? appRedirect : safeReturn(returnTo), Timestamp.from(clock.instant().plus(ATTEMPT_TTL)),
            app ? appChallenge : null);
        Map<String, String> q = new LinkedHashMap<>();
        q.put("response_type", "code");
        q.put("client_id", p.clientId());
        q.put("redirect_uri", providers.callbackUri(provider));
        q.put("state", state);
        if (!p.scope().isBlank()) q.put("scope", p.scope());
        // S15P31E109-848: Google signed straight into the account the phone or browser already used, so another account (a QA account)
        // could not be picked. Always show Google's account chooser; Kakao and Naver are unchanged.
        if ("google".equals(provider)) q.put("prompt", "select_account");
        if (p.pkce()) {
            q.put("code_challenge", Base64.getUrlEncoder().withoutPadding().encodeToString(sha256(verifier)));
            q.put("code_challenge_method", "S256");
        }
        return ResponseEntity.status(HttpStatus.FOUND).cacheControl(CacheControl.noStore())
            .location(URI.create(p.authorizeUri() + "?" + form(q)))
            // Lax: the provider sends the browser back with a top-level GET, which Lax still allows; Strict would drop it
            .header(HttpHeaders.SET_COOKIE, ResponseCookie.from(STATE_COOKIE, state).httpOnly(true).secure(true).sameSite("Lax")
                .path("/api/auth/oauth2/callback/" + provider).maxAge(ATTEMPT_TTL).build().toString())
            .build();
    }

    @GetMapping("/callback/{provider}")
    public ResponseEntity<Void> callback(@PathVariable String provider, @RequestParam(required = false) String code,
                                         @RequestParam(required = false) String state,
                                         @CookieValue(name = STATE_COOKIE, required = false) String browserState) {
        var p = providers.get(provider).orElse(null);
        if (p == null) return ResponseEntity.notFound().build();
        String clear = ResponseCookie.from(STATE_COOKIE, "").httpOnly(true).secure(true).sameSite("Lax")
            .path("/api/auth/oauth2/callback/" + provider).maxAge(0).build().toString();
        Attempt a = (state == null || !state.equals(browserState)) ? null : take(state, provider);
        if (a == null) return failed(clear, null, "state");
        if (code == null) return failed(clear, a, "no code from " + provider);   // the user cancelled, or the provider refused
        String subject;
        try {
            subject = accountId(p, code, a.verifier(), state);
        } catch (Exception e) {
            return failed(clear, a, "provider " + provider + ": " + e.getMessage());
        }
        if (a.app()) {
            String appCode = random(32);
            db.update("INSERT INTO auth_service.app_login_code (code_hash, owner_id, app_challenge, expires_at) VALUES (?, ?, ?, ?)",
                sha256(appCode), sessions.linkOwner(provider, subject), a.appChallenge(), Timestamp.from(clock.instant().plus(APP_CODE_TTL)));
            return ResponseEntity.status(HttpStatus.FOUND).cacheControl(CacheControl.noStore())
                .location(URI.create(a.returnTo() + "?code=" + appCode)).header(HttpHeaders.SET_COOKIE, clear).build();
        }
        Sessions.Tokens t = sessions.login(provider, subject);
        return ResponseEntity.status(HttpStatus.FOUND).cacheControl(CacheControl.noStore()).location(URI.create(a.returnTo()))
            .header(HttpHeaders.SET_COOKIE, clear)
            .header(HttpHeaders.SET_COOKIE, AuthApi.cookie(t.refreshToken(), Duration.ofSeconds(t.refreshExpiresInSeconds())).toString())
            .build();
    }

    record Attempt(String verifier, String returnTo, String appChallenge) {
        boolean app() { return appChallenge != null; }
    }

    /** Single use: one DELETE … RETURNING reads and removes the row atomically, so a replayed state finds nothing. */
    Attempt take(String state, String provider) {
        List<Attempt> rows = db.query("DELETE FROM auth_service.oauth_attempt WHERE state_hash = ? AND provider = ? AND expires_at > ? RETURNING code_verifier, return_to, app_challenge",
            (rs, i) -> new Attempt(rs.getString(1), rs.getString(2), rs.getString(3)), sha256(state), provider, Timestamp.from(clock.instant()));
        return rows.isEmpty() ? null : rows.get(0);
    }

    /** Server-to-server: code → provider access token → account id. The provider's tokens are dropped right here. */
    String accountId(Providers.Provider p, String code, String verifier, String state) throws Exception {
        Map<String, String> f = new LinkedHashMap<>();
        f.put("grant_type", "authorization_code");
        f.put("client_id", p.clientId());
        if (!p.clientSecret().isBlank()) f.put("client_secret", p.clientSecret());
        f.put("redirect_uri", providers.callbackUri(p.name()));
        f.put("code", code);
        if (p.pkce()) f.put("code_verifier", verifier);
        if (p.tokenState()) f.put("state", state);   // Naver: no PKCE, but the token request repeats the state
        JsonNode token = send(HttpRequest.newBuilder(URI.create(p.tokenUri())).timeout(Duration.ofSeconds(10))
            .header("Content-Type", "application/x-www-form-urlencoded;charset=utf-8").POST(HttpRequest.BodyPublishers.ofString(form(f))).build());
        String access = token.path("access_token").asText("");
        if (access.isBlank()) throw new IllegalStateException("no access token");
        JsonNode me = send(HttpRequest.newBuilder(URI.create(p.userinfoUri())).timeout(Duration.ofSeconds(10))
            .header("Authorization", "Bearer " + access).GET().build());
        // "/response/id" (Naver nests the account id) is a JSON pointer; a plain name is a top-level field
        JsonNode id = p.subjectField().startsWith("/") ? me.at(p.subjectField()) : me.path(p.subjectField());
        String subject = id.asText("");
        if (subject.isBlank()) throw new IllegalStateException("no account id");
        return subject;
    }

    private JsonNode send(HttpRequest r) throws Exception {
        HttpResponse<byte[]> res = http.send(r, HttpResponse.BodyHandlers.ofByteArray());
        if (res.statusCode() != 200) {
            // providers answer errors with a short code (e.g. Kakao KOE…, OAuth "invalid_grant"); log only those fields
            JsonNode err = null;
            try { err = json.readTree(res.body()); } catch (Exception ignored) {}
            String why = err == null ? "" : (err.path("error").asText("") + " " + err.path("error_code").asText("")).trim();
            throw new IllegalStateException("HTTP " + res.statusCode() + " " + r.uri().getHost() + (why.isEmpty() ? "" : " " + why));
        }
        return json.readTree(res.body());
    }

    /** 모집에서 시작한 웹 로그인은 모집으로, 앱 로그인은 기존 경로로 실패를 돌려준다. */
    private ResponseEntity<Void> failed(String clearCookie, Attempt a, String reason) {
        log.info("oauth login failed: {}", reason);   // reason only; never codes, tokens or account ids
        String webReturn = a != null && "/participate/".equals(a.returnTo()) ? "/participate/" : DEFAULT_RETURN;
        String to = a != null && a.app() ? a.returnTo() + "?error=login_failed" : webReturn + "?login=failed";
        return ResponseEntity.status(HttpStatus.FOUND).cacheControl(CacheControl.noStore())
            .location(URI.create(to)).header(HttpHeaders.SET_COOKIE, clearCookie).build();
    }

    /** S256 challenge: 32 bytes as base64url without padding = 43 characters. */
    static boolean isChallenge(String c) {
        return c != null && c.length() == 43 && c.chars().allMatch(ch -> ch < 0x80 && Character.isLetterOrDigit(ch) || ch == '-' || ch == '_');
    }

    /** 기존 앱 경로와 정확히 일치하는 모집 진입점만 허용한다. 외부 주소·모집 하위 경로는 받지 않는다. */
    static String safeReturn(String r) {
        if ("/participate/".equals(r)) return r;
        if (r == null || !r.startsWith("/app/") || r.contains("//") || r.contains("\\") || r.contains("..") || r.chars().anyMatch(c -> c < 0x20) || r.length() > 200) return DEFAULT_RETURN;
        return r;
    }

    private static String form(Map<String, String> m) {
        return m.entrySet().stream().map(e -> URLEncoder.encode(e.getKey(), StandardCharsets.UTF_8) + "=" + URLEncoder.encode(e.getValue(), StandardCharsets.UTF_8))
            .collect(Collectors.joining("&"));
    }

    private static String random(int bytes) {
        byte[] b = new byte[bytes];
        RANDOM.nextBytes(b);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(b);
    }

    static byte[] sha256(String s) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.US_ASCII));
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
