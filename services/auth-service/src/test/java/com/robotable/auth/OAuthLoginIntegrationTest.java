package com.robotable.auth;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.net.URI;
import java.net.URLDecoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Base64;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * The whole browser login against a fake Kakao on loopback: start → provider redirect → callback → refresh cookie.
 * The fake provider checks what the real one checks (client id/secret, redirect URI, PKCE verifier) and hands out a
 * fixed member number, so the test needs no network and no real account.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class OAuthLoginIntegrationTest {
    static final String CLIENT_ID = "test-client", SECRET = "test-secret", MEMBER = "4242";
    EmbeddedPostgres pg;
    HttpServer kakao;
    ConfigurableApplicationContext app;
    Path keysDir;
    String base, callbackBase;
    final Map<String, String> issuedCodes = new ConcurrentHashMap<>();   // code -> code_challenge
    final Map<String, String> naverCodes = new ConcurrentHashMap<>();    // code -> state it was issued for
    final HttpClient client = HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NEVER).build();

    static Map<String, String> query(String q) {
        Map<String, String> m = new HashMap<>();
        if (q == null || q.isEmpty()) return m;
        for (String kv : q.split("&")) {
            int i = kv.indexOf('=');
            m.put(URLDecoder.decode(kv.substring(0, i), StandardCharsets.UTF_8), URLDecoder.decode(kv.substring(i + 1), StandardCharsets.UTF_8));
        }
        return m;
    }

    @BeforeAll void start() throws Exception {
        kakao = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        kakao.createContext("/oauth/token", x -> {
            Map<String, String> f = query(new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String challenge = issuedCodes.remove(f.getOrDefault("code", ""));
            boolean ok = challenge != null && CLIENT_ID.equals(f.get("client_id")) && SECRET.equals(f.get("client_secret"))
                && (callbackBase + "/api/auth/oauth2/callback/kakao").equals(f.get("redirect_uri"))
                && challenge.equals(s256(f.getOrDefault("code_verifier", "")));
            byte[] body = (ok ? "{\"access_token\":\"kakao-at\",\"token_type\":\"bearer\"}" : "{\"error\":\"invalid_grant\"}").getBytes();
            x.sendResponseHeaders(ok ? 200 : 400, body.length); x.getResponseBody().write(body); x.close();
        });
        kakao.createContext("/v2/user/me", x -> {
            boolean ok = "Bearer kakao-at".equals(x.getRequestHeaders().getFirst("Authorization"));
            byte[] body = (ok ? "{\"id\":" + MEMBER + "}" : "{}").getBytes();
            x.sendResponseHeaders(ok ? 200 : 401, body.length); x.getResponseBody().write(body); x.close();
        });
        kakao.createContext("/google/token", x -> {
            Map<String, String> f = query(new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String challenge = issuedCodes.remove(f.getOrDefault("code", ""));
            boolean ok = challenge != null && CLIENT_ID.equals(f.get("client_id")) && SECRET.equals(f.get("client_secret"))
                && (callbackBase + "/api/auth/oauth2/callback/google").equals(f.get("redirect_uri"))
                && challenge.equals(s256(f.getOrDefault("code_verifier", "")));
            byte[] body = (ok ? "{\"access_token\":\"google-at\",\"token_type\":\"bearer\"}" : "{\"error\":\"invalid_grant\"}").getBytes();
            x.sendResponseHeaders(ok ? 200 : 400, body.length); x.getResponseBody().write(body); x.close();
        });
        kakao.createContext("/google/userinfo", x -> {
            boolean ok = "Bearer google-at".equals(x.getRequestHeaders().getFirst("Authorization"));
            byte[] body = (ok ? "{\"sub\":\"google-new-user\"}" : "{}").getBytes();
            x.sendResponseHeaders(ok ? 200 : 401, body.length); x.getResponseBody().write(body); x.close();
        });
        // fake Naver (S15P31E109-691): no PKCE, the token request repeats the state, errors come back as HTTP 200 + "error",
        // and the account id sits inside "response"
        kakao.createContext("/naver/token", x -> {
            Map<String, String> f = query(new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String state = naverCodes.remove(f.getOrDefault("code", ""));
            boolean ok = state != null && state.equals(f.get("state")) && CLIENT_ID.equals(f.get("client_id")) && SECRET.equals(f.get("client_secret"))
                && "authorization_code".equals(f.get("grant_type")) && !f.containsKey("code_verifier");
            byte[] body = (ok ? "{\"access_token\":\"naver-at\",\"token_type\":\"bearer\"}" : "{\"error\":\"invalid_request\"}").getBytes();
            x.sendResponseHeaders(200, body.length); x.getResponseBody().write(body); x.close();
        });
        kakao.createContext("/naver/me", x -> {
            boolean ok = "Bearer naver-at".equals(x.getRequestHeaders().getFirst("Authorization"));
            byte[] body = (ok ? "{\"resultcode\":\"00\",\"message\":\"success\",\"response\":{\"id\":\"naver-member-1\"}}" : "{\"resultcode\":\"024\"}").getBytes();
            x.sendResponseHeaders(ok ? 200 : 401, body.length); x.getResponseBody().write(body); x.close();
        });
        kakao.start();
        String fake = "http://127.0.0.1:" + kakao.getAddress().getPort();

        keysDir = Files.createTempDirectory("auth-keys");
        Path key = AuthServiceIntegrationTest.newKey(keysDir, "current.pem", 2048);
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE auth_oauth_test");
        callbackBase = "http://localhost:18020";
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/auth_oauth_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--auth.signing-key-file=" + key, "--auth.public-base-url=" + callbackBase,
            "--auth.provider.kakao.client-id=" + CLIENT_ID, "--auth.provider.kakao.client-secret=" + SECRET,
            "--auth.provider.kakao.authorize-uri=" + fake + "/oauth/authorize", "--auth.provider.kakao.token-uri=" + fake + "/oauth/token",
            "--auth.provider.kakao.userinfo-uri=" + fake + "/v2/user/me",
            "--auth.provider.google.client-id=" + CLIENT_ID, "--auth.provider.google.client-secret=" + SECRET,
            "--auth.provider.google.authorize-uri=" + fake + "/google/authorize", "--auth.provider.google.token-uri=" + fake + "/google/token",
            "--auth.provider.google.userinfo-uri=" + fake + "/google/userinfo",
            "--auth.provider.naver.client-id=" + CLIENT_ID, "--auth.provider.naver.client-secret=" + SECRET,
            "--auth.provider.naver.authorize-uri=" + fake + "/naver/authorize", "--auth.provider.naver.token-uri=" + fake + "/naver/token",
            "--auth.provider.naver.userinfo-uri=" + fake + "/naver/me");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/auth";
    }
    @AfterAll void stop() throws Exception {
        if (app != null) app.close();
        if (pg != null) pg.close();
        if (kakao != null) kakao.stop(0);
        if (keysDir != null) try (var files = Files.walk(keysDir)) { files.sorted(java.util.Comparator.reverseOrder()).forEach(f -> f.toFile().delete()); }
    }

    static String s256(String v) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(OAuthLogin.sha256(v));
    }

    HttpResponse<String> get(String url, String cookie) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(url));
        if (cookie != null) b.header("Cookie", cookie);
        return client.send(b.build(), HttpResponse.BodyHandlers.ofString());
    }

    static String cookieValue(HttpResponse<?> r, String name) {
        return r.headers().allValues("Set-Cookie").stream().filter(c -> c.startsWith(name + "=")).map(c -> c.substring(name.length() + 1, c.indexOf(';')))
            .findFirst().orElse(null);
    }

    record Started(String state, String stateCookie, Map<String, String> q) {}

    /** What the browser does on "카카오로 로그인": our start URL, then the provider would ask the user and redirect back. */
    Started startLogin(String returnTo) throws Exception {
        var r = get(base + "/oauth2/authorization/kakao" + (returnTo == null ? "" : "?return_to=" + returnTo), null);
        assertEquals(302, r.statusCode());
        URI to = URI.create(r.headers().firstValue("Location").orElseThrow());
        Map<String, String> q = query(to.getRawQuery());
        String stateCookie = r.headers().allValues("Set-Cookie").stream().filter(c -> c.startsWith(OAuthLogin.STATE_COOKIE + "=")).findFirst().orElseThrow();
        assertTrue(stateCookie.contains("HttpOnly") && stateCookie.contains("SameSite=Lax"), stateCookie);
        return new Started(q.get("state"), cookieValue(r, OAuthLogin.STATE_COOKIE), q);
    }

    String providerApproves(Started s) {
        String code = "code-" + System.nanoTime();
        issuedCodes.put(code, s.q().get("code_challenge"));
        return code;
    }

    @Test void fullLoginGivesARefreshCookieAndTheSameOwnerEachTime() throws Exception {
        Started s = startLogin("/app/record");
        assertEquals(CLIENT_ID, s.q().get("client_id"));
        assertEquals(callbackBase + "/api/auth/oauth2/callback/kakao", s.q().get("redirect_uri"));
        assertEquals("S256", s.q().get("code_challenge_method"));
        assertNull(s.q().get("scope"), "Kakao asks for no consent items");
        assertNull(s.q().get("prompt"), "Kakao login is unchanged (S15P31E109-848)");

        var cb = get(base + "/oauth2/callback/kakao?code=" + providerApproves(s) + "&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
        assertEquals(302, cb.statusCode());
        assertEquals("/app/record", cb.headers().firstValue("Location").orElseThrow());
        String rt = cookieValue(cb, AuthApi.COOKIE);
        assertNotNull(rt);

        // the app then trades the cookie for an access token
        var refresh = client.send(HttpRequest.newBuilder(URI.create(base + "/token/refresh")).header("Cookie", AuthApi.COOKIE + "=" + rt)
            .POST(HttpRequest.BodyPublishers.noBody()).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(200, refresh.statusCode());
        var db = app.getBean(JdbcTemplate.class);
        String owner = db.queryForObject("SELECT owner_id::text FROM auth_service.owner_link WHERE provider='kakao' AND provider_subject=?", String.class, MEMBER);
        assertTrue(refresh.body().contains("access_token"));

        // second login with the same Kakao account: same owner, attempt rows are consumed
        Started again = startLogin(null);
        var cb2 = get(base + "/oauth2/callback/kakao?code=" + providerApproves(again) + "&state=" + again.state(), OAuthLogin.STATE_COOKIE + "=" + again.stateCookie());
        assertEquals("/app/", cb2.headers().firstValue("Location").orElseThrow());
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE provider='kakao'", Integer.class));
        assertEquals(owner, db.queryForObject("SELECT owner_id::text FROM auth_service.owner_link WHERE provider_subject=?", String.class, MEMBER));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.oauth_attempt", Integer.class));
    }

    @Test void recruitmentLoginReturnsToTheExactPageWithTheAppRefreshCookie() throws Exception {
        Started s = startLogin("/participate/");
        var callback = get(base + "/oauth2/callback/kakao?code=" + providerApproves(s) + "&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
        assertEquals(302, callback.statusCode());
        assertEquals("/participate/", callback.headers().firstValue("Location").orElseThrow());
        assertNotNull(cookieValue(callback, AuthApi.COOKIE));

        Started failure = startLogin("/participate/");
        var rejected = get(base + "/oauth2/callback/kakao?code=not-issued&state=" + failure.state(), OAuthLogin.STATE_COOKIE + "=" + failure.stateCookie());
        assertEquals("/participate/?login=failed", rejected.headers().firstValue("Location").orElseThrow());
        assertNull(cookieValue(rejected, AuthApi.COOKIE));
    }

    @Test void recruitmentReturnDoesNotAllowOtherHostsOrPathVariants() {
        assertEquals("/participate/", OAuthLogin.safeReturn("/participate/"));
        assertEquals("/app/record", OAuthLogin.safeReturn("/app/record"));
        for (String path : java.util.List.of("https://evil.invalid/participate/", "//evil.invalid/participate/", "/participate//evil.invalid", "/participate/../app/", "/participate/%2e%2e/", "/participate/?next=https://evil.invalid", "/participate/#next", "/participate/\\evil", "/participate/\r\nLocation:evil", "/participate")) {
            assertEquals("/app/", OAuthLogin.safeReturn(path), path);
        }
    }

    @Test void firstGoogleLoginCreatesStableOwnerWithoutEmailSignup() throws Exception {
        var db=app.getBean(JdbcTemplate.class);
        assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE provider='google' AND provider_subject='google-new-user'",Integer.class));
        var start=get(base+"/oauth2/authorization/google",null); assertEquals(302,start.statusCode());
        Map<String,String> q=query(URI.create(start.headers().firstValue("Location").orElseThrow()).getRawQuery());
        assertEquals("select_account",q.get("prompt"),"Google always shows its account chooser (S15P31E109-848)");
        String cookie=cookieValue(start,OAuthLogin.STATE_COOKIE); String code="google-code-"+System.nanoTime(); issuedCodes.put(code,q.get("code_challenge"));
        var callback=get(base+"/oauth2/callback/google?code="+code+"&state="+q.get("state"),OAuthLogin.STATE_COOKIE+"="+cookie);
        assertEquals(302,callback.statusCode()); assertNotNull(cookieValue(callback,AuthApi.COOKIE));
        assertEquals(1,db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE provider='google' AND provider_subject='google-new-user'",Integer.class));
        assertEquals(0,db.queryForObject("SELECT count(*) FROM auth_service.email_account",Integer.class));
    }

    @Test void naverLoginUsesStateInsteadOfPkceAndReadsNestedId() throws Exception {
        var db = app.getBean(JdbcTemplate.class);
        var start = get(base + "/oauth2/authorization/naver", null);
        assertEquals(302, start.statusCode());
        URI to = URI.create(start.headers().firstValue("Location").orElseThrow());
        assertTrue(to.getPath().endsWith("/naver/authorize"), to.toString());
        Map<String, String> q = query(to.getRawQuery());
        assertFalse(q.containsKey("code_challenge"), "Naver gets no PKCE challenge");
        assertEquals(callbackBase + "/api/auth/oauth2/callback/naver", q.get("redirect_uri"));
        String cookie = cookieValue(start, OAuthLogin.STATE_COOKIE), code = "naver-code-" + System.nanoTime();
        naverCodes.put(code, q.get("state"));
        var callback = get(base + "/oauth2/callback/naver?code=" + code + "&state=" + q.get("state"), OAuthLogin.STATE_COOKIE + "=" + cookie);
        assertEquals(302, callback.statusCode());
        assertEquals("/app/", callback.headers().firstValue("Location").orElseThrow());
        assertNotNull(cookieValue(callback, AuthApi.COOKIE));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE provider='naver' AND provider_subject='naver-member-1'", Integer.class));
    }

    @Test void naverErrorWithHttp200IsAFailedLogin() throws Exception {
        var start = get(base + "/oauth2/authorization/naver", null);
        Map<String, String> q = query(URI.create(start.headers().firstValue("Location").orElseThrow()).getRawQuery());
        String cookie = cookieValue(start, OAuthLogin.STATE_COOKIE);
        // a code Naver never issued: the token endpoint answers 200 {"error":...}
        var callback = get(base + "/oauth2/callback/naver?code=unknown&state=" + q.get("state"), OAuthLogin.STATE_COOKIE + "=" + cookie);
        assertEquals(302, callback.statusCode());
        assertEquals("/app/?login=failed", callback.headers().firstValue("Location").orElseThrow());
        assertNull(cookieValue(callback, AuthApi.COOKIE));
    }

    @Test void stateMustMatchThisBrowserAndCanBeUsedOnce() throws Exception {
        Started s = startLogin(null);
        String code = providerApproves(s);
        // login CSRF: someone else's browser (no or another state cookie) cannot finish this login
        var noCookie = get(base + "/oauth2/callback/kakao?code=" + code + "&state=" + s.state(), null);
        assertEquals("/app/?login=failed", noCookie.headers().firstValue("Location").orElseThrow());
        assertNull(cookieValue(noCookie, AuthApi.COOKIE));
        var other = get(base + "/oauth2/callback/kakao?code=" + code + "&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=someone-else");
        assertEquals("/app/?login=failed", other.headers().firstValue("Location").orElseThrow());

        var ok = get(base + "/oauth2/callback/kakao?code=" + code + "&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
        assertNotNull(cookieValue(ok, AuthApi.COOKIE));
        var replay = get(base + "/oauth2/callback/kakao?code=" + code + "&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
        assertEquals("/app/?login=failed", replay.headers().firstValue("Location").orElseThrow());
    }

    @Test void providerRefusalAndWrongVerifierFailWithoutDetails() throws Exception {
        Started s = startLogin(null);
        issuedCodes.put("tampered", "not-the-challenge");   // token endpoint will reject: verifier does not match
        var r = get(base + "/oauth2/callback/kakao?code=tampered&state=" + s.state(), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
        assertEquals("/app/?login=failed", r.headers().firstValue("Location").orElseThrow());
        assertNull(cookieValue(r, AuthApi.COOKIE));
    }

    static final String APP = "cooking-record://auth";

    HttpResponse<String> appToken(String code, String verifier) throws Exception {
        String body = "{\"code\":\"" + code + "\",\"code_verifier\":\"" + verifier + "\"}";
        return client.send(HttpRequest.newBuilder(URI.create(base + "/app/token")).header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
    }

    /** What the phone app does: its own verifier, our start URL with the deep link, then the provider approves. */
    HttpResponse<String> appLogin(String verifier) throws Exception {
        var r = get(base + "/oauth2/authorization/kakao?app_redirect=" + java.net.URLEncoder.encode(APP, StandardCharsets.UTF_8)
            + "&app_challenge=" + s256(verifier), null);
        assertEquals(302, r.statusCode());
        Started s = new Started(null, cookieValue(r, OAuthLogin.STATE_COOKIE), query(URI.create(r.headers().firstValue("Location").orElseThrow()).getRawQuery()));
        // the provider still sees our own server-side PKCE challenge, not the app's
        assertNotEquals(s256(verifier), s.q().get("code_challenge"));
        return get(base + "/oauth2/callback/kakao?code=" + providerApproves(s) + "&state=" + s.q().get("state"), OAuthLogin.STATE_COOKIE + "=" + s.stateCookie());
    }

    static String appCode(HttpResponse<?> cb) {
        String to = cb.headers().firstValue("Location").orElseThrow();
        assertTrue(to.startsWith(APP + "?code="), to);
        return to.substring((APP + "?code=").length());
    }

    @Test void appLoginEndsAtTheDeepLinkAndNeedsTheAppsVerifier() throws Exception {
        String verifier = "app-verifier-" + "x".repeat(40);
        var cb = appLogin(verifier);
        assertEquals(302, cb.statusCode());
        assertNull(cookieValue(cb, AuthApi.COOKIE), "the app gets a code, not a browser cookie");
        String code = appCode(cb);

        // wrong verifier: refused, and the code is gone even for the real app (one try only)
        var wrong = appToken(code, "someone-else-" + "y".repeat(40));
        assertEquals(400, wrong.statusCode());
        assertTrue(wrong.body().contains("invalid_grant"));
        assertEquals(400, appToken(code, verifier).statusCode());

        String code2 = appCode(appLogin(verifier));
        var ok = appToken(code2, verifier);
        assertEquals(200, ok.statusCode(), ok.body());
        assertTrue(ok.body().contains("\"access_token\"") && ok.body().contains("\"refresh_token\""), ok.body());
        assertTrue(ok.headers().firstValue("Cache-Control").orElse("").contains("no-store"));
        assertTrue(ok.headers().allValues("Set-Cookie").isEmpty());
        assertEquals(400, appToken(code2, verifier).statusCode(), "replay");

        // then the existing refresh with the token in the JSON body
        String rt = tools.jackson.databind.json.JsonMapper.builder().build().readTree(ok.body()).path("refresh_token").asText();
        var refresh = client.send(HttpRequest.newBuilder(URI.create(base + "/token/refresh")).header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString("{\"refresh_token\":\"" + rt + "\"}")).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(200, refresh.statusCode());
        assertTrue(refresh.body().contains("\"refresh_token\""));

        // same Kakao account as the web login: same owner, and no codes left behind
        var db = app.getBean(JdbcTemplate.class);
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE provider='kakao' AND provider_subject=?", Integer.class, MEMBER));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.app_login_code", Integer.class));
    }

    @Test void appStartAcceptsOnlyTheConfiguredDeepLinkAndAnS256Challenge() throws Exception {
        String good = s256("v".repeat(43));
        for (String q : Arrays.asList("app_redirect=https%3A%2F%2Fevil.example%2F&app_challenge=" + good,
                "app_redirect=cooking-record%3A%2F%2Fevil&app_challenge=" + good,
                "app_redirect=cooking-record%3A%2F%2Fauth%3Fx%3D1&app_challenge=" + good,
                "app_redirect=cooking-record%3A%2F%2Fauth",
                "app_redirect=cooking-record%3A%2F%2Fauth&app_challenge=short",
                "app_challenge=" + good))
            assertEquals(400, get(base + "/oauth2/authorization/kakao?" + q, null).statusCode(), q);
        assertFalse(AppLogin.isVerifier("short"));
        assertFalse(AppLogin.isVerifier("a".repeat(42) + " "));
        assertTrue(AppLogin.isVerifier("a-._~" + "Z9".repeat(20)));
    }

    @Test void appFailuresGoBackToTheAppAndExpiredCodesAreRefused() throws Exception {
        String verifier = "w".repeat(50);
        var r = get(base + "/oauth2/authorization/kakao?app_redirect=" + java.net.URLEncoder.encode(APP, StandardCharsets.UTF_8) + "&app_challenge=" + s256(verifier), null);
        String state = query(URI.create(r.headers().firstValue("Location").orElseThrow()).getRawQuery()).get("state");
        issuedCodes.put("tampered-app", "not-the-challenge");
        var cb = get(base + "/oauth2/callback/kakao?code=tampered-app&state=" + state, OAuthLogin.STATE_COOKIE + "=" + cookieValue(r, OAuthLogin.STATE_COOKIE));
        assertEquals(APP + "?error=login_failed", cb.headers().firstValue("Location").orElseThrow());

        var db = app.getBean(JdbcTemplate.class);
        db.update("INSERT INTO auth_service.app_login_code VALUES (?, ?, ?, ?)", OAuthLogin.sha256("old-code"), java.util.UUID.randomUUID(), s256(verifier),
            java.sql.Timestamp.from(java.time.Instant.now().minusSeconds(1)));
        assertEquals(400, appToken("old-code", verifier).statusCode());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.app_login_code WHERE code_hash = ?", Integer.class, OAuthLogin.sha256("old-code")));
    }

    @Test void returnToStaysInsideTheAppAndUnknownProvidersAre404() throws Exception {
        for (String bad : Arrays.asList("https://evil.example/", "//evil.example/app/", "/app/../admin", "/admin/", "/app/\\evil"))
            assertEquals("/app/", OAuthLogin.safeReturn(bad), bad);
        assertEquals("/app/record?x=1", OAuthLogin.safeReturn("/app/record?x=1"));
        assertEquals(404, get(base + "/oauth2/authorization/apple", null).statusCode());
    }
}
