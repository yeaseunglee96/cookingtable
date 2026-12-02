package com.robotable.service;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.URI;
import java.net.URLDecoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.time.Duration;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

import static org.junit.jupiter.api.Assertions.*;

/**
 * End-to-end check of the prod-jwt profile against the real login service (S15P31E109-284, services/auth-service).
 *
 * The login service runs as its own process from its packaged jar, so its code is used exactly as built and never
 * copied here. Tokens come from its real Kakao login flow (a loopback fake Kakao stands in for kauth/kapi) and its
 * /token/refresh; request-service reads its JWKS over HTTP like the deployment does. Keys are throwaway PKCS#8 files
 * in a temp folder and the databases are a disposable PostgreSQL 16.
 *
 * Opt-in: skipped unless -Dauth.service.jar points at a built auth-service jar (scripts/auth_service_e2e.sh does this),
 * so the ordinary test run does not depend on another service's build.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class AuthServiceEndToEndTest {
    static final String ISS = "https://k15e109.p.ssafy.io/api/auth";
    static final String CLIENT_ID = "fake-kakao-client", CLIENT_SECRET = "fake-kakao-secret";
    final HttpClient client = HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NEVER).build();
    final Map<String, String[]> codes = new ConcurrentHashMap<>();   // code -> {kakao account id, PKCE challenge}
    Path jar, dir, authLog;
    EmbeddedPostgres pg;
    HttpServer kakao;
    Process auth;
    int authPort;
    ConfigurableApplicationContext app;
    String base, authBase;
    KeyPair key1, key2;
    String aliceRefresh, aliceToken, aliceOwner, aliceRequest;

    @BeforeAll void start() throws Exception {
        String jarProperty = System.getProperty("auth.service.jar", "");
        Assumptions.assumeTrue(!jarProperty.isBlank(), "set -Dauth.service.jar (see scripts/auth_service_e2e.sh)");
        jar = Path.of(jarProperty).toAbsolutePath();
        assertTrue(Files.isRegularFile(jar), "auth-service jar not found: " + jar);
        dir = Files.createTempDirectory("robotable-task292-");
        key1 = rsa();
        key2 = rsa();
        pem(key1, dir.resolve("key1.pem"));
        pem(key2, dir.resolve("key2.pem"));
        authLog = dir.resolve("auth-service.log");

        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE robotable_auth_task292");
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE robotable_service_task292");
        kakao = fakeKakao();
        try (ServerSocket s = new ServerSocket(0, 0, InetAddress.getLoopbackAddress())) { authPort = s.getLocalPort(); }
        authBase = "http://127.0.0.1:" + authPort;
        startAuth(dir.resolve("key1.pem"), null);

        // the same JWKS path the login service publishes and its deploy notes give to other services
        app = new SpringApplicationBuilder(Application.class).profiles("prod-jwt").run(
            "--server.port=0", "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/robotable_service_task292",
            "--spring.datasource.username=postgres", "--spring.datasource.password=",
            "--service.artifact-root=" + Files.createDirectories(dir.resolve("artifacts")), "--spring.main.banner-mode=off",
            "--service.auth.jwks-uri=" + authBase + "/api/auth/.well-known/jwks.json", "--service.auth.issuer=" + ISS,
            "--service.resumable.disk-reserve-bytes=0");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port");
    }

    @AfterAll void stop() throws Exception {
        if (app != null) app.close();
        stopAuth();
        if (kakao != null) kakao.stop(0);
        if (pg != null) pg.close();
        if (dir != null) try (var files = Files.walk(dir)) {
            files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
        }
    }

    // ---- login service process ----------------------------------------------------------------------------------

    void startAuth(Path current, Path previous) throws Exception {
        List<String> cmd = new ArrayList<>(List.of(Path.of(System.getProperty("java.home"), "bin", "java").toString(), "-jar", jar.toString(),
            "--server.port=" + authPort, "--spring.main.banner-mode=off",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/robotable_auth_task292",
            "--spring.datasource.username=postgres", "--spring.datasource.password=",
            "--auth.issuer=" + ISS, "--auth.public-base-url=" + "http://127.0.0.1:" + authPort,
            "--auth.signing-key-file=" + current, "--auth.previous-key-file=" + (previous == null ? "" : previous),
            "--auth.provider.kakao.client-id=" + CLIENT_ID, "--auth.provider.kakao.client-secret=" + CLIENT_SECRET,
            "--auth.provider.kakao.authorize-uri=" + kakaoBase() + "/oauth/authorize",
            "--auth.provider.kakao.token-uri=" + kakaoBase() + "/oauth/token",
            "--auth.provider.kakao.userinfo-uri=" + kakaoBase() + "/v2/user/me"));
        auth = new ProcessBuilder(cmd).redirectErrorStream(true).redirectOutput(ProcessBuilder.Redirect.appendTo(authLog.toFile())).start();
        Instant deadline = Instant.now().plusSeconds(90);
        while (Instant.now().isBefore(deadline)) {
            assertTrue(auth.isAlive(), () -> "auth-service exited:\n" + tail());
            try {
                if (get(authBase + "/api/auth/.well-known/jwks.json").statusCode() == 200) return;
            } catch (IOException notYet) { /* still starting */ }
            Thread.sleep(300);
        }
        fail("auth-service did not start in 90 s:\n" + tail());
    }

    void stopAuth() throws Exception {
        if (auth == null) return;
        auth.destroy();
        if (!auth.waitFor(20, java.util.concurrent.TimeUnit.SECONDS)) auth.destroyForcibly().waitFor();
        auth = null;
    }

    String tail() {
        try {
            List<String> lines = Files.readAllLines(authLog);
            return String.join("\n", lines.subList(Math.max(0, lines.size() - 40), lines.size()));
        } catch (IOException e) { return "(no log)"; }
    }

    // ---- fake Kakao: checks client id/secret, redirect URI and PKCE like the real one, then names an account --------

    String kakaoBase() { return "http://127.0.0.1:" + kakao.getAddress().getPort(); }

    HttpServer fakeKakao() throws IOException {
        HttpServer s = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        s.createContext("/oauth/token", x -> {
            Map<String, String> f = form(new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String[] c = codes.remove(f.getOrDefault("code", ""));
            boolean ok = c != null && CLIENT_ID.equals(f.get("client_id")) && CLIENT_SECRET.equals(f.get("client_secret"))
                && (authBase + "/api/auth/oauth2/callback/kakao").equals(f.get("redirect_uri"))
                && c[1].equals(s256(f.getOrDefault("code_verifier", "")));
            reply(x, ok ? 200 : 400, ok ? "{\"access_token\":\"kakao-at-" + c[0] + "\",\"token_type\":\"bearer\"}" : "{\"error\":\"invalid_grant\"}");
        });
        s.createContext("/v2/user/me", x -> {
            String h = String.valueOf(x.getRequestHeaders().getFirst("Authorization"));
            reply(x, h.startsWith("Bearer kakao-at-") ? 200 : 401, "{\"id\":" + h.substring(h.lastIndexOf('-') + 1) + "}");
        });
        s.start();
        return s;
    }

    static void reply(HttpExchange x, int status, String body) throws IOException {
        byte[] b = body.getBytes(StandardCharsets.UTF_8);
        x.getResponseHeaders().add("Content-Type", "application/json");
        x.sendResponseHeaders(status, b.length);
        x.getResponseBody().write(b);
        x.close();
    }

    /** Browser side of a Kakao login: start → (Kakao consent) → callback; returns the refresh cookie value. */
    String kakaoLogin(long kakaoAccount) throws Exception {
        HttpResponse<String> start = get(authBase + "/api/auth/oauth2/authorization/kakao?return_to=/app/requests");
        assertEquals(302, start.statusCode());
        Map<String, String> q = form(URI.create(start.headers().firstValue("Location").orElseThrow()).getRawQuery());
        String code = UUID.randomUUID().toString();
        codes.put(code, new String[]{Long.toString(kakaoAccount), q.get("code_challenge")});
        HttpResponse<String> back = client.send(HttpRequest.newBuilder(URI.create(authBase + "/api/auth/oauth2/callback/kakao?code=" + code + "&state=" + q.get("state")))
            .header("Cookie", "robotable_oauth=" + cookie(start, "robotable_oauth")).GET().build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(302, back.statusCode());
        assertEquals("/app/requests", back.headers().firstValue("Location").orElseThrow());
        return cookie(back, "robotable_rt");
    }

    /** The web app's call: refresh cookie in, access token out plus the rotated cookie. */
    String[] refresh(String refreshCookie) throws Exception {
        HttpResponse<String> r = client.send(HttpRequest.newBuilder(URI.create(authBase + "/api/auth/token/refresh"))
            .header("Cookie", "robotable_rt=" + refreshCookie).POST(HttpRequest.BodyPublishers.noBody()).build(), HttpResponse.BodyHandlers.ofString());
        if (r.statusCode() != 200) return new String[]{null, null, Integer.toString(r.statusCode())};
        var m = Pattern.compile("\"access_token\"\\s*:\\s*\"([^\"]+)\"").matcher(r.body());
        assertTrue(m.find(), "no access_token in refresh response");
        return new String[]{m.group(1), cookie(r, "robotable_rt"), "200"};
    }

    static String cookie(HttpResponse<?> r, String name) {
        for (String h : r.headers().allValues("Set-Cookie"))
            if (h.startsWith(name + "=")) return h.substring(name.length() + 1, h.indexOf(';'));
        throw new AssertionError("no " + name + " cookie");
    }

    // ---- request-service side ----------------------------------------------------------------------------------

    HttpResponse<String> get(String url) throws Exception {
        return client.send(HttpRequest.newBuilder(URI.create(url)).GET().build(), HttpResponse.BodyHandlers.ofString());
    }

    int call(String token, String method, String path) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Idempotency-Key", UUID.randomUUID().toString());
        if (token != null) b.header("Authorization", "Bearer " + token);
        return client.send(b.method(method, HttpRequest.BodyPublishers.noBody()).build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    String create(String token) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/api/v1/requests")).header("Content-Type", "application/json")
            .header("Idempotency-Key", UUID.randomUUID().toString()).header("Authorization", "Bearer " + token)
            .POST(HttpRequest.BodyPublishers.ofString("{\"input_ref\":\"fixture:sample-v1\"}")).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(201, r.statusCode(), r.body());
        var m = Pattern.compile("\"request_id\"\\s*:\\s*\"([0-9a-f-]{36})\"").matcher(r.body());
        assertTrue(m.find(), r.body());
        return m.group(1);
    }

    // S15P31E109-562: the app sends consented videos with this same login token, in numbered pieces (MEDIA_API.md)
    HttpResponse<String> send(String token, String method, String path, String contentType, byte[] body, String... headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", contentType);
        if (token != null) b.header("Authorization", "Bearer " + token);
        for (int i = 0; i + 1 < headers.length; i += 2) b.header(headers[i], headers[i + 1]);
        return client.send(b.method(method, HttpRequest.BodyPublishers.ofByteArray(body)).build(), HttpResponse.BodyHandlers.ofString());
    }

    String ownerOf(String requestId) {
        return new JdbcTemplate(app.getBean(javax.sql.DataSource.class))
            .queryForObject("SELECT owner_id FROM robotable_service.request WHERE id=?::uuid", String.class, requestId);
    }

    // ---- checks, in the order a deployment meets them ----------------------------------------------------------

    @Test @Order(1) void loginTokenFollowsTheContractAndOpensTheApi() throws Exception {
        aliceRefresh = kakaoLogin(4_100_000_001L);
        String[] t = refresh(aliceRefresh);
        aliceToken = t[0];
        aliceRefresh = t[1];
        SignedJWT jwt = SignedJWT.parse(aliceToken);
        JWTClaimsSet c = jwt.getJWTClaimsSet();
        assertEquals(JWSAlgorithm.RS256, jwt.getHeader().getAlgorithm());
        assertEquals(JOSEObjectType.JWT, jwt.getHeader().getType());
        assertEquals(kid(key1), jwt.getHeader().getKeyID(), "kid must name the key in the login service's JWKS");
        assertFalse(jwt.getHeader().getKeyID().startsWith(ProdJwtSecurity.LOCAL_TEST_KID_PREFIX));
        assertEquals(ISS, c.getIssuer());
        assertEquals(List.of("robotable-request", "robotable-app"), c.getAudience());
        assertEquals(List.of("CUSTOMER"), c.getStringListClaim("roles"));
        assertTrue(ProdJwtSecurity.isUuid(c.getSubject()), c.getSubject());
        assertEquals(3600, (c.getExpirationTime().getTime() - c.getIssueTime().getTime()) / 1000);
        assertNotNull(c.getJWTID());
        aliceOwner = c.getSubject();

        aliceRequest = create(aliceToken);
        assertEquals(200, call(aliceToken, "GET", "/api/v1/requests/" + aliceRequest));
        assertEquals(aliceOwner, ownerOf(aliceRequest), "sub must be stored as owner_id");

        // uploads: the real login service's token (aud has robotable-request) creates a session and stores a piece; the owner is its sub
        byte[] piece = "one numbered piece; only the transport and the owner matter here".getBytes(StandardCharsets.UTF_8);
        String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(piece));
        String create = "{\"size_bytes\":" + piece.length + ",\"sha256\":\"" + sha + "\"}";
        assertEquals(401, send(null, "POST", "/api/v1/uploads", "application/json", create.getBytes(StandardCharsets.UTF_8)).statusCode(), "no token");
        var session = send(aliceToken, "POST", "/api/v1/uploads", "application/json", create.getBytes(StandardCharsets.UTF_8));
        assertEquals(201, session.statusCode(), session.body());
        var id = Pattern.compile("\"upload_id\"\\s*:\\s*\"([0-9a-f-]{36})\"").matcher(session.body());
        assertTrue(id.find(), session.body());
        String upload = id.group(1);
        assertEquals(201, send(aliceToken, "PUT", "/api/v1/uploads/" + upload + "/parts/0", "application/octet-stream", piece, "X-Part-Sha256", sha).statusCode());
        assertEquals(aliceOwner, new JdbcTemplate(app.getBean(javax.sql.DataSource.class))
            .queryForObject("SELECT owner_id FROM robotable_service.upload_session WHERE id=?::uuid", String.class, upload), "the upload belongs to the token's sub");
    }

    @Test @Order(2) void ownersStayApartAndTheSameKakaoAccountKeepsItsOwner() throws Exception {
        String bob = refresh(kakaoLogin(4_100_000_002L))[0];
        String bobOwner = SignedJWT.parse(bob).getJWTClaimsSet().getSubject();
        assertNotEquals(aliceOwner, bobOwner);
        assertEquals(404, call(bob, "GET", "/api/v1/requests/" + aliceRequest));
        assertEquals(404, call(bob, "POST", "/api/v1/requests/" + aliceRequest + "/cancel"));
        String bobRequest = create(bob);
        assertEquals(bobOwner, ownerOf(bobRequest));
        assertEquals(404, call(aliceToken, "GET", "/api/v1/requests/" + bobRequest));

        String aliceAgain = refresh(kakaoLogin(4_100_000_001L))[0];
        assertEquals(aliceOwner, SignedJWT.parse(aliceAgain).getJWTClaimsSet().getSubject(), "same Kakao account, same owner");
        assertEquals(200, call(aliceAgain, "GET", "/api/v1/requests/" + aliceRequest));
    }

    @Test @Order(3) void badTokensGet401() throws Exception {
        RSAKey signer = signer(key1);
        Instant now = Instant.now();
        String path = "/api/v1/requests/" + aliceRequest;
        Map<String, String> bad = new LinkedHashMap<>();
        bad.put("missing", null);
        // same key and kid as the login service, so only the named claim is wrong
        bad.put("expired", sign(signer, claims().issueTime(Date.from(now.minusSeconds(3720))).expirationTime(Date.from(now.minusSeconds(120))).build()));
        bad.put("other_issuer", sign(signer, claims().issuer("https://k15e109.p.ssafy.io/api/other").build()));
        bad.put("no_audience", sign(signer, claims().audience((List<String>) null).build()));
        bad.put("app_audience_only", sign(signer, claims().audience("robotable-app").build()));
        String[] parts = aliceToken.split("\\.");
        bad.put("tampered_signature", parts[0] + "." + parts[1] + "." + flip(parts[2]));
        bad.put("tampered_payload", parts[0] + "." + payloadWithSub(parts[1], UUID.randomUUID().toString()) + "." + parts[2]);
        for (var e : bad.entrySet()) assertEquals(401, call(e.getValue(), "GET", path), e.getKey());
        assertEquals(200, call(aliceToken, "GET", path), "the untouched token still works");
    }

    @Test @Order(4) void tokensWithoutCustomerGet403() throws Exception {
        RSAKey signer = signer(key1);
        String path = "/api/v1/requests/" + aliceRequest;
        assertEquals(403, call(sign(signer, claims().claim("roles", List.of()).build()), "GET", path));
        assertEquals(403, call(sign(signer, claims().claim("roles", List.of("WORKER")).build()), "GET", path));
        assertEquals(403, call(sign(signer, claims().claim("roles", null).build()), "GET", path));
    }

    @Test @Order(5) void refreshGivesANewTokenThatStillWorks() throws Exception {
        String[] t = refresh(aliceRefresh);
        JWTClaimsSet before = SignedJWT.parse(aliceToken).getJWTClaimsSet(), after = SignedJWT.parse(t[0]).getJWTClaimsSet();
        assertNotEquals(before.getJWTID(), after.getJWTID());
        assertEquals(aliceOwner, after.getSubject());
        assertEquals(200, call(t[0], "GET", "/api/v1/requests/" + aliceRequest));
        // the used refresh token is retired; a replay ends the whole login at the login service
        assertEquals("401", refresh(aliceRefresh)[2]);
        assertEquals("401", refresh(t[1])[2]);
        // access tokens are not revoked by that: request-service checks signatures only, so this one lives until exp
        assertEquals(200, call(t[0], "GET", "/api/v1/requests/" + aliceRequest));
    }

    @Test @Order(6) void keyRotationIsPickedUpFromTheJwksWithoutRestartingRequestService() throws Exception {
        String oldToken = refresh(kakaoLogin(4_100_000_001L))[0];
        String refreshCookie = kakaoLogin(4_100_000_001L);
        stopAuth();
        startAuth(dir.resolve("key2.pem"), dir.resolve("key1.pem"));   // deploy notes: new key, previous key kept

        String[] t = refresh(refreshCookie);   // refresh tokens live in the database, so they survive the restart
        SignedJWT rotated = SignedJWT.parse(t[0]);
        assertEquals(kid(key2), rotated.getHeader().getKeyID());
        assertNotEquals(kid(key1), kid(key2));
        assertEquals(aliceOwner, rotated.getJWTClaimsSet().getSubject());
        // request-service has only the old key cached; an unknown kid makes it fetch the JWKS again
        assertEquals(200, call(t[0], "GET", "/api/v1/requests/" + aliceRequest));
        assertEquals(200, call(oldToken, "GET", "/api/v1/requests/" + aliceRequest), "old key stays valid while it is published");
    }

    // ---- helpers ----------------------------------------------------------------------------------------------

    JWTClaimsSet.Builder claims() {
        Instant now = Instant.now();
        return new JWTClaimsSet.Builder().issuer(ISS).audience(List.of("robotable-request", "robotable-app")).subject(aliceOwner)
            .claim("roles", List.of("CUSTOMER")).issueTime(Date.from(now)).expirationTime(Date.from(now.plusSeconds(3600)))
            .jwtID(UUID.randomUUID().toString());
    }

    static String sign(RSAKey k, JWTClaimsSet c) throws Exception {
        SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(k.getKeyID()).type(JOSEObjectType.JWT).build(), c);
        jwt.sign(new RSASSASigner(k));
        return jwt.serialize();
    }

    /** The login service's signing key with the kid it publishes, read back from its own JWKS. */
    RSAKey signer(KeyPair k) throws Exception {
        return new RSAKey.Builder((RSAPublicKey) k.getPublic()).privateKey((RSAPrivateKey) k.getPrivate()).keyID(kid(k)).build();
    }

    String kid(KeyPair k) throws Exception {
        JWKSet published = JWKSet.parse(get(authBase + "/api/auth/.well-known/jwks.json").body());
        java.math.BigInteger n = ((RSAPublicKey) k.getPublic()).getModulus();
        return published.getKeys().stream().map(j -> (RSAKey) j).filter(j -> j.getModulus().decodeToBigInteger().equals(n))
            .findFirst().orElseThrow(() -> new AssertionError("key not in the login service's JWKS")).getKeyID();
    }

    static String flip(String b64) {
        char last = b64.charAt(b64.length() - 2);
        return b64.substring(0, b64.length() - 2) + (last == 'A' ? 'B' : 'A') + b64.charAt(b64.length() - 1);
    }

    static String payloadWithSub(String payload, String sub) {
        String json = new String(Base64.getUrlDecoder().decode(payload), StandardCharsets.UTF_8).replaceAll("\"sub\":\"[^\"]+\"", "\"sub\":\"" + sub + "\"");
        return Base64.getUrlEncoder().withoutPadding().encodeToString(json.getBytes(StandardCharsets.UTF_8));
    }

    static KeyPair rsa() throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
        g.initialize(2048);
        return g.generateKeyPair();
    }

    /** PKCS#8 PEM, the format the login service's AUTH_SIGNING_KEY_FILE takes. */
    static void pem(KeyPair k, Path file) throws IOException {
        String body = Base64.getMimeEncoder(64, "\n".getBytes(StandardCharsets.US_ASCII)).encodeToString(k.getPrivate().getEncoded());
        Files.writeString(file, "-----BEGIN PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----\n");
    }

    static String s256(String verifier) {
        try {
            return Base64.getUrlEncoder().withoutPadding().encodeToString(MessageDigest.getInstance("SHA-256").digest(verifier.getBytes(StandardCharsets.US_ASCII)));
        } catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    static Map<String, String> form(String s) {
        Map<String, String> out = new LinkedHashMap<>();
        if (s == null || s.isBlank()) return out;
        for (String p : s.split("&")) {
            int i = p.indexOf('=');
            if (i > 0) out.put(URLDecoder.decode(p.substring(0, i), StandardCharsets.UTF_8), URLDecoder.decode(p.substring(i + 1), StandardCharsets.UTF_8));
        }
        return out;
    }
}
