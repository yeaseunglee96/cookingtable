package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** 내 목소리 (S15P31E109-549) end to end: real HTTP, Flyway, disposable PostgreSQL, a stand-in worker. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class MyVoiceTest {
    static final String TOKEN = "worker-secret-for-tests";
    EmbeddedPostgres pg; ConfigurableApplicationContext app; JdbcTemplate sql; String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed");
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE voice_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/voice_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--VOICE_WORKER_TOKEN=" + TOKEN, "--VOICE_WAIT_SECONDS=20");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply call(String owner, String token, String method, String path, String contentType, byte[] body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(body));
        if (owner != null) b.header("X-Owner-Id", owner);
        if (token != null) b.header("X-Voice-Worker-Token", token);
        if (contentType != null) b.header("Content-Type", contentType);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    Reply upload(String owner, byte[] audio, boolean consent) throws Exception {
        var bo = new ByteArrayOutputStream();
        java.util.function.Consumer<String> w = s -> bo.writeBytes(s.getBytes(StandardCharsets.UTF_8));
        w.accept("--x\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"rec.wav\"\r\nContent-Type: audio/wav\r\n\r\n");
        bo.writeBytes(audio); w.accept("\r\n");
        w.accept("--x\r\nContent-Disposition: form-data; name=\"consent\"\r\n\r\n" + consent + "\r\n--x--\r\n");
        return call(owner, null, "PUT", "/publish/voice/mine", "multipart/form-data; boundary=x", bo.toByteArray());
    }

    @Test @Order(1) void aRecordingIsRegisteredOnlyWithConsentAndTheRightLength() throws Exception {
        assertEquals(201, call("v1", null, "POST", "/users", "application/json", json.writeValueAsBytes(Map.of("nickname", "목소리주인"))).code());
        Reply none = call("v1", null, "GET", "/publish/voice/mine", null, null);
        assertEquals(200, none.code());
        assertFalse(none.body().path("registered").asBoolean());
        assertEquals(MyVoice.CONSENT, none.body().path("consent_text").asText());
        assertEquals(400, upload("v1", ShortVoice.tone(6, 220, 300), false).code(), "no consent");
        assertEquals(422, upload("v1", ShortVoice.tone(1, 220, 0), true).code(), "too short");
        assertEquals(422, upload("v1", "not audio at all".getBytes(StandardCharsets.UTF_8), true).code(), "not audio");
        Reply ok = upload("v1", ShortVoice.tone(6, 220, 300), true);
        assertEquals(200, ok.code(), String.valueOf(ok.body()));
        assertTrue(ok.body().path("seconds").asDouble() > 5);
        assertTrue(call("v1", null, "GET", "/publish/voice/mine", null, null).body().path("registered").asBoolean());
    }

    @Test @Order(2) void theWorkerNeedsItsTokenAndFindsNothingToDo() throws Exception {
        assertEquals(401, call(null, null, "POST", "/publish/voice/worker/next", null, null).code());
        assertEquals(401, call(null, "wrong", "POST", "/publish/voice/worker/next", null, null).code());
        assertEquals(204, call(null, TOKEN, "POST", "/publish/voice/worker/next", null, null).code());
        assertTrue(app.getBean(MyVoice.class).workerOnline());
    }

    @Test @Order(3) void aShortReadsItsLinesInTheOwnVoice() throws Exception {
        UUID user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'v1'", UUID.class);
        ShortVoice voice = app.getBean(ShortVoice.class);
        var narration = CompletableFuture.supplyAsync(() -> voice.narrate(user, "speed", "mine", List.of("양파 볶기!", "", "완성!")));
        Reply job = null;
        for (int i = 0; i < 40 && (job == null || job.code() != 200); i++) { Thread.sleep(250); job = call(null, TOKEN, "POST", "/publish/voice/worker/next", null, null); }
        assertEquals(200, job.code());
        assertEquals("양파 볶기!", job.body().path("texts").get(0).asText());
        assertEquals("", job.body().path("texts").get(1).asText());
        assertEquals(MyVoice.PROMPT, job.body().path("prompt_text").asText());
        assertTrue(Base64.getDecoder().decode(job.body().path("ref_wav").asText()).length > 32000 * 2 * 5, "the recording goes with the job");
        String wav = Base64.getEncoder().encodeToString(ShortVoice.tone(1.2, 330, 0));
        Reply done = call(null, TOKEN, "POST", "/publish/voice/worker/" + job.body().path("id").asLong() + "/done", "application/json",
            json.writeValueAsBytes(Map.of("takes", List.of(Map.of("slot", 0, "wav", wav), Map.of("slot", 2, "wav", wav)))));
        assertTrue(done.body().path("ok").asBoolean(), String.valueOf(done.body()));
        ShortVoice.Narration n = narration.get();
        assertEquals("mine", n.voice());
        assertEquals("ok", n.status());
        assertEquals(List.of(0, 2), n.takes().stream().map(ShortVoice.Take::slot).toList());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.voice_job", Integer.class), "the spoken lines are not kept");
    }

    @Test @Order(4) void withoutTheWorkerTheShortFallsBackAndDeletingRemovesTheVoice() throws Exception {
        UUID user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'v1'", UUID.class);
        app.getBean(MyVoice.class).lastPoll.set(0);   // the worker is off
        ShortVoice.Narration n = app.getBean(ShortVoice.class).narrate(user, "speed", "mine", List.of("양파 볶기!"));
        assertNotEquals("mine", n.voice(), "falls back to the usual voice (silent here: no Google key)");
        assertEquals(204, call("v1", null, "DELETE", "/publish/voice/mine", null, null).code());
        assertFalse(call("v1", null, "GET", "/publish/voice/mine", null, null).body().path("registered").asBoolean());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.my_voice", Integer.class));
    }

    @Test @Order(5) void deletingTheAccountRemovesTheVoice() throws Exception {
        assertEquals(201, call("v2", null, "POST", "/users", "application/json", json.writeValueAsBytes(Map.of("nickname", "탈퇴할사람"))).code());
        assertEquals(200, upload("v2", ShortVoice.tone(6, 220, 300), true).code());
        assertEquals(204, call("v2", null, "DELETE", "/me", null, null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.my_voice", Integer.class));
    }

    /** S15P31E109-890: GPT-SoVITS refuses a reference voice outside 3-10 s (every sentence of a registered 11 s recording failed in a real run) */
    @Test @Order(6) void aRecordingOverTenSecondsIsStoredCutForTheVoiceWorker() throws Exception {
        assertEquals(201, call("v3", null, "POST", "/users", "application/json", json.writeValueAsBytes(Map.of("nickname", "긴녹음"))).code());
        Reply ok = upload("v3", ShortVoice.tone(12, 220, 300), true);     // 12 s of tone after 0.3 s of silence
        assertEquals(200, ok.code(), String.valueOf(ok.body()));
        double s = ok.body().path("seconds").asDouble();
        assertTrue(s > 8.5 && s <= 9.5 + 1e-3, "stored " + s + " s, not 12");
        assertEquals(s, call("v3", null, "GET", "/publish/voice/mine", null, null).body().path("seconds").asDouble(), 0.01);
        byte[] ref = sql.queryForObject("SELECT ref_wav FROM app_service.my_voice WHERE user_id = (SELECT id FROM app_service.app_user WHERE owner_id = 'v3')", byte[].class);
        assertTrue((ref.length - 44) / 2.0 / 32000 <= 9.5 + 1e-3, "the stored WAV is what the worker gets");
        assertEquals(422, upload("v3", ShortVoice.tone(16, 220, 0), true).code(), "the 15 s limit on what the person recorded stays");
    }
}
