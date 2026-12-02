package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import java.util.Map;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 계정 삭제 앱 서버 몫 (S15P31E109-542) end to end: real HTTP, Flyway V1~V18, disposable PostgreSQL 16.
 * The login service's deletion worker (here the dev caller "auth-worker") blocks an owner, then purges.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class OwnerDeletionIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE deletion_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/deletion_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-deletion-callers=auth-worker");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception { return http(owner, null, method, path, body); }
    Reply http(String owner, String deleting, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        if (deleting != null) b.header("X-Deletion-Owner", deleting);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    Reply worker(String owner, String action) throws Exception { return http("auth-worker", owner, "POST", "/internal/owners/" + owner + "/" + action, null); }
    int rows(String owner) {
        return sql.queryForObject("""
            SELECT (SELECT count(*) FROM app_service.app_user WHERE owner_id = ?)
                 + (SELECT count(*) FROM app_service.record r JOIN app_service.app_user u ON u.id = r.user_id WHERE u.owner_id = ?)""",
            Integer.class, owner, owner);
    }

    @Test @Order(1) void onlyTheDeletionWorkerMayCallAndOnlyForTheNamedOwner() throws Exception {
        for (String u : List.of("o-gone", "o-keep")) {
            assertEquals(201, http(u, "POST", "/users", Map.of("nickname", "닉" + u.substring(2))).code());
            assertEquals(200, http(u, "PUT", "/records/r1", Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-10", "duration_s", 60)).code());
            assertEquals(201, http(u, "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "manual",
                "steps", List.of(Map.of("label", "볶기", "start_s", 0, "end_s", 60)))).code());
            assertEquals(200, http(u, "PUT", "/records/r1/consent", Map.of("train", true)).code());
        }
        // S15P31E109-549: a recorded voice (sensitive) must go with the account
        sql.update("INSERT INTO app_service.my_voice(user_id, ref_wav, seconds, prompt_text, consent_text) SELECT id, decode('00', 'hex'), 5, '문장', '동의' FROM app_service.app_user WHERE owner_id = 'o-gone'");
        assertEquals(403, http("o-gone", "o-gone", "POST", "/internal/owners/o-gone/block", null).code(), "a user cannot call the worker API");
        assertEquals(403, http("auth-worker", "o-keep", "POST", "/internal/owners/o-gone/block", null).code(), "the token names another owner");
        assertEquals(409, worker("o-gone", "purge").code(), "purge only after block");
        assertEquals(2, rows("o-gone"), "nothing removed yet");
    }

    @Test @Order(2) void blockingStopsTheRemainingTokenAndNewRows() throws Exception {
        Reply b1 = worker("o-gone", "block"), b2 = worker("o-gone", "block");
        assertEquals(200, b1.code());
        assertEquals("done", b1.body().path("result").asText());
        assertEquals(b1.body().path("blocked_at").asText(), b2.body().path("blocked_at").asText(), "blocking again keeps the first time");
        assertEquals(410, http("o-gone", "GET", "/me", null).code(), "the remaining access token gets 410");
        assertEquals(410, http("o-gone", "PUT", "/records/r2", Map.of("dish", "라면", "recorded_on", "2026-11-10", "duration_s", 30)).code());
        assertEquals(200, http("o-keep", "GET", "/me", null).code(), "someone else is not affected");
        assertThrows(Exception.class, () -> sql.update("INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES (gen_random_uuid(), 'o-gone', '되살림')"),
            "the database refuses a new user row for a blocked owner");
    }

    @Test @Order(3) void purgeRemovesTheDataAndCanBeRepeated() throws Exception {
        Reply p = worker("o-gone", "purge");
        assertEquals(200, p.code(), String.valueOf(p.body()));
        assertEquals(1, p.body().path("users_removed").asInt());
        assertEquals(0, rows("o-gone"));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.my_voice", Integer.class), "the recorded voice is gone");
        assertNotNull(sql.queryForObject("SELECT purged_at FROM app_service.owner_tombstone WHERE owner_id = 'o-gone'", java.sql.Timestamp.class));
        Reply again = worker("o-gone", "purge");
        assertEquals(200, again.code(), "a repeated purge is fine");
        assertEquals(0, again.body().path("users_removed").asInt());
        assertEquals(2, rows("o-keep"), "the other person's data stays");
        assertEquals(410, http("o-gone", "POST", "/users", Map.of("nickname", "다시")).code(), "signing up again with the same owner is refused");
    }

    @Test @Order(4) void theOldDeleteMeStillWorks() throws Exception {
        assertEquals(204, http("o-keep", "DELETE", "/me", null).code());
        assertEquals(0, rows("o-keep"));
    }
}
