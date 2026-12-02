package com.robotable.auth;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPairGenerator;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Real HTTP + Flyway migration + disposable PostgreSQL 16 + a throwaway RSA key in a temp folder.
 * Issued tokens are checked with Spring Security's Nimbus decoder fed from our own JWKS URL — the same kind of
 * checker request-service uses — not with the code that signed them. No provider or model calls.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class AuthServiceIntegrationTest {
    static final String ISS = "https://k15e109.p.ssafy.io/api/auth";
    Path keysDir;
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    Sessions sessions;
    JwtDecoder decoder;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body, HttpResponse<byte[]> raw) {}

    static Path newKey(Path dir, String name, int bits) throws Exception {
        var gen = KeyPairGenerator.getInstance("RSA");
        gen.initialize(bits);
        String b64 = Base64.getMimeEncoder(64, "\n".getBytes()).encodeToString(gen.generateKeyPair().getPrivate().getEncoded());
        Path p = dir.resolve(name);
        Files.writeString(p, "-----BEGIN PRIVATE KEY-----\n" + b64 + "\n-----END PRIVATE KEY-----\n");
        return p;
    }

    @BeforeAll void start() throws Exception {
        keysDir = Files.createTempDirectory("auth-keys");
        Path key = newKey(keysDir, "current.pem", 2048);
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE auth_service_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/auth_service_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--auth.signing-key-file=" + key);
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/auth";
        sessions = app.getBean(Sessions.class);
        decoder = NimbusJwtDecoder.withJwkSetUri(base + "/.well-known/jwks.json").build();
    }
    @AfterAll void stop() throws Exception {
        if (app != null) app.close();
        if (pg != null) pg.close();
        if (keysDir != null) try (var files = Files.walk(keysDir)) { files.sorted(java.util.Comparator.reverseOrder()).forEach(f -> f.toFile().delete()); }
    }

    Reply post(String path, Object body, String cookie) throws Exception {
        return send("POST", path, body, cookie);
    }

    Reply send(String method, String path, Object body, String cookie) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (cookie != null) b.header("Cookie", AuthApi.COOKIE + "=" + cookie);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null, r);
    }

    @Test void ownerDeletionRemovesLegacyLocalAccountOnlyForThatOwner() {
        var own = sessions.login("kakao", "legacy-" + UUID.randomUUID());
        var other = sessions.login("kakao", "legacy-" + UUID.randomUUID());
        var db = app.getBean(JdbcTemplate.class);
        db.update("INSERT INTO auth_service.local_account(email,password_hash,owner_id) VALUES (?,?,?)", UUID.randomUUID() + "@example.invalid", "legacy-hash", own.ownerId());
        db.update("INSERT INTO auth_service.local_account(email,password_hash,owner_id) VALUES (?,?,?)", UUID.randomUUID() + "@example.invalid", "legacy-hash", other.ownerId());
        sessions.deleteOwner(own.refreshToken());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.local_account WHERE owner_id=?", Integer.class, own.ownerId()));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.local_account WHERE owner_id=?", Integer.class, other.ownerId()));
    }

    @Test void emailSignupIsClosedWithoutSender() throws Exception {
        assertEquals(503, post("/email/signup", Map.of("email", "test@example.invalid", "password", "test-password-123"), null).code());
    }

    @Test @Order(1) void jwksPublishesOnlyThePublicKey() throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/.well-known/jwks.json")).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(200, r.statusCode());
        JsonNode k = json.readTree(r.body()).get("keys").get(0);
        assertEquals("RSA", k.get("kty").asText());
        assertEquals("RS256", k.get("alg").asText());
        assertEquals("sig", k.get("use").asText());
        assertFalse(k.get("kid").asText().isBlank());
        for (String priv : List.of("d", "p", "q", "dp", "dq", "qi")) assertFalse(k.has(priv), "private member " + priv + " leaked");
    }

    @Test @Order(2) void accessTokenFollowsTheContract() {
        Sessions.Tokens t = sessions.login("kakao", "1234567890");
        Jwt jwt = decoder.decode(t.access().value());   // signature against our JWKS, expiry
        assertEquals("RS256", jwt.getHeaders().get("alg"));
        assertNotNull(jwt.getHeaders().get("kid"));
        assertEquals(ISS, jwt.getClaimAsString("iss"));
        assertEquals(List.of("robotable-request", "robotable-app"), jwt.getAudience());
        assertEquals(t.ownerId().toString(), jwt.getSubject());
        UUID.fromString(jwt.getSubject());              // sub is our UUID, not the provider id
        assertNotEquals("1234567890", jwt.getSubject());
        assertEquals(List.of("CUSTOMER"), jwt.getClaimAsStringList("roles"));
        assertEquals(Duration.ofHours(1), Duration.between(jwt.getIssuedAt(), jwt.getExpiresAt()));
        assertNotNull(jwt.getId());
        assertNull(jwt.getClaims().get("email"));
        assertNull(jwt.getClaims().get("name"));
    }

    @Test @Order(2) void onlyListedOwnersGetAdmin() {
        UUID admin = UUID.randomUUID(), other = UUID.randomUUID();
        var issuer = new TokenIssuer(app.getBean(SigningKeys.class), ISS, Duration.ofHours(1), java.time.Clock.systemUTC(), " " + admin + " ,");
        assertEquals(List.of("CUSTOMER", "ADMIN"), decoder.decode(issuer.issue(admin).value()).getClaimAsStringList("roles"));
        assertEquals(List.of("CUSTOMER"), decoder.decode(issuer.issue(other).value()).getClaimAsStringList("roles"));
        assertThrows(IllegalArgumentException.class,
            () -> new TokenIssuer(app.getBean(SigningKeys.class), ISS, Duration.ofHours(1), java.time.Clock.systemUTC(), "not-a-uuid"));
    }

    @Test @Order(3) void sameProviderAccountKeepsItsOwnerAndProvidersDoNotMix() {
        UUID a = sessions.login("kakao", "1234567890").ownerId();
        UUID b = sessions.login("kakao", "1234567890").ownerId();
        UUID c = sessions.login("google", "1234567890").ownerId();
        assertEquals(a, b);
        assertNotEquals(a, c);
        assertThrows(IllegalArgumentException.class, () -> sessions.login("apple", "1"));
    }

    @Test @Order(4) void refreshRotatesAndReuseEndsTheWholeLogin() throws Exception {
        Sessions.Tokens first = sessions.login("google", "g-rotate");
        Reply r1 = post("/token/refresh", Map.of("refresh_token", first.refreshToken()), null);
        assertEquals(200, r1.code());
        String second = r1.body().get("refresh_token").asText();
        assertNotEquals(first.refreshToken(), second);
        assertEquals(first.ownerId().toString(), decoder.decode(r1.body().get("access_token").asText()).getSubject());
        assertTrue(r1.raw().headers().firstValue("Cache-Control").orElse("").contains("no-store"));

        // the retired token comes back: someone else holds a copy, so both copies stop working
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", first.refreshToken()), null).code());
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", second), null).code());
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", "not-a-token"), null).code());
        assertEquals(401, post("/token/refresh", null, null).code());
    }

    @Test @Order(5) void webKeepsTheRefreshTokenInAStrictHttpOnlyCookie() throws Exception {
        Sessions.Tokens t = sessions.login("kakao", "k-web");
        Reply r = post("/token/refresh", null, t.refreshToken());
        assertEquals(200, r.code());
        assertNull(r.body().get("refresh_token"), "web responses must not expose the refresh token to scripts");
        String setCookie = r.raw().headers().firstValue("Set-Cookie").orElseThrow();
        for (String attr : List.of("HttpOnly", "Secure", "SameSite=Strict", "Path=/api/auth")) assertTrue(setCookie.contains(attr), setCookie);
        String next = setCookie.substring(setCookie.indexOf('=') + 1, setCookie.indexOf(';'));
        assertEquals(200, post("/token/refresh", null, next).code());
    }

    @Test @Order(6) void logoutEndsTheLogin() throws Exception {
        Sessions.Tokens t = sessions.login("kakao", "k-logout");
        Reply out = post("/logout", Map.of("refresh_token", t.refreshToken()), null);
        assertEquals(204, out.code());
        assertTrue(out.raw().headers().firstValue("Set-Cookie").orElse("").contains("Max-Age=0"));
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", t.refreshToken()), null).code());
        assertEquals(204, post("/logout", Map.of("refresh_token", t.refreshToken()), null).code());   // idempotent
    }

    @Test @Order(7) void storesNoRawRefreshTokens() {
        Sessions.Tokens t = sessions.login("google", "g-store");
        var db = app.getBean(JdbcTemplate.class);
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.refresh_token WHERE encode(token_hash, 'escape') LIKE ?", Integer.class, "%" + t.refreshToken() + "%"));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.refresh_token WHERE token_hash = ?", Integer.class, Sessions.hash(t.refreshToken())));
    }

    @Test @Order(8) void keyRotationPublishesBothKeysAndRejectsWeakOrRepeatedKeys() throws Exception {
        Path cur = newKey(keysDir, "rot-current.pem", 2048), prev = newKey(keysDir, "rot-prev.pem", 2048);
        var both = new SigningKeys(cur, prev.toString());
        assertEquals(2, ((List<?>) both.jwks().get("keys")).size());
        assertThrows(IllegalStateException.class, () -> new SigningKeys(cur, cur.toString()));
        assertThrows(IllegalArgumentException.class, () -> new SigningKeys(newKey(keysDir, "weak.pem", 1024), ""));
    }

    @Test @Order(9) void healthSaysOkWithoutDetails() throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/healthz")).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(200, r.statusCode());
        JsonNode h = json.readTree(r.body());
        assertEquals("ok", h.get("status").asText());
        assertEquals(java.util.Set.of("status", "database", "signing_key"), new java.util.HashSet<>(h.propertyNames()));
        assertTrue(r.headers().firstValue("Cache-Control").orElse("").contains("no-store"));
    }

    @Test @Order(10) void cleanupRemovesOnlyFinishedAttemptsAndLongExpiredTokens() {
        var db = app.getBean(JdbcTemplate.class);
        java.sql.Timestamp hourAgo = java.sql.Timestamp.from(java.time.Instant.now().minus(Duration.ofHours(1)));
        java.sql.Timestamp twoDaysAgo = java.sql.Timestamp.from(java.time.Instant.now().minus(Duration.ofDays(2)));
        db.update("DELETE FROM auth_service.oauth_attempt");
        db.update("INSERT INTO auth_service.oauth_attempt VALUES (?, 'kakao', 'v', '/app/', ?)", Sessions.hash("old-state"), hourAgo);
        db.update("INSERT INTO auth_service.oauth_attempt VALUES (?, 'kakao', 'v', '/app/', ?)", Sessions.hash("live-state"), java.sql.Timestamp.from(java.time.Instant.now().plus(Duration.ofMinutes(5))));
        UUID owner = UUID.randomUUID(), family = UUID.randomUUID();
        db.update("INSERT INTO auth_service.refresh_token (token_hash, family_id, owner_id, issued_at, expires_at) VALUES (?, ?, ?, ?, ?)", Sessions.hash("long-expired"), family, owner, twoDaysAgo, twoDaysAgo);
        db.update("INSERT INTO auth_service.refresh_token (token_hash, family_id, owner_id, issued_at, expires_at) VALUES (?, ?, ?, ?, ?)", Sessions.hash("just-expired"), family, owner, twoDaysAgo, hourAgo);
        Sessions.Tokens live = sessions.login("kakao", "k-cleanup");
        String challenge = "c".repeat(43);
        db.update("INSERT INTO auth_service.app_login_code VALUES (?, ?, ?, ?)", Sessions.hash("old-app-code"), owner, challenge, hourAgo);
        db.update("INSERT INTO auth_service.app_login_code VALUES (?, ?, ?, ?)", Sessions.hash("live-app-code"), owner, challenge,
            java.sql.Timestamp.from(java.time.Instant.now().plus(Duration.ofSeconds(30))));

        int[] removed = app.getBean(Housekeeping.class).cleanup();
        assertArrayEquals(new int[] {1, 1, 1}, removed);
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.app_login_code", Integer.class));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.oauth_attempt", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.refresh_token WHERE token_hash = ?", Integer.class, Sessions.hash("long-expired")));
        // inside the one-day grace the row stays, so a stolen copy is still recognised instead of looking unknown
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.refresh_token WHERE token_hash = ?", Integer.class, Sessions.hash("just-expired")));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.refresh_token WHERE token_hash = ?", Integer.class, Sessions.hash(live.refreshToken())));
    }

    // S15P31E109-364: "delete my account" on the login side removes every link and session of that owner, nobody else's
    @Test @Order(11) void deleteMeRemovesEveryLinkAndSessionOfThatOwnerOnly() throws Exception {
        var db = app.getBean(JdbcTemplate.class);
        Sessions.Tokens phone = sessions.login("kakao", "k-delete");
        Sessions.Tokens laptop = sessions.loginOwner(phone.ownerId());                     // a second login (family)
        UUID owner = phone.ownerId();
        db.update("INSERT INTO auth_service.owner_link (provider, provider_subject, owner_id) VALUES ('google', 'g-delete', ?)", owner);
        db.update("INSERT INTO auth_service.app_login_code VALUES (?, ?, ?, ?)", Sessions.hash("delete-app-code"), owner, "c".repeat(43),
            java.sql.Timestamp.from(java.time.Instant.now().plus(Duration.ofSeconds(30))));
        Sessions.Tokens bystander = sessions.login("kakao", "k-bystander");

        // a token that cannot refresh cannot delete, and nothing is removed
        assertEquals(401, send("DELETE", "/me", Map.of("refresh_token", "not-a-token"), null).code());
        assertEquals(401, send("DELETE", "/me", null, null).code());
        assertEquals(2, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE owner_id = ?", Integer.class, owner));

        Reply r = send("DELETE", "/me", Map.of("refresh_token", phone.refreshToken()), null);
        assertEquals(204, r.code());
        assertTrue(r.raw().headers().firstValue("Set-Cookie").orElse("").contains("Max-Age=0"));
        assertTrue(r.raw().headers().firstValue("Cache-Control").orElse("").contains("no-store"));
        for (String table : List.of("owner_link", "refresh_token", "app_login_code"))
            assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service." + table + " WHERE owner_id = ?", Integer.class, owner), table);
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", laptop.refreshToken()), null).code());   // the other login too
        assertEquals(401, send("DELETE", "/me", Map.of("refresh_token", phone.refreshToken()), null).code());      // second time: gone

        assertEquals(200, post("/token/refresh", Map.of("refresh_token", bystander.refreshToken()), null).code());
        assertNotEquals(owner, sessions.login("kakao", "k-delete").ownerId());   // logging in again is a new, empty owner
    }

    @Test @Order(12) void deleteMeOnTheWebUsesTheCookieAndARetiredTokenCannotDelete() throws Exception {
        var db = app.getBean(JdbcTemplate.class);
        Sessions.Tokens t = sessions.login("google", "g-web-delete");
        Reply rotated = post("/token/refresh", Map.of("refresh_token", t.refreshToken()), null);
        String next = rotated.body().get("refresh_token").asText();
        // the retired token is treated like reuse in refresh: 401 and that login ends, but the account stays
        assertEquals(401, send("DELETE", "/me", Map.of("refresh_token", t.refreshToken()), null).code());
        assertEquals(1, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE owner_id = ?", Integer.class, t.ownerId()));
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", next), null).code());

        Sessions.Tokens web = sessions.login("google", "g-web-delete");
        assertEquals(204, send("DELETE", "/me", null, web.refreshToken()).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM auth_service.owner_link WHERE owner_id = ?", Integer.class, web.ownerId()));
    }
}
