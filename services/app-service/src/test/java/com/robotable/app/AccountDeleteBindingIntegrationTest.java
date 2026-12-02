package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-919: an account whose record was split from its server-held original (an analysis_result_binding row points at its
 * step_read) could not be deleted: DELETE /me failed with 500 on analysis_result_binding_read_id_fkey and nothing was removed.
 * In production on 2026-11-17 this was 14 accounts (40 bindings).
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class AccountDeleteBindingIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE delete_binding_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/delete_binding_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    int http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json").header("X-Owner-Id", owner)
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        return client.send(b.build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    /** the rows the server-original reading path writes (AnalysisOriginalProcessor): a reading of the record and its binding */
    UUID boundReading(UUID user, UUID record) {
        UUID read = UUID.randomUUID();
        sql.update("INSERT INTO app_service.step_read(id, user_id, record_client_id, requested_model, effort, prompt_version, prompt_sha256, seconds, frames, every_s, state, finished_at) "
            + "VALUES (?, ?, 'r1', 'stand-in', 'medium', 'test', ?, 60, 60, 1, 'ok', clock_timestamp())", read, user, "0".repeat(64));
        sql.update("INSERT INTO app_service.analysis_result_binding(request_id, source_upload_id, owner_id, source_sha256, record_id, read_id, artifact_sha256) "
            + "VALUES (?, ?, 'owner919', ?, ?, ?, ?)", UUID.randomUUID(), UUID.randomUUID(), "1".repeat(64), record, read, "2".repeat(64));
        return read;
    }

    @Test void anAccountWithAServerSplitRecordIsDeleted() throws Exception {
        assertEquals(201, http("owner919", "POST", "/users", Map.of("nickname", "바인딩")));
        assertEquals(200, http("owner919", "PUT", "/records/r1", Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-17", "duration_s", 60)));
        UUID user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'owner919'", UUID.class);
        UUID record = sql.queryForObject("SELECT id FROM app_service.record WHERE user_id = ?", UUID.class, user);
        UUID read = boundReading(user, record);

        assertEquals(204, http("owner919", "DELETE", "/me", null), "the deletion goes through (it was 500)");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id = ?", Integer.class, user));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record WHERE user_id = ?", Integer.class, user));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE id = ?", Integer.class, read));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.analysis_result_binding WHERE read_id = ?", Integer.class, read),
            "the binding names the account's original and record, so it goes with them");
    }

    @Test void anotherAccountsBindingStays() throws Exception {
        assertEquals(201, http("keep919", "POST", "/users", Map.of("nickname", "남는사람")));
        assertEquals(200, http("keep919", "PUT", "/records/r1", Map.of("dish", "된장찌개", "recorded_on", "2026-11-17", "duration_s", 60)));
        UUID keeper = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'keep919'", UUID.class);
        UUID keptRead = boundReading(keeper, sql.queryForObject("SELECT id FROM app_service.record WHERE user_id = ?", UUID.class, keeper));

        assertEquals(201, http("gone919", "POST", "/users", Map.of("nickname", "떠나는사람")));
        assertEquals(200, http("gone919", "PUT", "/records/r1", Map.of("dish", "라면", "recorded_on", "2026-11-17", "duration_s", 60)));
        UUID leaver = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'gone919'", UUID.class);
        boundReading(leaver, sql.queryForObject("SELECT id FROM app_service.record WHERE user_id = ?", UUID.class, leaver));

        assertEquals(204, http("gone919", "DELETE", "/me", null));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.analysis_result_binding WHERE read_id = ?", Integer.class, keptRead),
            "only the deleted account's bindings go");
    }
}
