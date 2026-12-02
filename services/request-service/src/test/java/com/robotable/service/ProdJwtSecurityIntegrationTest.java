package com.robotable.service;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.PlainJWT;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;

import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.Instant;
import java.util.*;

import static org.junit.jupiter.api.Assertions.*;

/**
 * prod-jwt profile against a loopback JWKS and disposable PostgreSQL16. Tokens follow the login token
 * contract draft v0.1 (team agreement pending); signing keys exist only inside this test.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ProdJwtSecurityIntegrationTest {
    static final String ISS = "https://k15e109.p.ssafy.io/api/auth";
    static final String DELIVERY_KEY = "prod-jwt-delivery-key-0123456789";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    HttpServer jwks;
    String base;
    RSAKey key, stranger, localTestKey;
    final HttpClient client = HttpClient.newHttpClient();
    final String alice = UUID.randomUUID().toString(), bob = UUID.randomUUID().toString();

    @BeforeAll void start() throws Exception {
        key = new RSAKeyGenerator(2048).keyID("login-key-1").generate();
        stranger = new RSAKeyGenerator(2048).keyID("login-key-1").generate();  // same kid, other private key
        localTestKey = new RSAKeyGenerator(2048).keyID("local-test-abc").generate();
        byte[] body = new JWKSet(List.of(key.toPublicJWK(), localTestKey.toPublicJWK())).toString().getBytes(StandardCharsets.UTF_8);
        jwks = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        jwks.createContext("/api/auth/.well-known/jwks.json", x -> {
            x.getResponseHeaders().add("Content-Type", "application/json");
            x.sendResponseHeaders(200, body.length); x.getResponseBody().write(body); x.close();
        });
        jwks.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE robotable_service_task283");
        app = new SpringApplicationBuilder(Application.class).profiles("prod-jwt").run(
            "--server.port=0", "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/robotable_service_task283",
            "--spring.datasource.username=postgres", "--spring.datasource.password=",
            "--service.artifact-root=" + Files.createTempDirectory("robotable-task283-"), "--spring.main.banner-mode=off",
            "--service.auth.jwks-uri=http://127.0.0.1:" + jwks.getAddress().getPort() + "/api/auth/.well-known/jwks.json",
            "--service.internal-key=" + DELIVERY_KEY);
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port");
    }

    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (jwks != null) jwks.stop(0); }

    JWTClaimsSet.Builder claims(String sub) {
        Instant now = Instant.now();
        return new JWTClaimsSet.Builder().issuer(ISS).audience(List.of("robotable-request", "robotable-app")).subject(sub)
            .claim("roles", List.of("CUSTOMER")).issueTime(Date.from(now)).expirationTime(Date.from(now.plusSeconds(3600)))
            .jwtID(UUID.randomUUID().toString());
    }

    String rs256(RSAKey k, JWTClaimsSet c) throws Exception {
        SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(k.getKeyID()).type(JOSEObjectType.JWT).build(), c);
        jwt.sign(new RSASSASigner(k)); return jwt.serialize();
    }

    int call(String token, String method, String path, String json) throws Exception { return call(token, method, path, json, null); }

    int call(String token, String method, String path, String json, String internalKey) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .header("Idempotency-Key", UUID.randomUUID().toString());
        if (token != null) b.header("Authorization", "Bearer " + token);
        if (internalKey != null) b.header("X-Internal-Key", internalKey);
        b.method(method, json == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(json));
        return client.send(b.build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    String create(String token) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/api/v1/requests")).header("Content-Type", "application/json")
            .header("Idempotency-Key", UUID.randomUUID().toString()).header("Authorization", "Bearer " + token)
            .POST(HttpRequest.BodyPublishers.ofString("{\"input_ref\":\"fixture:sample-v1\"}")).build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(201, r.statusCode(), r.body());
        var m = java.util.regex.Pattern.compile("\"request_id\"\\s*:\\s*\"([0-9a-f-]{36})\"").matcher(r.body());
        assertTrue(m.find(), r.body());
        return m.group(1);
    }

    @Test void validTokenUsesSubAsOwnerAndIsolatesOwners() throws Exception {
        String aliceToken = rs256(key, claims(alice).build()), bobToken = rs256(key, claims(bob).build());
        String id = create(aliceToken);
        assertEquals(200, call(aliceToken, "GET", "/api/v1/requests/" + id, null));
        assertEquals(404, call(bobToken, "GET", "/api/v1/requests/" + id, null));
        assertEquals(404, call(bobToken, "POST", "/api/v1/requests/" + id + "/cancel", null));
        assertEquals(1, new JdbcTemplate(app.getBean(javax.sql.DataSource.class))
            .queryForObject("SELECT count(*) FROM robotable_service.request WHERE owner_id=? AND id=?::uuid", Integer.class, alice, id));
    }

    @Test void rejectsBadTokensWith401() throws Exception {
        Instant now = Instant.now();
        String path = "/api/v1/requests/" + UUID.randomUUID();
        Map<String, String> bad = new LinkedHashMap<>();
        bad.put("missing", null);
        bad.put("expired", rs256(key, claims(alice).issueTime(Date.from(now.minusSeconds(3720))).expirationTime(Date.from(now.minusSeconds(120))).build()));
        bad.put("wrong_issuer", rs256(key, claims(alice).issuer("https://example.invalid/api/auth").build()));
        bad.put("wrong_audience", rs256(key, claims(alice).audience("robotable-app").build()));
        bad.put("non_uuid_subject", rs256(key, claims("kakao:123456").build()));
        bad.put("signed_by_other_key", rs256(stranger, claims(alice).build()));
        bad.put("local_test_key", rs256(localTestKey, claims(alice).build()));
        bad.put("alg_none", new PlainJWT(claims(alice).build()).serialize());
        SignedJWT hs = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.HS256).keyID(key.getKeyID()).build(), claims(alice).build());
        hs.sign(new MACSigner(Arrays.copyOf(key.toPublicKey().getEncoded(), 64)));
        bad.put("alg_hs256", hs.serialize());
        for (var e : bad.entrySet()) assertEquals(401, call(e.getValue(), "GET", path, null), e.getKey());
    }

    @Test void rolesAndClosedPathsGive403() throws Exception {
        String noRole = rs256(key, claims(alice).claim("roles", List.of()).build());
        String workerOnly = rs256(key, claims(alice).claim("roles", List.of("WORKER")).build());
        String customer = rs256(key, claims(alice).build());
        String everything = rs256(key, claims(alice).claim("roles", List.of("CUSTOMER", "WORKER", "OPS", "RESEARCH")).build());
        assertEquals(403, call(noRole, "GET", "/api/v1/requests/" + UUID.randomUUID(), null));
        assertEquals(403, call(workerOnly, "GET", "/api/v1/requests/" + UUID.randomUUID(), null));
        // User tokens never open worker, ops or research paths, whatever roles they claim.
        for (String token : List.of(customer, everything)) {
            assertEquals(403, call(token, "POST", "/internal/v1/requests/next", "{}"));
            assertEquals(403, call(token, "GET", "/ops/v1/reconciliation", null));
            assertEquals(403, call(token, "GET", "/api/v1/research/campaigns", null));
        }
        assertEquals(200, call(null, "GET", "/api/healthz", null));
    }

    // S15P31E109-562: the app service's video delivery route is open to the shared key only. A login token, whatever roles it
    // claims, is not the key; and opening this one route did not open any other internal route.
    @Test void deliveryRouteIsOnlyOpenToTheSharedKeyNeverToALoginToken() throws Exception {
        String customer = rs256(key, claims(alice).build());
        String everything = rs256(key, claims(alice).claim("roles", List.of("CUSTOMER", "WORKER", "OPS", "RESEARCH")).build());
        String path = "/internal/v1/delivery/uploads/" + UUID.randomUUID();
        for (String token : Arrays.asList(null, customer, everything)) assertEquals(401, call(token, "GET", path, null), "no key: " + (token == null ? "no token" : "login token"));
        assertEquals(401, call(null, "GET", path, null, "wrong-key"));
        assertEquals(404, call(null, "GET", path, null, DELIVERY_KEY), "the key opens it (this upload does not exist)");
        assertEquals(401, call(null, "DELETE", path, null));
        assertEquals(404, call(null, "DELETE", path, null, DELIVERY_KEY));
        assertEquals(403, call(customer, "POST", "/internal/v1/requests/next", "{}"));
        assertEquals(403, call(customer, "GET", "/ops/v1/reconciliation", null, DELIVERY_KEY), "the key opens nothing else");
    }
}
