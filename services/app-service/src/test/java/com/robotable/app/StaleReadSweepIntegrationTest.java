package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.sql.Timestamp;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * S15P31E109-900: a reading must not stay "running" once nothing is reading it.
 * (1) an error that escapes the model calls closes the row as unread; (2) at start, rows a killed process left running are closed,
 * while a row reserved after this process began is left alone.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class StaleReadSweepIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    StepReader reader;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final AtomicBoolean crash = new AtomicBoolean(false);

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE sweep_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/sweep_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent", "--READ_PER_USER_DAY=10");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        reader = app.getBean(StepReader.class);
        reader.useModel((images, prompt) -> {
            // an Error is not caught by call() (it catches Exception), like a failure outside the model call: it reaches readSteps()
            if (crash.get()) throw new AssertionError("reader died mid-reading");
            return new StepReader.Answer("{\"seconds\":[]}", 10, 5, 0, "stand-in");
        });
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    int read(String owner) throws Exception {
        var im = new java.awt.image.BufferedImage(64, 36, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var bo = new ByteArrayOutputStream(); javax.imageio.ImageIO.write(im, "jpg", bo);
        byte[] jpg = bo.toByteArray();
        var body = new ByteArrayOutputStream();
        java.util.function.Consumer<String> w = s -> body.writeBytes(s.getBytes(StandardCharsets.UTF_8));
        for (int t = 0; t < 30; t += 3) {
            w.accept("--x\r\nContent-Disposition: form-data; name=\"t\"\r\n\r\n" + t + "\r\n");
            w.accept("--x\r\nContent-Disposition: form-data; name=\"image\"; filename=\"f" + t + ".jpg\"\r\nContent-Type: image/jpeg\r\n\r\n");
            body.writeBytes(jpg); w.accept("\r\n");
        }
        w.accept("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n30\r\n");
        w.accept("--x--\r\n");
        return client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", owner)
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(),
            HttpResponse.BodyHandlers.discarding()).statusCode();
    }

    UUID runningRow(String readAt) {
        UUID id = UUID.randomUUID();
        sql.update("INSERT INTO app_service.step_read(id, guest_key, requested_model, effort, prompt_version, prompt_sha256, seconds, frames, every_s, read_at) "
            + "VALUES (?, 'sweep-guest', 'stand-in', 'medium', 'test', ?, 802, 802, 1, ?::timestamptz)", id, "0".repeat(64), readAt);
        return id;
    }
    String state(UUID id) { return sql.queryForObject("SELECT state FROM app_service.step_read WHERE id = ?", String.class, id); }

    @Test void anErrorAfterTheReservationClosesTheReadingAsUnread() throws Exception {
        int joined = client.send(HttpRequest.newBuilder(URI.create(base + "/users")).header("X-Owner-Id", "sweep-owner")
            .header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString("{\"nickname\":\"멈춤시험\"}")).build(),
            HttpResponse.BodyHandlers.discarding()).statusCode();
        assertEquals(201, joined);
        crash.set(true);
        int code;
        try { code = read("sweep-owner"); } finally { crash.set(false); }
        assertTrue(code >= 500, "the reading failed, got " + code);
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE state = 'running'", Integer.class),
            "no reading is left running after the error");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE user_id IS NOT NULL AND state = 'unread' AND finished_at IS NOT NULL", Integer.class));
    }

    @Test void startClosesOnlyReadingsAnEarlierProcessLeftRunning() {
        UUID killed = runningRow("2026-11-16 11:05:35+00");   // the 886 deployment's reading
        UUID fresh = runningRow("2999-01-01 00:00:00+00");    // reserved after this process began
        int closed = reader.closeRunningBefore(new Timestamp(System.currentTimeMillis()));
        assertTrue(closed >= 1);
        assertEquals("unread", state(killed));
        assertNotNull(sql.queryForObject("SELECT finished_at FROM app_service.step_read WHERE id = ?", Timestamp.class, killed));
        assertEquals("running", state(fresh), "a reading that started after this process began is not touched");
        sql.update("DELETE FROM app_service.step_read WHERE id = ?", fresh);
    }
}
