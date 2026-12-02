package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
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
 * 비회원 판독 (S15P31E109-554) end to end: real HTTP, Flyway up to V23, disposable PostgreSQL 16, a stand-in model.
 * A guest reads without logging in; the device, address and all-guests caps answer 429 with a code; members keep their
 * own count; nothing that could name the guest is stored, only keyed hashes.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class GuestReadIntegrationTest {
    static final String DEVICE_A = "guest-device-aaaaaaaa", DEVICE_B = "guest-device-bbbbbbbb", DEVICE_C = "guest-device-cccccccc";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}
    /** every prompt the fake model was given: the dish name the request carries must be in none of them (S15P31E109-938) */
    final List<String> prompts = new java.util.concurrent.CopyOnWriteArrayList<>();

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE guest_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/guest_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent",
            "--READ_PER_USER_DAY=2", "--READ_TOTAL_DAY=6", "--READ_GUEST_PER_DAY=1", "--READ_GUEST_PER_IP_DAY=2",
            "--READ_GUEST_TOTAL_DAY=3", "--READ_GUEST_SALT=test-salt");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            prompts.add(prompt);
            if (!images.isEmpty()) {
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < 30; t += 3) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t)
                    .append(",\"verb\":\"").append(t < 15 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, "claude-test");
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, "claude-test");
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":15},{\"step\":\"stir onion\",\"start\":15,\"end\":30}]}", 90, 40, 0, "claude-test");
        });
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply get(String path, Map<String, String> headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).GET();
        headers.forEach(b::header);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    Reply post(String path, Map<String, String> headers, byte[] body, String type) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", type).POST(HttpRequest.BodyPublishers.ofByteArray(body));
        headers.forEach(b::header);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    /** ten frames, one every 3 seconds, of a 30-second video */
    static byte[] frames() throws Exception {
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
        w.accept("--x\r\nContent-Disposition: form-data; name=\"dish\"\r\n\r\n양파볶음\r\n");
        w.accept("--x--\r\n");
        return body.toByteArray();
    }
    Reply guestRead(String device, String ip) throws Exception {
        return post("/read/guest/steps", Map.of("X-Guest-Id", device, "X-Real-IP", ip), frames(), "multipart/form-data; boundary=x");
    }
    Reply memberRead(String owner) throws Exception {
        return post("/read/steps", Map.of("X-Owner-Id", owner), frames(), "multipart/form-data; boundary=x");
    }

    @Test @Order(1) void aGuestReadsWithoutLoggingInAndOnlyHashesAreKept() throws Exception {
        Reply st = get("/read/guest/status", Map.of("X-Guest-Id", DEVICE_A, "X-Real-IP", "203.0.113.7"));
        assertEquals(200, st.code());
        assertTrue(st.body().path("available").asBoolean());
        assertEquals(1, st.body().path("left_today").asInt());
        assertEquals(2, st.body().path("member_per_day").asInt(), "the app can say how many a member gets");

        Reply r = guestRead(DEVICE_A, "203.0.113.7");
        assertEquals(200, r.code(), String.valueOf(r.body()));
        assertTrue(r.body().path("ok").asBoolean());
        String readId = r.body().path("read_id").asText();
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.step_read WHERE id = ?::uuid AND user_id IS NULL AND guest_key IS NOT NULL", Integer.class, readId));
        assertEquals(3, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE read_id = ?::uuid AND user_id IS NULL", Integer.class, readId));
        // nothing that names the guest: no device id, no address, only 64-hex keyed hashes
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE guest_key LIKE '%device%' OR guest_ip LIKE '%203.0.113%'", Integer.class));
        assertTrue(sql.queryForObject("SELECT guest_key FROM app_service.step_read WHERE id = ?::uuid", String.class, readId).matches("[0-9a-f]{64}"));
        assertEquals(0, get("/read/guest/status", Map.of("X-Guest-Id", DEVICE_A, "X-Real-IP", "203.0.113.7")).body().path("left_today").asInt());
        // S15P31E109-938: the request says "양파볶음", but a person may type any name; the reading, the recipe and the captions see only the video
        assertEquals(3, prompts.size(), "read, recipe, ko");
        for (String p : prompts) assertFalse(p.contains("양파볶음"), "the typed dish name reached a prompt");
        assertTrue(prompts.stream().anyMatch(p -> p.contains("Dish: unknown")), "the caption prompt keeps its slot, always unknown");
    }

    @Test @Order(2) void theDeviceAddressAndAllGuestsCapsSayWhy() throws Exception {
        Reply again = guestRead(DEVICE_A, "198.51.100.9");
        assertEquals(429, again.code(), "one a day per device, even from another address");
        assertEquals("guest_daily_limit", again.body().path("error").asText());
        assertEquals(2, again.body().path("member_per_day").asInt());

        assertEquals(200, guestRead(DEVICE_B, "203.0.113.7").code(), "a second device on the same address");
        Reply ipFull = guestRead(DEVICE_C, "203.0.113.7");
        assertEquals(429, ipFull.code(), "two a day per address");
        assertEquals("guest_daily_limit", ipFull.body().path("error").asText());

        assertEquals(200, guestRead(DEVICE_C, "198.51.100.9").code());   // the third guest reading today
        Reply allFull = guestRead("guest-device-dddddddd", "192.0.2.1");
        assertEquals(429, allFull.code(), "three a day for all guests together");
        assertEquals("guest_daily_limit", allFull.body().path("error").asText());
    }

    @Test @Order(3) void membersKeepTheirOwnCountAndTheServiceCap() throws Exception {
        assertEquals(201, post("/users", Map.of("X-Owner-Id", "m1"), json.writeValueAsBytes(Map.of("nickname", "회원")), "application/json").code());
        assertEquals(2, get("/read/status", Map.of("X-Owner-Id", "m1")).body().path("left_today").asInt(), "guest readings do not use a member's count");
        assertEquals(200, memberRead("m1").code());
        assertEquals(200, memberRead("m1").code());
        Reply over = memberRead("m1");
        assertEquals(429, over.code());
        assertEquals("user_daily_limit", over.body().path("error").asText());

        assertEquals(201, post("/users", Map.of("X-Owner-Id", "m2"), json.writeValueAsBytes(Map.of("nickname", "회원둘")), "application/json").code());
        Reply service = memberRead("m2");   // 3 guest + 2 member readings so far, total cap 6
        assertEquals(200, service.code());
        Reply full = memberRead("m2");
        assertEquals(429, full.code(), "the whole service stops at READ_TOTAL_DAY, guests counted");
        assertEquals("service_daily_limit", full.body().path("error").asText());
    }

    @Test @Order(4) void aGuestNeedsADeviceIdAndCannotTouchMemberData() throws Exception {
        assertEquals(400, get("/read/guest/status", Map.of()).code());
        assertEquals(400, get("/read/guest/status", Map.of("X-Guest-Id", "short")).code());
        assertEquals(401, get("/read/status", Map.of()).code(), "the member status still needs a login");
        // a guest reading cannot take a draft: no account owns it
        String guestRead = sql.queryForObject("SELECT id::text FROM app_service.step_read WHERE guest_key IS NOT NULL LIMIT 1", String.class);
        Reply draft = post("/reads/" + guestRead + "/draft", Map.of("X-Owner-Id", "m1"),
            json.writeValueAsBytes(Map.of("steps", java.util.List.of(Map.of("label", "양파 썰기", "start_s", 0, "end_s", 30)), "postprocess_version", "readsteps@test")), "application/json");
        assertEquals(404, draft.code(), String.valueOf(draft.body()));
    }
}
