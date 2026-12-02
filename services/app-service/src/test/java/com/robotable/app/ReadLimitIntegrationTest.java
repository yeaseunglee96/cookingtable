package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-558: the paid daily reading limit holds when requests arrive together, and a frame that cannot be read leaves no row behind.
 * Real HTTP, Flyway, disposable PostgreSQL, a stand-in model (no paid call). The stand-in waits at a gate, so every request that got
 * past the limit is still "inside the model" while the others are answered: before the fix nothing was refused until the model came back.
 * Limits here: 3 readings per person and 5 for the whole service per day.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ReadLimitIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    volatile CountDownLatch gate;                          // null: the model answers at once
    final AtomicInteger inModel = new AtomicInteger();     // "read" calls that arrived at the model
    final AtomicInteger readCalls = new AtomicInteger();

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE read_limit_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/read_limit_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent",
            "--READ_PER_USER_DAY=3", "--READ_TOTAL_DAY=5");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            if (!images.isEmpty()) {   // the "read" stage
                readCalls.incrementAndGet();
                CountDownLatch g = gate;
                if (g != null) { inModel.incrementAndGet(); g.await(60, TimeUnit.SECONDS); }
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < 30; t += 3) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t)
                    .append(",\"verb\":\"").append(t < 15 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, "claude-test");
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, "claude-test");
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":15},{\"step\":\"stir onion\",\"start\":15,\"end\":30}]}", 90, 40, 0, "claude-test");
        });
    }
    @AfterAll void stop() throws Exception {
        CountDownLatch g = gate;
        if (g != null) g.countDown();
        if (app != null) app.close();
        if (pg != null) pg.close();
    }

    void user(String owner) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/users")).header("Content-Type", "application/json").header("X-Owner-Id", owner)
            .POST(HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(java.util.Map.of("nickname", owner)))).build(), HttpResponse.BodyHandlers.discarding());
        assertEquals(201, r.statusCode());
    }

    /** POST /read/steps with ten frames, one every 3 seconds, of a 30-second video; broken = the first frame is not a picture */
    CompletableFuture<HttpResponse<byte[]>> read(String owner, boolean broken) throws Exception {
        var im = new java.awt.image.BufferedImage(64, 36, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var bo = new ByteArrayOutputStream(); javax.imageio.ImageIO.write(im, "jpg", bo);
        byte[] jpg = bo.toByteArray();
        var body = new ByteArrayOutputStream();
        java.util.function.Consumer<String> w = s -> body.writeBytes(s.getBytes(StandardCharsets.UTF_8));
        for (int t = 0; t < 30; t += 3) {
            w.accept("--x\r\nContent-Disposition: form-data; name=\"t\"\r\n\r\n" + t + "\r\n");
            w.accept("--x\r\nContent-Disposition: form-data; name=\"image\"; filename=\"f" + t + ".jpg\"\r\nContent-Type: image/jpeg\r\n\r\n");
            body.writeBytes(broken && t == 0 ? "this is not a picture".getBytes(StandardCharsets.UTF_8) : jpg); w.accept("\r\n");
        }
        w.accept("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n30\r\n");
        w.accept("--x\r\nContent-Disposition: form-data; name=\"dish\"\r\n\r\n양파볶음\r\n");
        w.accept("--x--\r\n");
        return client.sendAsync(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", owner)
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(),
            HttpResponse.BodyHandlers.ofByteArray());
    }

    int leftToday(String owner) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/status")).header("X-Owner-Id", owner).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        return json.readTree(r.body()).path("left_today").asInt();
    }

    /** waits (up to 15 s) until this many of the requests have been answered, while the model is still held at the gate */
    static void waitAnswered(List<CompletableFuture<HttpResponse<byte[]>>> sent, int n, String what) throws Exception {
        long until = System.currentTimeMillis() + 15_000;
        while (sent.stream().filter(CompletableFuture::isDone).count() < n && System.currentTimeMillis() < until) Thread.sleep(50);
        assertEquals(n, sent.stream().filter(CompletableFuture::isDone).count(), what);
    }

    static void waitFor(AtomicInteger counter, int n, String what) throws Exception {
        long until = System.currentTimeMillis() + 15_000;
        while (counter.get() < n && System.currentTimeMillis() < until) Thread.sleep(50);
        assertEquals(n, counter.get(), what);
    }

    @Test @Order(1) void aFrameThatCannotBeReadIsRefusedAndLeavesNoRowBehind() throws Exception {
        user("badframe");
        assertEquals(3, leftToday("badframe"));
        var r = read("badframe", true).get(30, TimeUnit.SECONDS);
        assertEquals(415, r.statusCode());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.step_read", Integer.class), "no reading row stuck in 'running'");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.read_usage", Integer.class), "and no place taken from the day's readings");
        assertEquals(3, leftToday("badframe"), "the refused request used none of the person's readings");
        assertEquals(0, readCalls.get(), "the model was never asked");
    }

    @Test @Order(2) void requestsArrivingTogetherStopAtThePersonalLimit() throws Exception {
        user("together");
        inModel.set(0); readCalls.set(0);
        gate = new CountDownLatch(1);
        List<CompletableFuture<HttpResponse<byte[]>>> sent = new ArrayList<>();
        for (int i = 0; i < 8; i++) sent.add(read("together", false));
        // five are over the person's 3 and must be refused now, while the other three are still inside the model
        waitAnswered(sent, 5, "the five requests over the limit are refused without waiting for the model (before the fix none was)");
        waitFor(inModel, 3, "three readings are inside the model");
        for (var f : sent) if (f.isDone()) assertEquals(429, f.get().statusCode());
        assertEquals(3, readCalls.get());
        gate.countDown();
        int ok = 0, refused = 0;
        for (var f : sent) { int code = f.get(60, TimeUnit.SECONDS).statusCode(); if (code == 200) ok++; else if (code == 429) refused++; }
        assertEquals(3, ok);
        assertEquals(5, refused);
        assertEquals(3, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE stage = 'read'", Integer.class), "three places, three readings");
        assertEquals(3, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE stage = 'read' AND ok AND error = '' AND input_tokens = 1200 AND model = 'claude-test'", Integer.class),
            "each place holds the real usage the model reported");
        assertEquals(3, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE state = 'ok'", Integer.class));
        assertEquals(0, leftToday("together"));
    }

    @Test @Order(3) void requestsFromManyPeopleStopAtTheServiceLimit() throws Exception {
        List<String> people = List.of("pa", "pb", "pc", "pd", "pe");
        for (String p : people) user(p);
        inModel.set(0); readCalls.set(0);
        gate = new CountDownLatch(1);
        List<CompletableFuture<HttpResponse<byte[]>>> sent = new ArrayList<>();
        for (String p : people) sent.add(read(p, false));
        // the service allows 5 a day and 3 are used: two get in, three are refused at once
        waitAnswered(sent, 3, "the three requests over the service's limit are refused without waiting for the model");
        waitFor(inModel, 2, "two readings are inside the model");
        for (var f : sent) if (f.isDone()) assertEquals(429, f.get().statusCode());
        gate.countDown();
        int ok = 0, refused = 0;
        for (var f : sent) { int code = f.get(60, TimeUnit.SECONDS).statusCode(); if (code == 200) ok++; else if (code == 429) refused++; }
        assertEquals(2, ok);
        assertEquals(3, refused);
        assertEquals(5, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE stage = 'read'", Integer.class), "the day's five are used, no more");
        assertEquals(2, readCalls.get());
    }
}
