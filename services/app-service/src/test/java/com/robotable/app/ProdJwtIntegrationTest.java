package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;

import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;

/** The real app in prod-jwt mode over HTTP: the token decides the owner and X-Owner-Id is never trusted. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ProdJwtIntegrationTest {
    EmbeddedPostgres pg;
    HttpServer jwks;
    ConfigurableApplicationContext app;
    RSAKey key;
    String base;
    final HttpClient client = HttpClient.newHttpClient();

    @BeforeAll void start() throws Exception {
        key = new RSAKeyGenerator(2048).keyID("k1").generate();
        byte[] set = new JWKSet(List.of(key.toPublicJWK())).toString().getBytes(StandardCharsets.UTF_8);
        jwks = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        jwks.createContext("/jwks.json", x -> { x.sendResponseHeaders(200, set.length); x.getResponseBody().write(set); x.close(); });
        jwks.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE app_service_jwt");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/app_service_jwt",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=prod-jwt", "--app.auth.jwks-uri=http://127.0.0.1:" + jwks.getAddress().getPort() + "/jwks.json");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (jwks != null) jwks.stop(0); }

    int call(String method, String path, String body, String... headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(body));
        for (int i = 0; i < headers.length; i += 2) b.header(headers[i], headers[i + 1]);
        return client.send(b.build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    @Test void tokenOwnerWorksAndTheDevHeaderIsIgnored() throws Exception {
        String a = UUID.randomUUID().toString(), b = UUID.randomUUID().toString();
        String ta = ProdJwtTest.sign(key, ProdJwtTest.claims(a).build()), tb = ProdJwtTest.sign(key, ProdJwtTest.claims(b).build());
        assertEquals(201, call("POST", "/users", "{\"nickname\":\"토큰왕\"}", "Authorization", ta));
        assertEquals(200, call("GET", "/me", null, "Authorization", ta));
        assertEquals(401, call("GET", "/me", null, "X-Owner-Id", a));                                    // header alone is not trusted
        assertEquals(200, call("PUT", "/records/r1", "{\"dish\":\"라면\",\"recorded_on\":\"2026-10-28\",\"duration_s\":300,\"share_mark\":false}", "Authorization", ta));
        assertEquals(201, call("POST", "/users", "{\"nickname\":\"다른사람\"}", "Authorization", tb));
        // b's token decides the owner even when a's id is sent in the old header
        assertEquals(404, call("PUT", "/records/r1/consent", "{\"train\":true}", "Authorization", tb, "X-Owner-Id", a));
        assertEquals(403, call("GET", "/me", null, "Authorization", ProdJwtTest.sign(key, ProdJwtTest.claims(a).claim("roles", List.of()).build())));
    }
}
