package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayOutputStream;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import com.anthropic.core.JsonValue;
import com.anthropic.core.http.Headers;
import com.anthropic.errors.BadRequestException;
import com.anthropic.errors.InternalServerException;
import com.anthropic.errors.RateLimitException;
import com.anthropic.errors.UnauthorizedException;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-769: an outside service that refuses or fails is told to the person in plain words (by code) and to the admin (error_report), and the
 * Instagram link end is corrected in code. Real HTTP, Flyway and a disposable PostgreSQL; Anthropic, YouTube and Google's voice are stand-ins the test
 * controls (a model that throws the SDK's own exceptions, a local server for Google): no paid call and no real quota is spent.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ProviderFailureIntegrationTest {
    static final String ADMIN = "itest-admin-key";
    static final String TOKEN_KEY = Base64.getEncoder().encodeToString(new byte[32]);
    static final Headers NONE = Headers.builder().build();
    static final String NO_CREDIT = "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits.";

    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    HttpServer google;                                              // stands in for Google's text-to-speech and the YouTube upload
    final AtomicInteger ttsCalls = new AtomicInteger(), uploads = new AtomicInteger();
    volatile int ttsCode = 403, uploadCode = 403;
    volatile String ttsBody = "{\"error\":{\"code\":403,\"message\":\"This API method requires billing to be enabled.\",\"status\":\"PERMISSION_DENIED\"}}";
    volatile String uploadBody = ProviderIssueTest.QUOTA;
    final AtomicReference<RuntimeException> modelFails = new AtomicReference<>();   // what the stand-in model throws (null: it answers)
    volatile String failStage = null;                               // "recipe" or "ko": it throws only there (null: at every call)
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    @BeforeAll void start() throws Exception {
        google = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        google.createContext("/v1/text:synthesize", ex -> {
            ex.getRequestBody().readAllBytes(); ttsCalls.incrementAndGet();
            byte[] out = ttsBody.getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().add("Content-Type", "application/json"); ex.sendResponseHeaders(ttsCode, out.length); ex.getResponseBody().write(out); ex.close();
        });
        google.createContext("/upload", ex -> {
            ex.getRequestBody().readAllBytes(); uploads.incrementAndGet();
            byte[] out = uploadBody.getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().add("Content-Type", "application/json"); ex.sendResponseHeaders(uploadCode, out.length); ex.getResponseBody().write(out); ex.close();
        });
        google.start();
        String fake = "http://127.0.0.1:" + google.getAddress().getPort();

        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE provider_failure_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/provider_failure_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.admin-key=" + ADMIN, "--READ_ENABLED=true", "--ANTHROPIC_API_KEY=test-key-never-sent",
            "--READ_PER_USER_DAY=50", "--READ_TOTAL_DAY=500", "--GOOGLE_TTS_API_KEY=test-tts-key", "--GOOGLE_TTS_URL=" + fake,
            "--GOOGLE_PUBLISH_CLIENT_ID=id", "--GOOGLE_PUBLISH_CLIENT_SECRET=secret", "--PUBLISH_TOKEN_KEY=" + TOKEN_KEY);
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        app.getBean(GooglePublish.class).uploadUrl = fake + "/upload";
        StepReader reader = app.getBean(StepReader.class);
        String koHead = reader.ko.substring(0, 40);
        reader.useModel((images, prompt) -> {
            RuntimeException fail = modelFails.get();
            String stage = !images.isEmpty() ? "read" : prompt.contains(koHead) ? "ko" : "recipe";
            if (fail != null && (failStage == null || failStage.equals(stage))) throw fail;
            if (!images.isEmpty()) {   // the "read" stage
                StringBuilder rows = new StringBuilder();
                for (int t = 0; t < 30; t += 3) rows.append(rows.length() > 0 ? "," : "").append("{\"t\":").append(t).append(",\"verb\":\"").append(t < 15 ? "cut" : "stir").append("\",\"object\":\"onion\",\"desc\":\"d\"}");
                return new StepReader.Answer("{\"seconds\":[" + rows + "]}", 1200, 300, 0, "claude-test");
            }
            if (prompt.contains(koHead)) return new StepReader.Answer("{\"ko\":[\"양파 썰기\",\"양파 볶기\"]}", 80, 20, 0, "claude-test");
            return new StepReader.Answer("{\"steps\":[{\"step\":\"cut onion\",\"start\":0,\"end\":15},{\"step\":\"stir onion\",\"start\":15,\"end\":30}]}", 90, 40, 0, "claude-test");
        });
    }
    @AfterAll void stop() throws Exception {
        if (app != null) app.close();
        if (pg != null) pg.close();
        if (google != null) google.stop(0);
    }

    // ---------- helpers ----------
    UUID person(String owner) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/users")).header("Content-Type", "application/json").header("X-Owner-Id", owner)
            .POST(HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(Map.of("nickname", owner)))).build(), HttpResponse.BodyHandlers.discarding());
        assertEquals(201, r.statusCode());
        return sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
    }

    static byte[] jpeg(int w, int h, int shade) throws Exception {
        var im = new java.awt.image.BufferedImage(w, h, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var g = im.createGraphics(); g.setColor(new java.awt.Color(shade, 90, 200 - shade)); g.fillRect(0, 0, w, h); g.dispose();
        var bo = new ByteArrayOutputStream(); javax.imageio.ImageIO.write(im, "jpg", bo);
        return bo.toByteArray();
    }

    /** parts: {name, filename or null, content type or null, bytes} */
    HttpResponse<byte[]> multipart(String owner, String path, List<Object[]> parts) throws Exception {
        var body = new ByteArrayOutputStream();
        for (Object[] p : parts) {
            String disposition = "form-data; name=\"" + p[0] + "\"" + (p[1] == null ? "" : "; filename=\"" + p[1] + "\"");
            body.writeBytes(("--x\r\nContent-Disposition: " + disposition + "\r\n" + (p[2] == null ? "" : "Content-Type: " + p[2] + "\r\n") + "\r\n").getBytes(StandardCharsets.UTF_8));
            body.writeBytes((byte[]) p[3]); body.writeBytes("\r\n".getBytes(StandardCharsets.UTF_8));
        }
        body.writeBytes("--x--\r\n".getBytes(StandardCharsets.UTF_8));
        return client.send(HttpRequest.newBuilder(URI.create(base + path)).header("X-Owner-Id", owner).header("Content-Type", "multipart/form-data; boundary=x")
            .POST(HttpRequest.BodyPublishers.ofByteArray(body.toByteArray())).build(), HttpResponse.BodyHandlers.ofByteArray());
    }
    static Object[] field(String name, String value) { return new Object[] {name, null, null, value.getBytes(StandardCharsets.UTF_8)}; }

    /** POST /read/steps with ten frames, one every 3 seconds, of a 30-second video */
    HttpResponse<byte[]> read(String owner) throws Exception {
        var parts = new java.util.ArrayList<Object[]>();
        byte[] jpg = jpeg(64, 36, 60);
        for (int t = 0; t < 30; t += 3) { parts.add(field("t", String.valueOf(t))); parts.add(new Object[] {"image", "f" + t + ".jpg", "image/jpeg", jpg}); }
        parts.add(field("seconds", "30")); parts.add(field("dish", "양파볶음"));
        return multipart(owner, "/read/steps", parts);
    }

    JsonNode body(HttpResponse<byte[]> r) throws Exception { return json.readTree(r.body()); }

    int leftToday(String owner) throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/status")).header("X-Owner-Id", owner).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        return json.readTree(r.body()).path("left_today").asInt();
    }

    int rows(String where) { return sql.queryForObject("SELECT count(*) FROM app_service.error_report WHERE " + where, Integer.class); }

    JsonNode adminList() throws Exception {
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/admin/error-reports?days=7")).header("X-Admin-Key", ADMIN).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        assertEquals(200, r.statusCode());
        return json.readTree(r.body());
    }

    static BadRequestException noCredit() { return BadRequestException.builder().headers(NONE).body(ProviderIssueTest.error("invalid_request_error", NO_CREDIT)).build(); }
    static RateLimitException tooMany() { return RateLimitException.builder().headers(NONE).body(ProviderIssueTest.error("rate_limit_error", "rate limit")).build(); }
    static InternalServerException busy() { return InternalServerException.builder().statusCode(529).headers(NONE).body(ProviderIssueTest.error("overloaded_error", "Overloaded")).build(); }
    static UnauthorizedException badKey() { return UnauthorizedException.builder().headers(NONE).body(ProviderIssueTest.error("authentication_error", "invalid x-api-key")).build(); }

    // ---------- Anthropic ----------
    @Test @Order(1) void aReadingTheServiceRefusesTellsTheAppWhy() throws Exception {
        person("reader");
        int before = leftToday("reader");
        modelFails.set(noCredit());
        var r = read("reader");
        assertEquals(200, r.statusCode(), "the answer keeps its old shape, so an older app still says 'could not read it'");
        JsonNode b = body(r);
        assertFalse(b.get("ok").asBoolean());
        assertEquals("unread", b.get("reason").asText());
        assertEquals("anthropic", b.get("provider_error").get("provider").asText());
        assertEquals("billing", b.get("provider_error").get("kind").asText());
        assertEquals("provider_billing", b.get("provider_error").get("code").asText());
        assertEquals("AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요.", b.get("provider_error").get("message").asText());
        assertEquals("unread", sql.queryForObject("SELECT state FROM app_service.step_read ORDER BY read_at DESC LIMIT 1", String.class), "the reading's own state set is unchanged");
        assertEquals("provider_billing:BadRequestException", sql.queryForObject("SELECT error FROM app_service.read_usage WHERE stage = 'read' ORDER BY id DESC LIMIT 1", String.class));
        assertEquals(before - 1, leftToday("reader"), "unchanged by this work: a refused try is counted like any other (the place was reserved before Claude was asked)");
    }

    @Test @Order(2) void eachReasonGetsItsOwnCode() throws Exception {
        modelFails.set(tooMany());
        assertEquals("provider_rate_limited", body(read("reader")).get("provider_error").get("code").asText());
        modelFails.set(busy());
        assertEquals("provider_overloaded", body(read("reader")).get("provider_error").get("code").asText());
        modelFails.set(badKey());
        JsonNode auth = body(read("reader")).get("provider_error");
        assertEquals("provider_auth", auth.get("code").asText());
        assertEquals("AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요.", auth.get("message").asText());
        assertEquals(4, sql.queryForObject("SELECT count(*) FROM app_service.read_usage WHERE error LIKE 'provider\\_%'", Integer.class));
    }

    @Test @Order(3) void aServerErrorHasNoWordsAndABugOfOursIsNoProviderIssue() throws Exception {
        // a server error or a time-out is noted too, but has no words of its own: the app keeps "could not read it"
        modelFails.set(InternalServerException.builder().statusCode(500).headers(NONE).body(ProviderIssueTest.error("api_error", "Internal server error")).build());
        JsonNode oops = body(read("reader"));
        assertEquals("provider_unavailable", oops.get("provider_error").get("code").asText());
        assertEquals("", oops.get("provider_error").get("message").asText(), "no words of its own: the app keeps 'could not read it'");
        // a bug of ours is no outside service's doing: no provider_error, counted as always
        modelFails.set(new IllegalStateException("boom"));
        JsonNode bug = body(read("reader"));
        assertFalse(bug.get("ok").asBoolean());
        assertFalse(bug.has("provider_error"));
        assertEquals(0, rows("stage LIKE 'provider:anthropic:%' AND message LIKE '%boom%'"));
        modelFails.set(null);
        assertTrue(body(read("reader")).get("ok").asBoolean(), "and once the service answers again the reading works");
    }

    @Test @Order(4) void theAdminListGetsOneLinePerServiceAndKindNotOnePerPerson() throws Exception {
        assertEquals(1, rows("stage = 'provider:anthropic:billing'"), "the billing refusal was seen once");
        assertEquals(1, rows("stage = 'provider:anthropic:rate_limit'"));
        assertEquals(1, rows("stage = 'provider:anthropic:overloaded'"));
        assertEquals(1, rows("stage = 'provider:anthropic:auth'"));
        assertEquals(1, rows("stage = 'provider:anthropic:unavailable'"));
        // the same kind again right away adds nothing, whoever hits it
        person("second");
        modelFails.set(noCredit());
        assertEquals("provider_billing", body(read("second")).get("provider_error").get("code").asText(), "the person still hears about it");
        assertEquals(1, rows("stage = 'provider:anthropic:billing'"), "but the admin's list has one line for it inside the quiet time");
        // after the quiet time the next one is written again: the group's count and last time show how long it lasted
        sql.update("UPDATE app_service.error_report SET occurred_at = now() - interval '11 minutes' WHERE stage = 'provider:anthropic:billing'");
        read("second");
        assertEquals(2, rows("stage = 'provider:anthropic:billing'"));
        modelFails.set(null);

        JsonNode group = null;
        for (JsonNode g : adminList().get("groups")) if ("provider:anthropic:billing".equals(g.get("stage").asText())) group = g;
        assertNotNull(group, "the admin dashboard's list has the group");
        assertEquals("server", group.get("source").asText());
        assertEquals("read", group.get("feature").asText());
        assertEquals(400, group.get("http_status").asInt());
        assertEquals("ProviderFailure", group.get("error_class").asText());
        assertEquals(2, group.get("count").asInt());
        assertEquals("new", group.get("state").asText(), "a new group starts as 'new' until the admin marks it");
        assertTrue(group.get("message").asText().startsWith("Anthropic(AI 단계 나누기): 크레딧이 모자라거나 결제에 문제가 있어요"), group.get("message").asText());
        assertEquals("StepReader.call", group.get("location").asText());
        assertFalse(group.toString().contains("test-key-never-sent"), "no key anywhere");
    }

    // ---------- YouTube ----------
    void googleLink(UUID user) {
        sql.update("DELETE FROM app_service.publish_link WHERE user_id = ? AND provider = 'google'", user);
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'google', ?, '', now() + interval '1 hour', '1', 'https://x.blogspot.com/')",
            user, app.getBean(GooglePublish.class).seal("access-token"));
    }

    HttpResponse<byte[]> uploadShort(String owner, String mediaId) throws Exception {
        return multipart(owner, "/publish/google/youtube", List.of(field("title", "김치볶음밥"), field("media_id", mediaId)));
    }

    @Test @Order(5) void aFullUploadQuotaAnswers429WithItsOwnCodeAndIsNotedOnce() throws Exception {
        UUID user = person("uploader");
        googleLink(user);
        String media = "c".repeat(32);
        sql.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?, ?, 'video/mp4', ?)", media, user, new byte[] {0, 0, 0, 24, 'f', 't', 'y', 'p', 'i', 's', 'o', 'm', 0, 0, 0, 0});
        var r = uploadShort("uploader", media);
        assertEquals(429, r.statusCode());
        JsonNode b = body(r);
        assertEquals("youtube_quota", b.get("error").asText(), "the app reads this code (e.code)");
        assertEquals("오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요.", b.get("message").asText());
        assertEquals(1, uploads.get());
        assertEquals(1, rows("stage = 'provider:youtube:quota' AND feature = 'publish' AND http_status = 403 AND message LIKE 'YouTube 올리기: 오늘 올리기 한도를 다 썼어요%'"));
        assertEquals(0, rows("stage LIKE 'POST /api/app/v1/publish/google/youtube%'"), "the refusal is not noted a second time as a plain 4xx of the address");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.publish_post WHERE user_id = ?", Integer.class, user), "nothing was posted");

        uploadShort("uploader", media);
        assertEquals(2, uploads.get());
        assertEquals(1, rows("stage = 'provider:youtube:quota'"), "the second person to hit it adds no line inside the quiet time");

        // a refusal that is not about the quota keeps its old answer (502) and old note
        uploadBody = "{\"error\":{\"code\":403,\"errors\":[{\"reason\":\"forbidden\"}]}}";
        var other = uploadShort("uploader", media);
        assertEquals(502, other.statusCode());
        assertNotEquals("youtube_quota", body(other).path("error").asText());
        assertEquals(1, rows("stage = 'provider:youtube:quota'"));
        uploadBody = ProviderIssueTest.QUOTA;
    }

    // ---------- Google 음성 ----------
    @Test @Order(6) void aVoiceThatCannotBeMadeLeavesTheShortSilentTellsThePersonAndNotesWhyOnce() throws Exception {
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed to render the short");
        person("talker");
        var parts = new java.util.ArrayList<Object[]>(List.of(field("dish", "김치볶음밥"), field("label", "팬 달구기"), field("style", "retro"), field("voice", "on")));
        for (int i = 0; i < 4; i++) parts.add(new Object[] {"frame_0", "a" + i + ".jpg", "image/jpeg", jpeg(180, 320, 20 + i * 40)});
        int before = ttsCalls.get();
        var r = multipart("talker", "/publish/short", parts);
        assertEquals(200, r.statusCode(), "a short is made even when its voice is not");
        JsonNode b = body(r);
        assertFalse(b.get("voice").asBoolean());
        assertEquals("error", b.get("voice_status").asText());
        assertEquals("목소리를 만들지 못해 소리 없이 만들었어요", b.get("voice_notice").asText());
        assertTrue(ttsCalls.get() > before, "Google's stand-in was asked");
        assertEquals(1, rows("stage = 'provider:google_tts:billing' AND feature = 'short' AND http_status = 403 AND message LIKE 'Google 음성(TTS): 결제가%'"),
            "several lines failed for one reason: one line for the admin");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE ok = false AND error LIKE '% (billing)'", Integer.class), "the usage row says why too");

        // the person did not ask for a voice: nothing to say
        var quiet = new java.util.ArrayList<Object[]>(parts); quiet.removeIf(p -> "voice".equals(p[0])); quiet.add(field("voice", "off"));
        JsonNode q = body(multipart("talker", "/publish/short", quiet));
        assertEquals("off", q.get("voice_status").asText());
        assertEquals("", q.get("voice_notice").asText());
    }

    @Test @Order(7) void aBadLineIsNotTheServicesFaultAndLeavesNothingForTheAdmin() throws Exception {
        UUID user = person("picky");
        int before = rows("stage LIKE 'provider:google_tts:%'");
        ttsCode = 400; ttsBody = "{\"error\":{\"code\":400,\"message\":\"Invalid text\",\"status\":\"INVALID_ARGUMENT\"}}";
        var nar = app.getBean(ShortVoice.class).narrate(user, "speed", "", List.of("무슨 말인지 모를 줄"));
        assertEquals("error", nar.status());
        assertEquals("", nar.why());
        assertEquals(before, rows("stage LIKE 'provider:google_tts:%'"));
        ttsCode = 429; ttsBody = "{\"error\":{\"status\":\"RESOURCE_EXHAUSTED\"}}";
        var quota = app.getBean(ShortVoice.class).narrate(user, "speed", "", List.of("다른 줄"));
        assertEquals("error", quota.status());
        assertEquals("quota", quota.why());
        assertEquals(1, rows("stage = 'provider:google_tts:quota' AND http_status = 429"));
    }

    // ---------- Instagram: the end of a link ----------
    String insertLink = "INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, linked_at, expires_at, target_id, target_url) VALUES (?, ?, 'a', 'r', ?::timestamptz, ?::timestamptz, 't', 'u')";
    String endOf = "SELECT to_char(expires_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') FROM app_service.publish_link WHERE user_id = ?";

    @Test @Order(8) void theGuardedUpdatePullsAnInstagramEndBackToSixtyDaysOnlyWhenItIsLaterAndOnlyForInstagram() throws Exception {
        sql.update("DELETE FROM app_service.publish_link");
        UUID tenYears = person("ten-years"), later = person("sixty-one"), exact = person("exactly-sixty"), short58 = person("fifty-eight"), g = person("g-person"), n = person("n-person");
        sql.update(insertLink, tenYears, "instagram", "2026-11-03 07:05:15+00", "2036-10-31 07:05:15+00");   // the production row
        sql.update(insertLink, later, "instagram", "2026-11-03 07:05:15+00", "2027-01-03 07:05:15+00");      // 61 days
        sql.update(insertLink, exact, "instagram", "2026-11-03 07:05:15+00", "2027-01-02 07:05:15+00");      // exactly 60 days
        sql.update(insertLink, short58, "instagram", "2026-11-03 07:05:15+00", "2026-12-31 07:05:15+00");    // 58 days: what a new link stores now
        sql.update(insertLink, g, "google", "2026-11-03 07:05:15+00", "2036-10-31 07:05:15+00");
        sql.update(insertLink, n, "naver", "2026-11-03 07:05:15+00", "2036-10-31 07:05:15+00");

        InstagramPublish ig = app.getBean(InstagramPublish.class);
        assertEquals(2, ig.correctOldEnds(), "the ten-year row and the 61-day row");
        assertEquals("2027-01-02 07:05:15", sql.queryForObject(endOf, String.class, tenYears), "made 2026-11-03 + 60 days");
        assertEquals("2027-01-02 07:05:15", sql.queryForObject(endOf, String.class, later));
        assertEquals("2027-01-02 07:05:15", sql.queryForObject(endOf, String.class, exact), "already right: untouched");
        assertEquals("2026-12-31 07:05:15", sql.queryForObject(endOf, String.class, short58), "an earlier end is never pushed later");
        assertEquals("2036-10-31 07:05:15", sql.queryForObject(endOf, String.class, g), "google rows are not touched");
        assertEquals("2036-10-31 07:05:15", sql.queryForObject(endOf, String.class, n), "naver rows are not touched");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.publish_link WHERE user_id = ? AND access_enc = 'a' AND refresh_enc = 'r' AND target_id = 't' AND target_url = 'u' AND linked_at = '2026-11-03 07:05:15+00'", Integer.class, tenYears),
            "only the end changed: the sealed token, the target and the made time are as they were");
        assertEquals(0, ig.correctOldEnds(), "again: nothing left to change (it runs at every start)");
        ig.onReady();   // what the start-up does: a second run, and a failure here would only be logged
        assertEquals("2027-01-02 07:05:15", sql.queryForObject(endOf, String.class, tenYears));
        // it is run once the application is up: a bad row put in now is corrected by the same listener
        sql.update("UPDATE app_service.publish_link SET expires_at = '2036-10-31 07:05:15+00' WHERE user_id = ?", later);
        ig.onReady();
        assertEquals("2027-01-02 07:05:15", sql.queryForObject(endOf, String.class, later));
    }

    @Test @Order(9) void aRowNotCorrectedYetIsStillReadAsEndingWithin60Days_andOverHttpAnEndedLinkIsNotConnected() throws Exception {
        sql.update("DELETE FROM app_service.publish_link");
        // made 10 days ago, stored as ending in 3650 days (the production row, as long as nothing has corrected it): 50 days left, not 3640
        UUID old = person("uncorrected");
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, linked_at, expires_at, target_id, target_url) VALUES (?, 'instagram', 'a', '', now() - interval '10 days', now() - interval '10 days' + interval '3650 days', 'ig', '@cook')", old);
        var fifty = instagramStatus("uncorrected");
        assertTrue(fifty.get("connected").asBoolean());
        assertFalse(fifty.get("reconnect_soon").asBoolean());
        assertEquals(49, fifty.get("days_left").asInt(), "just under 50 days left (a few milliseconds have passed since it was made): not 3640");
        assertTrue(fifty.get("expires_at").asText().startsWith(java.time.LocalDate.now(java.time.ZoneOffset.UTC).plusDays(50).toString()), fifty.get("expires_at").asText());
        // made 61 days ago, stored as ending in 3650 days: ended a day ago, whatever the row says
        sql.update("UPDATE app_service.publish_link SET linked_at = now() - interval '61 days', expires_at = now() - interval '61 days' + interval '3650 days' WHERE user_id = ?", old);
        var ended = instagramStatus("uncorrected");
        assertFalse(ended.get("connected").asBoolean());
        assertTrue(ended.get("expired").asBoolean());
        // and posting agrees (428), instead of going out on a token Meta ended long ago
        var ig = app.getBean(InstagramPublish.class);
        var e = assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> ig.link(old));
        assertEquals(org.springframework.http.HttpStatus.PRECONDITION_REQUIRED, e.getStatusCode());

        // the status over HTTP for a link that really ended an hour ago, and one that ends in three days
        UUID user = person("status-person");
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'instagram', 'a', '', now() - interval '1 hour', 'ig', '@cook')", user);
        var anHourAgo = instagramStatus("status-person");
        assertFalse(anHourAgo.get("connected").asBoolean(), "an hour after the end it is no longer 'connected' (it used to be for a whole day)");
        assertTrue(anHourAgo.get("expired").asBoolean());
        assertEquals("@cook", anHourAgo.get("account").asText());
        sql.update("UPDATE app_service.publish_link SET expires_at = now() + interval '3 days 1 hour' WHERE user_id = ?", user);
        var soon = instagramStatus("status-person");
        assertTrue(soon.get("connected").asBoolean());
        assertFalse(soon.get("expired").asBoolean());
        assertTrue(soon.get("reconnect_soon").asBoolean());
        assertEquals(3, soon.get("days_left").asInt());
        assertFalse(soon.get("expires_at").asText().isBlank());
        assertFalse(instagramStatus("nobody-linked").get("expired").asBoolean(), "no link at all is not an ended link");
    }

    @Test @Order(11) void aRefusalAfterTheFramesWereReadIsToldToo_butOneThatOnlyCostTheKoreanNamesIsNot() throws Exception {
        person("late");
        failStage = "recipe"; modelFails.set(tooMany());
        JsonNode recipe = body(read("late"));
        assertFalse(recipe.get("ok").asBoolean(), "the frames were read but the steps were refused");
        assertEquals("empty", recipe.get("reason").asText(), "the reading's own state is what it always was");
        assertEquals("provider_rate_limited", recipe.get("provider_error").get("code").asText());
        // only the Korean names (the last call) refused: the steps are there, the reading is fine, and the app is not told of it
        failStage = "ko"; modelFails.set(busy());
        JsonNode ko = body(read("late"));
        assertTrue(ko.get("ok").asBoolean(), "the steps came out; only their Korean names are missing");
        assertFalse(ko.has("provider_error"));
        failStage = null; modelFails.set(null);
    }

    @Test @Order(10) void aTokenMetaRefusesEndsTheLinkSoTheSettingsScreenSaysSo() throws Exception {
        UUID user = person("meta-refuses");
        var ig = new InstagramPublish(sql, app.getBean(AppApi.class), null, "app", "secret", "cfg", "", TOKEN_KEY) {
            @Override String create(Link l, String form) { throw new TokenRefused(); }
        };
        sql.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'instagram', ?, '', now() + interval '30 days', 'ig1', '@cook')", user, ig.seal("token"));
        assertTrue(instagramStatus("meta-refuses").get("connected").asBoolean(), "30 days left on paper");
        var photo = new org.springframework.mock.web.MockMultipartFile("image", "p.jpg", "image/jpeg", jpeg(16, 16, 10));
        var e = assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> ig.carousel("meta-refuses", "맛있어요", null, List.of(photo), null));
        assertEquals(org.springframework.http.HttpStatus.PRECONDITION_REQUIRED, e.getStatusCode());
        JsonNode status = instagramStatus("meta-refuses");
        assertFalse(status.get("connected").asBoolean(), "Meta said no, so it is over now, not in 30 days");
        assertTrue(status.get("expired").asBoolean());
        assertEquals("@cook", status.get("account").asText());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.publish_link WHERE user_id = ? AND access_enc <> '' AND target_id = 'ig1'", Integer.class, user), "the row stays; only its end moved");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE user_id = ?", Integer.class, user), "and the photo kept for the post went again");
    }

    JsonNode instagramStatus(String owner) throws Exception {
        if (sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE owner_id = ?", Integer.class, owner) == 0) person(owner);
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/instagram/status")).header("X-Owner-Id", owner).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        assertEquals(200, r.statusCode());
        return json.readTree(r.body()).get("instagram");
    }
}
