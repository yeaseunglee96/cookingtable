package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-779: the longest reading the app sends, end to end over real HTTP, Flyway and a disposable PostgreSQL, with a stand-in
 * model (nothing is sent to Claude). People film 20 to 60 minutes, so a reading may carry 320 frames, one every 12 s = 64 minutes:
 * 640 "t" and "image" parts plus four fields. Checked here: the packaged defaults (320 frames, no daily limit in practice), that
 * Tomcat takes that many parts, that the model gets 27 pictures (12 frames to a sheet) none bigger than the API allows once a
 * request has more than 20 images, that the reading row says what was read, and that one frame or one second more is refused.
 * Not checked here (needs the real services): the nginx body size in front of this service and the real model's answer time.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class LongVideoReadIntegrationTest {
    static final int FRAMES = 320, EVERY = 12, SECONDS = FRAMES * EVERY;   // 64 minutes
    /** the API's rule for requests of more than 20 images: its docs say to keep each side under 3,000 px to be safe everywhere */
    static final int MAX_SIDE = 3000;
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    final List<List<byte[]>> pictures = new CopyOnWriteArrayList<>();   // what each "read" call of the model was shown
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE long_read_test");
        // no READ_MAX_FRAMES, READ_PER_USER_DAY or READ_TOTAL_DAY here: the packaged defaults are what is under test
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/long_read_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            if (!images.isEmpty()) {
                pictures.add(List.copyOf(images));
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < SECONDS; t += EVERY) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t)
                    .append(",\"verb\":\"").append(t < SECONDS / 2 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, "claude-sonnet-5-5");
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, "claude-sonnet-5-5");
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":1920},{\"step\":\"stir onion\",\"start\":1920,\"end\":3840}]}", 90, 40, 0, "claude-sonnet-5-5");
        });
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply get(String owner, String path) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + path)).header("X-Owner-Id", owner).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    Reply post(String owner, String path, Object body) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + path)).header("X-Owner-Id", owner).header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body))).build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }

    static byte[] jpeg(int w, int h) throws Exception {
        var bo = new ByteArrayOutputStream();
        javax.imageio.ImageIO.write(new java.awt.image.BufferedImage(w, h, java.awt.image.BufferedImage.TYPE_INT_RGB), "jpg", bo);
        return bo.toByteArray();
    }

    /** POST /read/steps: `frames` pictures of w x h, one every `every` s, of a video of `seconds` s */
    Reply read(String owner, int frames, int every, int seconds, int w, int h) throws Exception {
        byte[] jpg = jpeg(w, h);
        var body = new ByteArrayOutputStream();
        java.util.function.Consumer<String> put = s -> body.writeBytes(s.getBytes(StandardCharsets.UTF_8));
        for (int i = 0; i < frames; i++) {
            put.accept("--x\r\nContent-Disposition: form-data; name=\"t\"\r\n\r\n" + i * every + "\r\n");
            put.accept("--x\r\nContent-Disposition: form-data; name=\"image\"; filename=\"t" + i * every + ".jpg\"\r\nContent-Type: image/jpeg\r\n\r\n");
            body.writeBytes(jpg); put.accept("\r\n");
        }
        put.accept("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n" + seconds + "\r\n");
        put.accept("--x\r\nContent-Disposition: form-data; name=\"dish\"\r\n\r\n양파볶음\r\n");
        put.accept("--x\r\nContent-Disposition: form-data; name=\"every\"\r\n\r\n" + every + "\r\n");
        put.accept("--x--\r\n");
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", owner)
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(),
            HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }

    @Test @Order(1) void packagedDefaultsTakeALongVideoAndHaveNoDailyLimitInPractice() throws Exception {
        assertEquals(201, post("u1", "/users", Map.of("nickname", "긴영상")).code());
        JsonNode st = get("u1", "/read/status").body();
        assertTrue(st.path("available").asBoolean());
        assertEquals(320, st.path("max_frames").asInt(), "READ_MAX_FRAMES default: 12 s gap x 320 frames = 64 minutes");
        assertEquals(3, st.path("sample_every").asInt());
        assertEquals(1_000_000, st.path("per_day").asInt(), "READ_PER_USER_DAY default");
        assertEquals(1_000_000, st.path("left_today").asInt(), "READ_TOTAL_DAY default is no tighter than the per-person one");
    }

    @Test @Order(2) void aSixtyFourMinuteVideoIsReadFromAllItsFramesInOneRequest() throws Exception {
        pictures.clear();
        // portrait phone frames: the tallest sheet the service builds (4 x 3 tiles of 448 x 796 = 1792 x 2388)
        Reply r = read("u1", FRAMES, EVERY, SECONDS, 36, 64);
        assertEquals(200, r.code(), String.valueOf(r.body()));
        assertTrue(r.body().path("ok").asBoolean(), String.valueOf(r.body()));
        assertEquals(FRAMES, r.body().path("readings").size(), "a row for each of the 320 frames");

        assertEquals(1, pictures.size(), "one model call looks at the frames");
        List<byte[]> sheets = pictures.get(0);
        assertEquals(27, sheets.size(), "12 frames to a sheet: ceil(320 / 12) pictures, far under the 600 the API takes");
        for (byte[] sheet : sheets) {
            var im = javax.imageio.ImageIO.read(new ByteArrayInputStream(sheet));
            assertNotNull(im, "every sheet is a readable picture");
            assertEquals(1792, im.getWidth());
            assertEquals(2388, im.getHeight());
            assertTrue(im.getWidth() <= MAX_SIDE && im.getHeight() <= MAX_SIDE, "more than 20 images in a request: each side must stay under " + MAX_SIDE + " px");
            assertTrue(sheet.length < 10 * 1024 * 1024, "the API takes up to 10 MB per picture");
        }

        UUID readId = UUID.fromString(r.body().path("read_id").asText());
        Map<String, Object> row = sql.queryForMap("SELECT frames, every_s, seconds, state FROM app_service.step_read WHERE id = ?", readId);
        assertEquals(FRAMES, row.get("frames"));
        assertEquals(EVERY, row.get("every_s"));
        assertEquals(SECONDS, row.get("seconds"));
        assertEquals("ok", row.get("state"));
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id = ? AND stage = 'read' AND ok", Integer.class, readId));
        assertEquals(999_999, get("u1", "/read/status").body().path("left_today").asInt(), "one reading used, the rest is still there");
    }

    @Test @Order(3) void landscapeFramesMakeFlatterSheetsOfTheSameCount() throws Exception {
        pictures.clear();
        Reply r = read("u1", FRAMES, EVERY, SECONDS, 64, 36);
        assertEquals(200, r.code(), String.valueOf(r.body()));
        List<byte[]> sheets = pictures.get(0);
        assertEquals(27, sheets.size());
        var im = javax.imageio.ImageIO.read(new ByteArrayInputStream(sheets.get(0)));
        assertEquals(1792, im.getWidth());
        assertEquals(756, im.getHeight());
    }

    @Test @Order(4) void oneFrameMoreOrOneSecondMoreOrAnOddGapIsRefusedBeforeAnythingIsSpent() throws Exception {
        long used = sql.queryForObject("SELECT count(*) FROM app_service.read_usage", Long.class);
        assertEquals(422, read("u1", FRAMES + 1, EVERY, SECONDS, 36, 64).code(), "321 frames");
        assertEquals(422, read("u1", FRAMES, EVERY, SECONDS + EVERY + 1, 36, 64).code(), "a video longer than 320 frames x 12 s + 12 s");
        assertEquals(422, read("u1", 10, 15, 150, 36, 64).code(), "15 s is not one of the gaps (3, 6, 9, 12)");
        assertEquals(used, sql.queryForObject("SELECT count(*) FROM app_service.read_usage", Long.class), "nothing was counted or sent to the model for a refused request");
    }

    @Test @Order(5) void aSixtyFourMinuteVideoStillFitsWhenAnyFrameCountBelowTheLimitIsSent() throws Exception {
        // the app sends fewer frames for a shorter video of the same length class (e.g. 40 minutes = 200 frames, one every 12 s)
        pictures.clear();
        Reply r = read("u1", 200, EVERY, 2400, 64, 36);
        assertEquals(200, r.code(), String.valueOf(r.body()));
        assertEquals(17, pictures.get(0).size(), "ceil(200 / 12)");
    }
}
