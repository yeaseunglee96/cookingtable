package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.*;

import javax.imageio.ImageIO;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 둘러보기 서버 피드 (S15P31E109-912) end to end: real HTTP, Flyway V1~V53, disposable PostgreSQL 16, a stand-in for request-service's
 * original videos and the real ffmpeg on this computer (the conversion test is skipped when ffmpeg is not installed).
 * S15P31E109-971: the last two tests use a video of four 2 s colours, so the colour of a cover tells which second it was taken at.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class FeedIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String host, base;
    Path root, originals;
    FeedMediaWorker worker;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}
    /** upload id → (state, file) served by the stand-in request-service */
    final Map<UUID, Object[]> uploads = new HashMap<>();
    boolean ffmpeg;
    UUID goodUpload, portraitUpload, purgedUpload, brokenUpload;

    @BeforeAll void start() throws Exception {
        root = Files.createTempDirectory("feed-root");
        originals = Files.createTempDirectory("feed-originals");
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE feed_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/feed_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss",
            "--app.feed.root=" + root, "--app.feed.nice=false", "--app.feed.initial-delay-ms=3600000", "--app.feed.url-secret=itest-secret");
        host = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port");
        base = host + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        worker = app.getBean(FeedMediaWorker.class);
        worker.useSource(new FeedMediaWorker.Source() {
            public boolean configured() { return true; }
            public VideoStore.Upload describe(UUID id) {
                Object[] u = uploads.get(id);
                if (u == null) throw new VideoStore.Gone("no such upload");
                try {
                    Path f = (Path) u[1];
                    return new VideoStore.Upload(id, "x", (String) u[0], Files.size(f), sha(Files.readAllBytes(f)));
                } catch (IOException e) { throw new IllegalStateException(e); }
            }
            public String download(UUID id, Path target, long size) throws IOException {
                Files.copy((Path) uploads.get(id)[1], target);
                return sha(Files.readAllBytes(target));
            }
        });
        try { ffmpeg = new ProcessBuilder("ffmpeg", "-version").redirectErrorStream(true).start().waitFor() == 0; }
        catch (IOException e) { ffmpeg = false; }
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    static String sha(byte[] b) throws IllegalStateException {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b)); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    HttpResponse<byte[]> raw(String url, String range) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(host + url)).GET();
        if (range != null) b.header("Range", range);
        return client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
    }

    void ff(String... args) throws Exception {
        List<String> cmd = new ArrayList<>(List.of("ffmpeg", "-nostdin", "-loglevel", "error", "-y"));
        cmd.addAll(List.of(args));
        Process p = new ProcessBuilder(cmd).redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertEquals(0, p.waitFor(), out);
    }

    /** a record whose AI split ran on the server: step_read, step_revision 1 and the binding to its original upload */
    UUID analysed(String owner, String clientId, String dish, double seconds, UUID upload, int steps) throws Exception {
        StringBuilder st = new StringBuilder("[");
        for (int i = 0; i < steps; i++) st.append(i > 0 ? "," : "").append("{\"label\":\"단계").append(i + 1).append("\",\"start_s\":").append(i).append(",\"end_s\":").append(i + 1).append("}");
        return analysed(owner, clientId, dish, seconds, upload, st + "]");
    }

    /** the same with the AI's steps given as JSON, [{label,start_s,end_s}] */
    UUID analysed(String owner, String clientId, String dish, double seconds, UUID upload, String stepsJson) throws Exception {
        assertEquals(200, http(owner, "PUT", "/records/" + clientId, Map.of("dish", dish, "recorded_on", "2026-11-16", "duration_s", seconds)).code());
        UUID user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        UUID record = sql.queryForObject("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ?", UUID.class, user, clientId);
        UUID read = UUID.randomUUID();
        sql.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,'fixture','fixture','medium','fixture-v1',?,10,10,1,'ok',now())",
            read, user, clientId, "0".repeat(64));
        sql.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,'server-original-v1',?)",
            read, stepsJson, "3".repeat(64), clientId);
        sql.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id) VALUES (?,1,'server-original',?::jsonb,0,?)", record, stepsJson, read);
        Object[] u = uploads.get(upload);
        String sha = u == null ? "1".repeat(64) : sha(Files.readAllBytes((Path) u[1]));
        sql.update("INSERT INTO app_service.analysis_result_binding(request_id,source_upload_id,owner_id,source_sha256,record_id,read_id,artifact_sha256) VALUES (?,?,?,?,?,?,?)",
            UUID.randomUUID(), upload, owner, sha, record, read, "2".repeat(64));
        return record;
    }

    List<JsonNode> all(String owner, String sort, String q, int limit) throws Exception {
        List<JsonNode> out = new ArrayList<>();
        String cursor = null;
        for (int page = 0; page < 50; page++) {
            String path = "/feed/videos?limit=" + limit + "&sort=" + sort + (q == null ? "" : "&q=" + URLEncoder.encode(q, StandardCharsets.UTF_8))
                + (cursor == null ? "" : "&cursor=" + cursor);
            Reply r = http(owner, "GET", path, null);
            assertEquals(200, r.code(), String.valueOf(r.body()));
            r.body().path("items").forEach(out::add);
            if (r.body().path("next_cursor").isNull()) return out;
            cursor = r.body().path("next_cursor").asText();
        }
        fail("too many pages");
        return out;
    }

    static List<String> ids(List<JsonNode> items) { List<String> l = new ArrayList<>(); items.forEach(i -> l.add(i.path("id").asText())); return l; }

    @Test @Order(1) void onlyLoggedInMembersSeeTheFeed() throws Exception {
        assertEquals(401, http(null, "GET", "/feed/videos", null).code());
        Reply r = http("stranger", "GET", "/feed/videos", null);
        assertEquals(403, r.code());
        assertEquals("not_registered", r.body().path("error").asText());
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리하는곰")).code());
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "볶음장인")).code());
        assertEquals(201, http("u3", "POST", "/users", Map.of("nickname", "세번째")).code());
        r = http("u1", "GET", "/feed/videos", null);
        assertEquals(200, r.code());
        assertEquals(0, r.body().path("items").size());
        assertTrue(r.body().path("next_cursor").isNull());
    }

    @Test @Order(2) void theWorkerConvertsOriginalsAndSeedsTeamVideos() throws Exception {
        assumeTrue(ffmpeg, "ffmpeg is not installed on this computer");
        Path land = originals.resolve("land.mp4"), port = originals.resolve("port.mov"), broken = originals.resolve("broken.mp4");
        ff("-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=3", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", land.toString());
        ff("-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", port.toString());
        Files.write(broken, "this is not a video".getBytes(StandardCharsets.UTF_8));
        goodUpload = UUID.randomUUID(); portraitUpload = UUID.randomUUID(); purgedUpload = UUID.randomUUID(); brokenUpload = UUID.randomUUID();
        uploads.put(goodUpload, new Object[] { "finalized", land });
        uploads.put(portraitUpload, new Object[] { "finalized", port });
        uploads.put(purgedUpload, new Object[] { "purged", land });
        uploads.put(brokenUpload, new Object[] { "finalized", broken });
        analysed("u2", "r-good", "김치 볶음밥", 3, goodUpload, 4);
        analysed("u2", "r-port", "계란말이", 2, portraitUpload, 2);
        analysed("u2", "r-purged", "사라진 요리", 3, purgedUpload, 3);
        analysed("u2", "r-broken", "깨진 영상", 3, brokenUpload, 3);
        // the evaluation-only record never enters the feed
        UUID evalRecord = analysed("u2", "r-eval", "평가 요리", 3, goodUpload, 3);
        sql.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('feed-itest','v1',100,10000,now()-interval '1 day',now()+interval '1 day','recruitment_only',now()+interval '2 days')");
        sql.update("INSERT INTO app_service.evaluation_record(record_id, campaign_id) VALUES (?, 'feed-itest')", evalRecord);

        // team videos: only the one whose files are on the server is added
        Files.createDirectories(root.resolve("team"));
        Files.copy(land, root.resolve("team/03c4a9ca.mp4"));
        ff("-i", land.toString(), "-frames:v", "1", root.resolve("team/03c4a9ca.jpg").toString());
        assertEquals(1, worker.seedTeam());
        assertEquals(0, worker.seedTeam(), "seeding twice adds nothing");
        assertEquals(4, worker.register());
        assertEquals(0, worker.register(), "registering twice adds nothing");
        while (worker.transcodeNext()) { /* one at a time until nothing waits */ }
        Map<String, Map<String, Object>> by = new HashMap<>();
        for (var r : sql.queryForList("SELECT client_id, media_state, attempts, remove_reason, portrait, id FROM app_service.feed_item WHERE source = 'record'"))
            by.put((String) r.get("client_id"), r);
        assertEquals("ready", by.get("r-good").get("media_state"));
        assertEquals(false, by.get("r-good").get("portrait"));
        assertEquals("ready", by.get("r-port").get("media_state"));
        assertEquals(true, by.get("r-port").get("portrait"));
        assertEquals("removed", by.get("r-purged").get("media_state"));
        assertEquals("source_purged", by.get("r-purged").get("remove_reason"));
        assertEquals("failed", by.get("r-broken").get("media_state"));
        assertEquals(3, by.get("r-broken").get("attempts"), "three tries, then it stops");
        assertFalse(by.containsKey("r-eval"));
        // the 360p copy really is 360 on its shorter side and starts like an mp4
        Path copy = root.resolve(by.get("r-good").get("id") + ".mp4");
        byte[] head = Arrays.copyOf(Files.readAllBytes(copy), 12);
        assertEquals("ftyp", new String(head, 4, 4, StandardCharsets.US_ASCII));
        Process p = new ProcessBuilder("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", copy.toString()).start();
        assertEquals("640x360", new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip());
        Path pcopy = root.resolve(by.get("r-port").get("id") + ".mp4");
        p = new ProcessBuilder("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", pcopy.toString()).start();
        assertEquals("360x640", new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip());
        try (var files = Files.list(root.resolve(".work"))) { assertEquals(0, files.count(), "no original is left behind"); }
    }

    @Test @Order(3) void pagesCoverEveryItemOnceForEverySort() throws Exception {
        assumeTrue(ffmpeg, "needs the converted items");
        // more ready items so that there are several pages (their files are not needed for listing)
        for (int i = 0; i < 9; i++) analysed(i % 2 == 0 ? "u3" : "u2", "r-more" + i, (i % 3 == 0 ? "된장 찌개 " : "볶음 우동 ") + i, 10 + (i % 4), UUID.randomUUID(), 1 + i % 5);
        worker.register();
        sql.update("UPDATE app_service.feed_item SET media_state = 'ready' WHERE client_id LIKE 'r-more%'");
        String teamKey = "f03c4a9ca";
        UUID u1 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u1'", UUID.class);
        sql.update("INSERT INTO app_service.follow(user_id, card_key) VALUES (?, ?)", u1, teamKey);
        String good = sql.queryForObject("SELECT card_key FROM app_service.feed_item WHERE client_id = 'r-good'", String.class);
        UUID u3 = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'u3'", UUID.class);
        sql.update("INSERT INTO app_service.follow(user_id, card_key) VALUES (?, ?), (?, ?)", u1, good, u3, good);

        List<JsonNode> once = all("u1", "base", null, 50);
        assertEquals(12, once.size(), "2 converted + 9 more + 1 team");
        for (String sort : List.of("base", "recent", "steps", "short", "popular")) {
            List<JsonNode> paged = all("u1", sort, null, 2);
            List<String> got = ids(paged);
            assertEquals(new HashSet<>(ids(once)), new HashSet<>(got), sort);
            assertEquals(got.size(), new HashSet<>(got).size(), sort + ": no item twice");
            for (int i = 1; i < paged.size(); i++) {
                JsonNode a = paged.get(i - 1), b = paged.get(i);
                switch (sort) {
                    case "steps" -> assertTrue(a.path("step_count").asInt() >= b.path("step_count").asInt());
                    case "short" -> assertTrue(a.path("duration").asDouble() <= b.path("duration").asDouble());
                    case "popular" -> assertTrue(a.path("follow_count").asLong() >= b.path("follow_count").asLong());
                    default -> { }
                }
            }
        }
        List<JsonNode> popular = all("u1", "popular", null, 50);
        assertEquals(good, popular.get(0).path("id").asText());
        assertEquals(2, popular.get(0).path("follow_count").asInt());
        // the team video keeps its old key, name and steps; it comes last by upload time
        JsonNode team = once.get(once.size() - 1);
        assertEquals(teamKey, team.path("id").asText());
        assertEquals("박재현", team.path("by").asText());
        assertTrue(team.path("team").asBoolean());
        assertEquals("청경채 볶음", team.path("dish").asText());
        assertEquals(7, team.path("step_count").asInt());
        assertEquals("웍 달구기", team.path("steps").get(0).path("label").asText());
        assertEquals(1, team.path("follow_count").asInt());
        JsonNode g = once.stream().filter(i -> i.path("id").asText().equals(good)).findFirst().orElseThrow();
        assertEquals("볶음장인", g.path("by").asText());
        assertEquals(4, g.path("step_count").asInt());
        assertEquals(0.0, g.path("steps").get(0).path("start").asDouble());
        assertEquals("단계1", g.path("steps").get(0).path("label").asText());
        assertFalse(g.path("mine").asBoolean());
        assertFalse(g.path("team").asBoolean());
        assertTrue(g.path("video_url").asText().startsWith("/api/app/v1/feed/media/" + good + ".mp4?exp="));
        assertFalse(g.has("user_id") || g.has("owner_id") || g.has("record_id"), "no account or record ids");
        assertTrue(all("u2", "base", null, 50).stream().filter(i -> i.path("id").asText().equals(good)).findFirst().orElseThrow().path("mine").asBoolean());

        // search ignores spaces and case; a cursor of another search is refused
        List<JsonNode> found = all("u1", "base", "볶음 우동", 2);
        assertEquals(6, found.size());
        found.forEach(i -> assertTrue(i.path("dish").asText().startsWith("볶음 우동")));
        assertEquals(3, all("u1", "base", "된장찌개", 50).size());
        assertEquals(0, all("u1", "base", "100%_", 50).size(), "% and _ are plain letters");
        Reply first = http("u1", "GET", "/feed/videos?limit=2&sort=base", null);
        String cur = first.body().path("next_cursor").asText();
        assertEquals("cursor_mismatch", http("u1", "GET", "/feed/videos?limit=2&sort=steps&cursor=" + cur, null).body().path("error").asText());
        assertEquals("cursor_mismatch", http("u1", "GET", "/feed/videos?limit=2&sort=base&q=x&cursor=" + cur, null).body().path("error").asText());
        assertEquals("bad_cursor", http("u1", "GET", "/feed/videos?cursor=%21%21", null).body().path("error").asText());
        assertEquals(400, http("u1", "GET", "/feed/videos?limit=51", null).code());
        assertEquals(400, http("u1", "GET", "/feed/videos?sort=name", null).code());
        assertEquals(400, http("u1", "GET", "/feed/videos?q=" + "가".repeat(31), null).code());
    }

    JsonNode itemOf(String owner, String key) throws Exception {
        return all(owner, "base", null, 50).stream().filter(i -> i.path("id").asText().equals(key)).findFirst().orElse(null);
    }

    @Test @Order(4) void mediaNeedsAValidSignatureAndAnswersRanges() throws Exception {
        assumeTrue(ffmpeg, "needs the converted items");
        String good = sql.queryForObject("SELECT card_key FROM app_service.feed_item WHERE client_id = 'r-good'", String.class);
        JsonNode g = itemOf("u1", good);
        var whole = raw(g.path("video_url").asText(), null);
        assertEquals(200, whole.statusCode());
        assertEquals("video/mp4", whole.headers().firstValue("content-type").orElse(""));
        assertTrue(whole.headers().firstValue("cache-control").orElse("").contains("private"));
        var part = raw(g.path("video_url").asText(), "bytes=0-99");
        assertEquals(206, part.statusCode());
        assertEquals(100, part.body().length);
        assertEquals("bytes 0-99/" + whole.body().length, part.headers().firstValue("content-range").orElse(""));
        var cover = raw(g.path("cover_url").asText(), null);
        assertEquals(200, cover.statusCode());
        assertEquals("image/jpeg", cover.headers().firstValue("content-type").orElse(""));
        // team video file
        assertEquals(200, raw(itemOf("u1", "f03c4a9ca").path("video_url").asText(), null).statusCode());
        // a forged signature, another item's signature, an expired address, no signature
        String url = g.path("video_url").asText();
        assertEquals(403, raw(url.substring(0, url.length() - 3) + "AAA", null).statusCode());
        assertEquals(403, raw(url.replace(".mp4?", ".jpg?"), null).statusCode());
        FeedApi api = app.getBean(FeedApi.class);
        long past = java.time.Instant.now().getEpochSecond() - 1;
        assertEquals(403, raw(api.url(good, "mp4", past), null).statusCode());
        assertEquals(403, raw("/api/app/v1/feed/media/" + good + ".mp4", null).statusCode());
        assertEquals(404, raw(api.url("nosuchkey", "mp4", past + 600), null).statusCode());
    }

    @Test @Order(5) void theOwnerHidesAndShowsTheirRecord() throws Exception {
        assumeTrue(ffmpeg, "needs the converted items");
        String good = sql.queryForObject("SELECT card_key FROM app_service.feed_item WHERE client_id = 'r-good'", String.class);
        String url = itemOf("u1", good).path("video_url").asText();
        Reply st = http("u2", "GET", "/records/r-good/feed", null);
        assertTrue(st.body().path("visible").asBoolean());
        assertEquals("ready", st.body().path("state").asText());
        assertEquals("none", http("u2", "GET", "/records/r-unknown/feed", null).body().path("state").asText());
        assertEquals("none", http("u2", "GET", "/records/r-broken/feed", null).body().path("state").asText());
        Reply off = http("u2", "PUT", "/records/r-good/feed", Map.of("visible", false));
        assertEquals(200, off.code());
        assertFalse(off.body().path("visible").asBoolean());
        assertNull(itemOf("u1", good), "hidden right away");
        assertNull(itemOf("u2", good), "also from the owner's own feed");
        assertEquals(403, raw(url, null).statusCode(), "an address handed out before stops working");
        assertFalse(http("u2", "GET", "/records/r-good/feed", null).body().path("visible").asBoolean());
        assertEquals(200, http("u2", "PUT", "/records/r-good/feed", Map.of("visible", false)).code(), "asking again is fine");
        assertEquals(200, http("u2", "PUT", "/records/r-good/feed", Map.of("visible", true)).code());
        assertNotNull(itemOf("u1", good));
        assertEquals(200, raw(url, null).statusCode());
        assertEquals(2, sql.queryForObject("SELECT count(*) FROM app_service.feed_visibility_event WHERE client_id = 'r-good'", Integer.class), "history kept");
        // a choice made before the record exists on the server is kept
        assertEquals(200, http("u3", "PUT", "/records/r-later/feed", Map.of("visible", false)).code());
        assertFalse(http("u3", "GET", "/records/r-later/feed", null).body().path("visible").asBoolean());
        assertEquals(400, http("u2", "PUT", "/records/r-good/feed", Map.of()).code());
        assertEquals(401, http("stranger", "PUT", "/records/r-good/feed", Map.of("visible", false)).code());
    }

    @Test @Order(6) void anAdminHidesAndUnhides() throws Exception {
        assumeTrue(ffmpeg, "needs the converted items");
        String port = sql.queryForObject("SELECT card_key FROM app_service.feed_item WHERE client_id = 'r-port'", String.class);
        assertEquals(403, http("u1", "POST", "/admin/feed/" + port + "/hide", Map.of("reason", "x")).code());
        assertEquals(403, http("u1", "GET", "/admin/feed", null).code());
        Reply list = http("boss", "GET", "/admin/feed?state=ready", null);
        assertEquals(200, list.code());
        assertTrue(list.body().path("items").size() >= 3);
        assertEquals(200, http("boss", "POST", "/admin/feed/" + port + "/hide", Map.of("reason", "얼굴이 보임")).code());
        assertNull(itemOf("u1", port));
        Reply hidden = http("boss", "GET", "/admin/feed?state=hidden", null);
        assertEquals(1, hidden.body().path("items").size());
        assertEquals("얼굴이 보임", hidden.body().path("items").get(0).path("admin_hidden_reason").asText());
        assertEquals("admin:boss", hidden.body().path("items").get(0).path("admin_hidden_by").asText());
        assertEquals(200, http("boss", "POST", "/admin/feed/" + port + "/unhide", null).code());
        assertNotNull(itemOf("u1", port));
        assertEquals(404, http("boss", "POST", "/admin/feed/nosuch/hide", Map.of()).code());
        assertEquals(400, http("boss", "GET", "/admin/feed?state=odd", null).code());
    }

    @Test @Order(7) void deletingARecordOrAnAccountRemovesItAtOnce() throws Exception {
        assumeTrue(ffmpeg, "needs the converted items");
        Map<String, Object> good = sql.queryForMap("SELECT id, card_key FROM app_service.feed_item WHERE client_id = 'r-good'");
        String key = (String) good.get("card_key");
        String url = itemOf("u1", key).path("video_url").asText();
        assertEquals(204, http("u2", "DELETE", "/records/r-good", null).code());
        assertNull(itemOf("u1", key), "gone from the list before any sweep");
        assertEquals(403, raw(url, null).statusCode());
        assertEquals("none", http("u2", "GET", "/records/r-good/feed", null).body().path("state").asText());
        assertEquals(410, http("u2", "PUT", "/records/r-good/feed", Map.of("visible", true)).code());
        assertTrue(Files.exists(root.resolve(good.get("id") + ".mp4")));
        assertTrue(worker.cleanup() >= 1);
        assertFalse(Files.exists(root.resolve(good.get("id") + ".mp4")), "the 360p copy is deleted");
        assertFalse(Files.exists(root.resolve(good.get("id") + ".jpg")), "and its cover");
        assertEquals("record_deleted", sql.queryForObject("SELECT remove_reason FROM app_service.feed_item WHERE id = ?", String.class, good.get("id")));
        assertEquals(0, worker.register(), "a deleted record is not registered again");

        // an account blocked by the login service's deletion worker (owner_tombstone) disappears at once too
        int before = all("u1", "base", null, 50).size();
        long u3items = all("u1", "base", null, 50).stream().filter(i -> i.path("by").asText().equals("세번째")).count();
        assertTrue(u3items > 0);
        sql.update("INSERT INTO app_service.owner_tombstone(owner_id) VALUES ('u3')");
        assertEquals(before - u3items, all("u1", "base", null, 50).size());
        worker.cleanup();
        assertEquals((int) u3items, sql.queryForObject("SELECT count(*) FROM app_service.feed_item WHERE remove_reason = 'account_deleted'", Integer.class));
    }

    // ---------- S15P31E109-971: the cover is the last step's scene ----------

    /** an 8 s video of four 2 s colours (red 0-2, green 2-4, blue 4-6, yellow 6-8 s): the colour of a cover tells which second it was taken at */
    Path colours() throws Exception {
        Path p = originals.resolve("colours.mp4");
        if (!Files.exists(p)) ff("-f", "lavfi", "-i", "color=c=0xFF0000:s=320x240:r=30:d=2", "-f", "lavfi", "-i", "color=c=0x00FF00:s=320x240:r=30:d=2",
            "-f", "lavfi", "-i", "color=c=0x0000FF:s=320x240:r=30:d=2", "-f", "lavfi", "-i", "color=c=0xFFFF00:s=320x240:r=30:d=2",
            "-filter_complex", "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,format=yuv420p", "-c:v", "libx264", p.toString());
        return p;
    }

    /** "red", "green", "blue" or "yellow" for the middle of a cover picture (anything else is named by its values) */
    static String colourOf(Path jpg) throws IOException {
        var img = ImageIO.read(jpg.toFile());
        int rgb = img.getRGB(img.getWidth() / 2, img.getHeight() / 2), r = rgb >> 16 & 255, g = rgb >> 8 & 255, b = rgb & 255;
        boolean hiR = r > 160, hiG = g > 160, hiB = b > 160;
        if (hiR && hiG && !hiB) return "yellow";
        if (hiR && !hiG && !hiB) return "red";
        if (hiG && !hiR && !hiB) return "green";
        if (hiB && !hiR && !hiG) return "blue";
        return "other " + r + "," + g + "," + b;
    }

    /**
     * a record on the colours video with these AI steps (and a person's edit as the next revision when given), registered and converted;
     * returns its feed_item row. The record says it is {@code seconds} long, which need not be what the file is.
     */
    Map<String, Object> converted(String clientId, double seconds, String aiSteps, String editedSteps) throws Exception {
        UUID upload = UUID.randomUUID();
        uploads.put(upload, new Object[] { "finalized", colours() });
        analysed("u2", clientId, "표지 " + clientId, seconds, upload, aiSteps);
        if (editedSteps != null)
            assertEquals(201, http("u2", "POST", "/records/" + clientId + "/steps", Map.of("base_revision", 1, "analyzer", "app-edit", "steps", json.readTree(editedSteps))).code());
        assertEquals(1, worker.register(), "only this record was waiting");
        assertTrue(worker.transcodeNext());
        Map<String, Object> item = sql.queryForMap("SELECT id, card_key, record_id, source_upload_id, media_state FROM app_service.feed_item WHERE client_id = ?", clientId);
        assertEquals("ready", item.get("media_state"), clientId);
        return item;
    }

    String coverColour(Map<String, Object> item) throws IOException { return colourOf(root.resolve(item.get("id") + ".jpg")); }

    static final String THREE_STEPS = "[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":3},{\"label\":\"볶기\",\"start_s\":3,\"end_s\":6},{\"label\":\"담기\",\"start_s\":6,\"end_s\":8}]";

    @Test @Order(8) void theCoverIsTheLastStepsSceneNotTheFirstSecond() throws Exception {
        assumeTrue(ffmpeg, "ffmpeg is not installed on this computer");
        // the last step is 6-8 s and its key moment 7.2 s is in the yellow part; the old rule (1 s) gave red
        assertEquals("yellow", coverColour(converted("r-cover-last", 8, THREE_STEPS, null)));
        // the steps are the LATEST revision: after the person's edit the last step is 2-4 s, 3.2 s is green
        assertEquals("green", coverColour(converted("r-cover-edit", 8, THREE_STEPS,
            "[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":2,\"edited\":true},{\"label\":\"담기\",\"start_s\":2,\"end_s\":4,\"edited\":true}]")));
        // a last step that ends past the video (a person's edit may end 1 s after it, StepBounds): its moment 8.52 s is not in the video, so the old 1 s (red)
        assertEquals("red", coverColour(converted("r-cover-past", 8, "[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":4},{\"label\":\"담기\",\"start_s\":7.8,\"end_s\":9}]", null)));
        // the record says 20 s but the file has 8: the moment 16 s has no picture. ffmpeg answers with an error or an empty file, by its version; either way 1 s follows
        assertEquals("red", coverColour(converted("r-cover-short", 20, "[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":10},{\"label\":\"담기\",\"start_s\":10,\"end_s\":20}]", null)));
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.feed_item WHERE media_state IN ('pending', 'failed') AND client_id LIKE 'r-cover-%'", Integer.class));
        try (var files = Files.list(root.resolve(".work"))) { assertEquals(0, files.count(), "no original is left behind"); }
    }

    /** the statement of deploy/FEED_20261117.md, section 7; %s are the card keys the operator looked at */
    static final String REDO = """
        UPDATE app_service.feed_item f
           SET media_state = 'pending', attempts = 0, media_error = NULL
         WHERE f.source = 'record' AND f.media_state = 'ready' AND f.removed_at IS NULL
           AND f.card_key IN (%s)
           AND EXISTS (SELECT 1 FROM app_service.record_video v
                        WHERE v.upload_id = f.source_upload_id AND v.purged_at IS NULL)""";

    @Test @Order(9) void anOlderCoverIsRedoneWhenItsItemIsPutBackToPending() throws Exception {
        assumeTrue(ffmpeg, "ffmpeg is not installed on this computer");
        String cols = "id, card_key, record_id, source_upload_id";
        Map<String, Object> kept = sql.queryForMap("SELECT " + cols + " FROM app_service.feed_item WHERE client_id = 'r-cover-last'");
        Map<String, Object> purged = sql.queryForMap("SELECT " + cols + " FROM app_service.feed_item WHERE client_id = 'r-cover-past'");
        Map<String, Object> unknown = sql.queryForMap("SELECT " + cols + " FROM app_service.feed_item WHERE client_id = 'r-cover-short'");
        // a copy made before S15P31E109-971 has the 1 s picture for its cover
        Path jpg = root.resolve(kept.get("id") + ".jpg");
        ff("-ss", "1", "-i", colours().toString(), "-frames:v", "1", jpg.toString());
        assertEquals("red", colourOf(jpg));
        // the original of the first is still kept, the second one's was purged (delivered 30 days ago), the third has no record_video row at all
        sql.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at) VALUES (?,?,1,?,now())", kept.get("source_upload_id"), kept.get("record_id"), "a".repeat(64));
        sql.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purged_at,purge_reason) VALUES (?,?,1,?,clock_timestamp(),'delivered_30d')",
            purged.get("source_upload_id"), purged.get("record_id"), "b".repeat(64));
        String keys = "'" + kept.get("card_key") + "', '" + purged.get("card_key") + "', '" + unknown.get("card_key") + "'";
        assertEquals(1, sql.update(REDO.formatted(keys)), "only the item whose original is known to be kept is put back");
        String state = "SELECT media_state FROM app_service.feed_item WHERE id = ?";
        assertEquals("pending", sql.queryForObject(state, String.class, kept.get("id")));
        assertEquals("ready", sql.queryForObject(state, String.class, purged.get("id")));
        assertEquals("ready", sql.queryForObject(state, String.class, unknown.get("id")));
        assertNull(itemOf("u1", (String) kept.get("card_key")), "out of the list while it is redone");
        assertNotNull(itemOf("u1", (String) purged.get("card_key")));
        assertTrue(worker.transcodeNext());
        assertFalse(worker.transcodeNext(), "nothing else was put back");
        assertEquals("ready", sql.queryForObject(state, String.class, kept.get("id")));
        assertEquals("yellow", colourOf(jpg), "the cover is the last step's scene now");
        assertEquals(1, sql.queryForObject("SELECT attempts FROM app_service.feed_item WHERE id = ?", Integer.class, kept.get("id")));
        assertNotNull(itemOf("u1", (String) kept.get("card_key")), "back in the list");
        assertEquals("red", coverColour(purged), "the one that was not put back keeps its cover");
    }
}
