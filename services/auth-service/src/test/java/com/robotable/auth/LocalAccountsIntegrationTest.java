package com.robotable.auth;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Email-and-password test accounts moved from S15P31E109-570 (S15P31E109-835). Real HTTP, Flyway and a disposable PostgreSQL 16;
 * tokens are checked with a Nimbus decoder fed from our own JWKS URL. The 570 lifecycle and race tests are kept as they were;
 * the allow-list, the off switch and the shared DB limiter are new. No provider or model calls.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class LocalAccountsIntegrationTest {
    static final String PASSWORD = "test-password-12345";
    Path keysDir;
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    JwtDecoder decoder;
    JdbcTemplate db;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        keysDir = Files.createTempDirectory("auth-local");
        Path key = AuthServiceIntegrationTest.newKey(keysDir, "current.pem", 2048);
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/postgres",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--auth.signing-key-file=" + key, "--auth.local-test-enabled=true",
            // a whole domain for the 570 tests, one exact address for the evaluator case, spaces and case on purpose
            "--auth.local-signup-allow= @example.invalid , Evaluator-1@Eval.Test ");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/auth";
        decoder = NimbusJwtDecoder.withJwkSetUri(base + "/.well-known/jwks.json").build();
        db = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception {
        if (app != null) app.close();
        if (pg != null) pg.close();
        if (keysDir != null) try (var files = Files.walk(keysDir)) { files.sorted(java.util.Comparator.reverseOrder()).forEach(f -> f.toFile().delete()); }
    }

    Reply send(String method, String path, Object body) throws Exception {
        var request = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body))).build();
        var r = client.send(request, HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    Reply post(String path, Object body) throws Exception { return send("POST", path, body); }
    String subject(Reply r) { return decoder.decode(r.body().get("access_token").asText()).getSubject(); }
    int accounts(String email) { return db.queryForObject("SELECT count(*) FROM auth_service.local_account WHERE email=?", Integer.class, email); }

    @Test void capabilitiesSayOnWhenEnabled() throws Exception {
        var r = send("GET", "/local/capabilities", null);
        assertEquals(200, r.code());
        assertTrue(r.body().get("enabled").asBoolean());
    }

    /** From 570, unchanged: signup, hashing, duplicates, login, isolation, refresh, logout and account deletion. */
    @Test void localAccountLifecycleAndIsolation() throws Exception {
        String email = "test-" + UUID.randomUUID() + "@example.invalid";
        var first = post("/local/signup", Map.of("email", "  " + email.toUpperCase(java.util.Locale.ROOT) + " ", "password", PASSWORD, "web", false));
        assertEquals(200, first.code());
        String rt = first.body().get("refresh_token").asText();
        String owner = subject(first);
        String hash = db.queryForObject("SELECT password_hash FROM auth_service.local_account WHERE email=?", String.class, email);
        assertNotEquals(PASSWORD, hash);
        assertTrue(hash.startsWith("$2"));
        assertEquals(409, post("/local/signup", Map.of("email", email, "password", PASSWORD)).code());
        assertEquals(400, post("/local/signup", Map.of("email", "bad", "password", PASSWORD)).code());
        assertEquals(401, post("/local/login", Map.of("email", email, "password", "wrong-password-123")).code());
        var second = post("/local/login", Map.of("email", email, "password", PASSWORD));
        assertEquals(owner, subject(second));
        String otherEmail = "other-" + UUID.randomUUID() + "@example.invalid";
        var other = post("/local/signup", Map.of("email", otherEmail, "password", PASSWORD));
        assertNotEquals(owner, subject(other));
        var rotated = post("/token/refresh", Map.of("refresh_token", rt));
        assertEquals(200, rotated.code());
        assertEquals(204, post("/logout", Map.of("refresh_token", rotated.body().get("refresh_token").asText())).code());
        assertEquals(401, post("/token/refresh", Map.of("refresh_token", rotated.body().get("refresh_token").asText())).code());
        assertEquals(204, send("DELETE", "/me", Map.of("refresh_token", second.body().get("refresh_token").asText())).code());
        assertEquals(0, accounts(email));
        assertEquals(401, post("/local/login", Map.of("email", email, "password", PASSWORD)).code());
        assertEquals(200, post("/local/login", Map.of("email", otherEmail, "password", PASSWORD)).code());
    }

    /** From 570, unchanged: two signups for one address at the same moment make one account. */
    @Test void concurrentLocalSignupCreatesOneAccount() throws Exception {
        String email = "race-" + UUID.randomUUID() + "@example.invalid";
        var pool = java.util.concurrent.Executors.newFixedThreadPool(2);
        try {
            var gate = new java.util.concurrent.CountDownLatch(1);
            var tasks = java.util.stream.IntStream.range(0, 2).mapToObj(i -> pool.submit(() -> { gate.await(); return post("/local/signup", Map.of("email", email, "password", PASSWORD)).code(); })).toList();
            gate.countDown();
            var codes = java.util.List.of(tasks.get(0).get(), tasks.get(1).get());
            assertTrue(codes.contains(200)); assertTrue(codes.contains(409));
            assertEquals(1, accounts(email));
        } finally { pool.shutdownNow(); }
    }

    @Test void signupTakesOnlyListedAddresses() throws Exception {
        // exact entry: matched after the same trimming and lower-casing as the address itself
        assertEquals(200, post("/local/signup", Map.of("email", "EVALUATOR-1@eval.test", "password", PASSWORD)).code());
        assertEquals(1, accounts("evaluator-1@eval.test"));
        // same domain but not the listed address, a subdomain of a listed domain, and an unrelated address
        for (String email : new String[] {"evaluator-2@eval.test", "x-" + UUID.randomUUID() + "@sub.example.invalid", "someone@gmail.com"}) {
            var r = post("/local/signup", Map.of("email", email, "password", PASSWORD));
            assertEquals(403, r.code(), email);
            assertEquals("signup_closed", r.body().get("error").asText());
            assertEquals(0, accounts(email));
        }
        // the listed account logs in like any other
        assertEquals(200, post("/local/login", Map.of("email", "evaluator-1@eval.test", "password", PASSWORD)).code());
    }

    @Test void offSwitchAndClosedSignup() throws Exception {
        var store = app.getBean(LocalAccountStore.class);
        var limit = app.getBean(EmailRateLimit.class);
        var request = new MockHttpServletRequest();
        request.setRemoteAddr("127.0.0.31");
        String email = "closed-" + UUID.randomUUID() + "@example.invalid";
        var body = new LocalAccounts.Credentials(email, PASSWORD, false);

        // off (the production default): capabilities says so and both actions answer 404, as before 835
        var off = new LocalAccounts(store, limit, false, "@example.invalid");
        assertEquals(Boolean.FALSE, off.capabilities().getBody().get("enabled"));
        assertEquals(404, off.signup(body, request).getStatusCode().value());
        assertEquals(404, off.login(body, request).getStatusCode().value());

        // on with an empty list: nobody can sign up, but an account made earlier still logs in
        assertEquals(200, post("/local/signup", Map.of("email", email, "password", PASSWORD)).code());
        var closed = new LocalAccounts(store, limit, true, " , ");
        assertEquals(403, closed.signup(new LocalAccounts.Credentials("new-" + email, PASSWORD, false), request).getStatusCode().value());
        assertEquals(200, closed.login(body, request).getStatusCode().value());
    }

    @Test void oneAddressIsLimitedWithoutBlockingTheOthers() {
        // a fixed clock keeps every try in one minute window, so the test cannot straddle a window edge
        var limit = new EmailRateLimit(db, Clock.fixed(Instant.now(), ZoneOffset.UTC), 20);
        var controller = new LocalAccounts(app.getBean(LocalAccountStore.class), limit, true, "@example.invalid");
        var request = new MockHttpServletRequest();
        request.setRemoteAddr("127.0.0.42");   // one peer, as every phone looks behind the proxy
        String typo = "typo-" + UUID.randomUUID() + "@example.invalid", other = "next-" + UUID.randomUUID() + "@example.invalid";
        var wrong = new LocalAccounts.Credentials(typo, "wrong-password-123", false);
        for (int i = 0; i < 5; i++) assertEquals(401, controller.login(wrong, request).getStatusCode().value());
        assertEquals(429, controller.login(wrong, request).getStatusCode().value());
        // another evaluator behind the same peer is not locked out by the first one's typos
        assertEquals(401, controller.login(new LocalAccounts.Credentials(other, "wrong-password-123", false), request).getStatusCode().value());
    }
}
