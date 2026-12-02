package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-938 (vc5 QA): "2/4 서버 대기" said "빠르면 … 약 1분" while another person's video was being read for four more minutes. The wait is now
 * counted from this server: the readings running, the analysis requests not started before mine, and how long the last ten readings took.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class AnalysisWaitIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE wait_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/wait_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    /** joins the app server once (201, or 409 when already there) */
    void join(String owner) throws Exception {
        client.send(HttpRequest.newBuilder(URI.create(base + "/users")).header("X-Owner-Id", owner).header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString("{\"nickname\":\"n" + owner + "\"}")).build(), HttpResponse.BodyHandlers.ofString());
    }
    int put(String owner, String id, UUID request) throws Exception {
        join(owner);
        var body = json.writeValueAsString(request == null ? Map.of("dish", "볶음밥", "recorded_on", "2026-11-17", "duration_s", 205)
            : Map.of("dish", "볶음밥", "recorded_on", "2026-11-17", "duration_s", 205, "request_id", request.toString()));
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/records/" + id)).header("X-Owner-Id", owner).header("Content-Type", "application/json")
            .PUT(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
        return r.statusCode();
    }
    JsonNode wait(String owner, String id) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/analysis/wait?record_id=" + id)).header("X-Owner-Id", owner).GET().build(),
            HttpResponse.BodyHandlers.ofString());
        assertEquals(200, r.statusCode(), r.body());
        return json.readTree(r.body());
    }
    void attempt(UUID request, String client, String started, String finished) {
        sql.update("INSERT INTO app_service.analysis_processing_attempt(request_id, owner_id, input_ref, source_sha256, record_client_id, artifact_bytes, started_at, finished_at) "
            + "VALUES (?, 'x', 'media:' || ?::text, repeat('a', 64), ?, " + (finished == null ? "NULL" : "'\\x00'::bytea") + ", clock_timestamp() - ?::interval, "
            + (finished == null ? "NULL" : "clock_timestamp() - ?::interval") + ")",
            finished == null ? new Object[] { request, request, client, started } : new Object[] { request, request, client, started, finished });
    }

    @Test @Order(1) void noReadingYetUsesTheMeasuredFixedTime() throws Exception {
        UUID mine = UUID.randomUUID();
        assertEquals(200, put("solo", "s1", mine));
        JsonNode w = wait("solo", "s1");
        assertEquals("waiting", w.path("state").asText());
        assertEquals(0, w.path("ahead").asInt());
        assertEquals(0, w.path("reading_now").asInt());
        assertEquals(0, w.path("read_s").path("samples").asInt());
        assertEquals(263, w.path("finish_after_s").get(0).asInt(), "210 s + 40 s portrait + 13 s after");
        sql.update("DELETE FROM app_service.record");
    }

    @Test @Order(2) void theQaCaseOnePersonReadingAndOneWaitingAhead() throws Exception {
        // the last readings took 250 s to 270 s (four minutes and more, as in the phone test)
        for (int i = 0; i < 4; i++) attempt(UUID.randomUUID(), "old" + i, (1000 + i * 300) + " seconds", (1000 + i * 300 - 250 - i * 5) + " seconds");
        // another person's 249 s video has been read for 60 s, and another person's request waits
        UUID reading = UUID.randomUUID(), before = UUID.randomUUID(), mine = UUID.randomUUID(), after = UUID.randomUUID();
        assertEquals(200, put("other", "o1", reading));
        attempt(reading, "o1", "60 seconds", null);
        assertEquals(200, put("other2", "o2", before));
        assertEquals(200, put("me", "m1", mine));
        assertEquals(200, put("later", "l1", after));
        // a request that never started three hours ago (cancelled, expired) does not count
        assertEquals(200, put("ghost", "g1", UUID.randomUUID()));
        sql.update("UPDATE app_service.record SET created_at = clock_timestamp() - interval '3 hours' WHERE client_id = 'g1'");
        // a record never sent for analysis does not count either
        assertEquals(200, put("plain", "p1", null));

        JsonNode w = wait("me", "m1");
        assertEquals("waiting", w.path("state").asText());
        assertEquals(1, w.path("ahead").asInt(), "o2 only: not l1 (after me), not the old ghost, not a record without a request");
        assertEquals(1, w.path("reading_now").asInt());
        assertEquals(4, w.path("read_s").path("samples").asInt());
        assertEquals(250, w.path("read_s").path("fastest").asInt());
        assertEquals(265, w.path("read_s").path("slowest").asInt());
        // until mine starts: what is left of the running one (250-60 .. 265-60) + one whole reading ahead (250 .. 265)
        assertEquals(List.of(440L, 470L), List.of(w.path("start_after_s").get(0).asLong(), w.path("start_after_s").get(1).asLong()));
        assertEquals(List.of(690L, 735L), List.of(w.path("finish_after_s").get(0).asLong(), w.path("finish_after_s").get(1).asLong()));

        // mine starts: nothing is ahead any more, and what is left is the reading time less what has passed
        attempt(mine, "m1", "100 seconds", null);
        JsonNode r = wait("me", "m1");
        assertEquals("reading", r.path("state").asText());
        assertEquals(0, r.path("ahead").asInt());
        assertEquals(150, r.path("finish_after_s").get(0).asInt());
        assertEquals(165, r.path("finish_after_s").get(1).asInt());
    }

    @Test @Order(3) void someoneElsesRecordIsNotFound() throws Exception {
        join("stranger");
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/analysis/wait?record_id=m1")).header("X-Owner-Id", "stranger").GET().build(),
            HttpResponse.BodyHandlers.ofString());
        assertEquals(404, r.statusCode());
    }
}
