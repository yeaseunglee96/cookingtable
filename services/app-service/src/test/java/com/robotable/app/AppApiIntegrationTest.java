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

/** Real HTTP + Flyway migration + disposable PostgreSQL 16. No model calls, no shared DB. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class AppApiIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    // S15P31E109-534: a stand-in for Google's text-to-speech (the real service is never called from the tests): every answer is a short tone
    com.sun.net.httpserver.HttpServer fakeTts;
    final java.util.concurrent.atomic.AtomicInteger ttsCalls = new java.util.concurrent.atomic.AtomicInteger();

    @BeforeAll void start() throws Exception {
        fakeTts = com.sun.net.httpserver.HttpServer.create(new java.net.InetSocketAddress("127.0.0.1", 0), 0);
        fakeTts.createContext("/", ex -> {
            ex.getRequestBody().readAllBytes();
            ttsCalls.incrementAndGet();
            byte[] out = ("{\"audioContent\":\"" + java.util.Base64.getEncoder().encodeToString(ShortVoice.tone(0.8, 440, 300)) + "\"}").getBytes();
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(200, out.length);
            ex.getResponseBody().write(out); ex.close();
        });
        fakeTts.start();
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE app_service_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/app_service_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header",
            "--GOOGLE_TTS_API_KEY=itest-key", "--GOOGLE_TTS_URL=http://127.0.0.1:" + fakeTts.getAddress().getPort(), "--TTS_CHARS_PER_DAY=100000", "--TTS_CHARS_PER_USER_DAY=100000");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); if (fakeTts != null) fakeTts.stop(0); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    static Map<String, Object> record(String dish, String day) { return Map.of("dish", dish, "recorded_on", day, "duration_s", 300, "share_mark", true); }
    static Map<String, Object> step(String label, double a, double b, boolean edited) { return Map.of("label", label, "start_s", a, "end_s", b, "edited", edited); }

    // S15P31E109-844: a record as the app saves it (appsvc syncRecord): the record, then its first steps. The record's points come with
    // the steps; a record with no steps (the app registers one when an analysis starts) earns nothing. awarded/titles add both replies.
    record Saved(int code, String recordId, int awarded, String titles) {}
    Saved saved(String owner, String clientId, Map<String, Object> rec) throws Exception {
        Reply put = http(owner, "PUT", "/records/" + clientId, rec);
        if (put.code() != 200) return new Saved(put.code(), null, 0, "");
        Reply st = http(owner, "POST", "/records/" + clientId + "/steps", Map.of("base_revision", 0, "analyzer", "example-split",
            "steps", List.of(step("한 단계", 0, 60, false))));
        assertEquals(201, st.code(), "first steps of " + clientId);
        return new Saved(put.code(), put.body().get("record_id").asText(), put.body().get("awarded").size() + st.body().get("awarded").size(),
            put.body().get("awarded").toString() + st.body().get("awarded").toString());
    }

    @Test @Order(1) void usersAreUniqueByNickname() throws Exception {
        assertEquals(201, http("u1", "POST", "/users", Map.of("nickname", "요리왕")).code());
        assertEquals(201, http("u2", "POST", "/users", Map.of("nickname", "집밥러")).code());
        assertEquals(409, http("u3", "POST", "/users", Map.of("nickname", "요리왕")).code());
        assertEquals(401, http("nobody", "PUT", "/records/r1", record("라면", "2026-10-28")).code());
    }

    // S15P31E109-690 (QA C-06): a second login on the same phone sends the nickname the first login left behind.
    // Runs last: it adds two users, and the metrics test above counts users.
    @Test @Order(99) void nicknameConflictIsToldApartFromAlreadyRegistered() throws Exception {
        assertEquals(201, http("switchA", "POST", "/users", Map.of("nickname", "요리사1320")).code());
        Reply taken = http("switchB", "POST", "/users", Map.of("nickname", "요리사1320"));     // another login, same leftover nickname
        assertEquals(409, taken.code());
        assertEquals("nickname_taken", taken.body().get("error").asText());
        assertEquals(401, http("switchB", "GET", "/me", null).code());                         // B has no account yet: the bug's 401
        Reply again = http("switchA", "POST", "/users", Map.of("nickname", "요리사9999"));      // A already has one, whatever the nickname
        assertEquals(409, again.code());
        assertEquals("already_registered", again.body().get("error").asText());
        assertEquals(201, http("switchB", "POST", "/users", Map.of("nickname", "요리사4821")).code());   // what the fixed app does next
        assertEquals("요리사4821", http("switchB", "GET", "/me", null).body().get("nickname").asText());
        assertEquals("요리사1320", http("switchA", "GET", "/me", null).body().get("nickname").asText());
    }

    @Test @Order(2) void aRecordWithoutStepsEarnsNothingYet() throws Exception {
        Reply a = http("u1", "PUT", "/records/r1", record("계란말이", "2026-10-28"));
        assertEquals(200, a.code());
        assertEquals(0, a.body().get("awarded").size());               // -844: no steps yet (as when an analysis starts): no points yet
        Reply b = http("u1", "PUT", "/records/r1", record("계란말이", "2026-10-28"));
        assertEquals(0, b.body().get("awarded").size());               // same clientId: the same record, still nothing
        assertEquals(a.body().get("record_id").asText(), b.body().get("record_id").asText());
    }

    @Test @Order(3) void stepEditsStackAsRevisionsAndConflictsAreRefused() throws Exception {
        Reply r1 = http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "example-split",
            "steps", List.of(step("팬 달구기", 0, 40, false), step("달걀 붓기", 40, 300, true))));
        assertEquals(201, r1.code());
        assertEquals(1, r1.body().get("revision").asInt());
        // -844: the record's points come with its first steps (record 100 + share mark 20 + egg mission 150 + badge "첫 기록" 50), then the first fix +50
        assertEquals(5, r1.body().get("awarded").size());
        Reply r2 = http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 1, "analyzer", "example-split",
            "steps", List.of(step("팬 달구기", 0, 45, true), step("달걀 붓기", 45, 300, true))));
        assertEquals(2, r2.body().get("revision").asInt());
        assertEquals(0, r2.body().get("awarded").size());              // fix bonus only once per record
        assertEquals(409, http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 1, "analyzer", "x",
            "steps", List.of(step("a", 0, 10, false)))).code());          // stale base revision
        assertEquals(422, http("u1", "POST", "/records/r1/steps", Map.of("base_revision", 2, "analyzer", "x",
            "steps", List.of(step("a", 0, 50, false), step("b", 40, 60, false)))).code()); // overlap
        assertEquals(404, http("u2", "POST", "/records/r1/steps", Map.of("base_revision", 0, "analyzer", "x",
            "steps", List.of(step("a", 0, 10, false)))).code());          // someone else's record
    }

    @Test @Order(4) void weeklyRankingCountsThisWeeksRecords() throws Exception {
        saved("u2", "a", record("라면", "2026-10-27"));
        saved("u2", "b", record("볶음밥", "2026-10-28"));
        http("u2", "PUT", "/records/old", record("파스타", "2026-10-20"));   // last week, and no steps (test 8 uses it): not counted
        Reply r = http("u1", "GET", "/ranking/weekly?week=2026-10-28", null);
        assertEquals(200, r.code());
        assertEquals("2026-10-26", r.body().get("week_start").asText());
        JsonNode top = r.body().get("top");
        // S15P31E109-922: the number of records saved this week (with steps, not deleted), no points
        assertEquals("집밥러", top.get(0).get("nickname").asText());
        assertEquals(2, top.get(0).get("score").asInt());
        assertEquals(2, top.get(0).get("records").asInt());
        assertEquals("요리왕", top.get(1).get("nickname").asText());
        assertEquals(1, top.get(1).get("score").asInt());
        assertEquals(2, r.body().get("me").get("rank").asInt());
        assertEquals(0, r.body().get("rewards").size());
    }

    @Test @Order(5) void missionsMatchTheAppRotationAndCountParticipants() throws Exception {
        Reply r = http("u2", "GET", "/missions/current?day=2026-10-28", null);
        assertEquals(200, r.code());
        java.util.Set<String> ids = new java.util.HashSet<>();
        r.body().forEach(m -> ids.add(m.get("id").asText()));
        assertEquals(java.util.Set.of("rice", "soup", "egg"), ids);       // same three as apps/cooking_app thisWeek()
        for (JsonNode m : r.body()) {
            if (m.get("id").asText().equals("rice")) { assertEquals(1, m.get("my_progress").asInt()); assertEquals(1, m.get("participants").asInt()); }
            if (m.get("id").asText().equals("egg")) { assertEquals(0, m.get("my_progress").asInt()); assertEquals(1, m.get("participants").asInt()); }
        }
        Saved again = saved("u2", "c", record("필라프", "2026-10-29"));   // second rice dish completes the mission
        assertTrue(again.titles().contains("볶음밥 두 번"));
    }

    @Test @Order(6) void consentChangesAreKeptAsHistoryAndMeSumsPoints() throws Exception {
        assertEquals(1, http("u1", "PUT", "/records/r1/consent", Map.of("train", true)).body().get("seq").asInt());
        assertEquals(2, http("u1", "PUT", "/records/r1/consent", Map.of("train", false)).body().get("seq").asInt());
        assertEquals(404, http("u2", "PUT", "/records/r1/consent", Map.of("train", true)).code());
        Reply me = http("u1", "GET", "/me", null);
        assertEquals("요리왕", me.body().get("nickname").asText());
        assertEquals(370, me.body().get("points").asInt());              // ranking points 320 + badge 50 (badges count here, not in the weekly ranking)
        assertEquals("first", me.body().get("badges").get(0).asText());
        assertEquals(1, me.body().get("records").asInt());
    }

    @Test @Order(7) void streakBadgesAreGivenOnceFromTheWholeHistory() throws Exception {
        assertEquals(201, http("u3", "POST", "/users", Map.of("nickname", "연속왕")).code());
        saved("u3", "d1", record("라면", "2026-10-20"));
        saved("u3", "d2", record("라면", "2026-10-21"));
        Saved third = saved("u3", "d3", record("라면", "2026-10-22"));
        assertTrue(third.titles().contains("3일 연속"));
        Reply again = http("u3", "PUT", "/records/d3", record("라면", "2026-10-22"));
        assertFalse(again.body().get("awarded").toString().contains("3일 연속"));
        Reply me = http("u3", "GET", "/me", null);
        assertEquals(2, me.body().get("badges").size());                 // first, streak3
    }

    @Test @Order(8) void exportGivesOnlyConsentedLatestStepsAsCandidates() throws Exception {
        // u1/r1: steps revision 2, consent true -> false (test 6) -> exported only after turning it back on
        java.nio.file.Path empty = java.nio.file.Files.createTempDirectory("cand-a");
        assertEquals(0, app.getBean(CandidateExport.class).export(empty));
        http("u1", "PUT", "/records/r1/consent", Map.of("train", true));
        http("u2", "PUT", "/records/old/consent", Map.of("train", true));  // consented but no steps: skipped (-844: d1 has steps now)
        java.nio.file.Path dir = java.nio.file.Files.createTempDirectory("cand-b");
        assertEquals(1, app.getBean(CandidateExport.class).export(dir));
        var files = CandidateExport.read(dir);
        String csv = files.entrySet().stream().filter(e -> !e.getKey().equals("manifest.csv")).findFirst().get().getValue();
        assertEquals("start_s,end_s,label\n0.000,45.000,팬 달구기\n45.000,300.000,달걀 붓기\n", csv);   // latest revision (2), team header only
        String manifest = files.get("manifest.csv");
        assertTrue(manifest.contains(",app_user_edit_candidate,"));
        assertTrue(manifest.contains(",2,example-split,2,0,"));                            // revision 2, 2 fixed, 0 wrong
        assertThrows(java.io.IOException.class, () -> app.getBean(CandidateExport.class).export(dir)); // never writes into a used folder
    }

    @Test @Order(9) void metricsAreWeeklySumsWithoutPersonalData() throws Exception {
        java.nio.file.Path dir = java.nio.file.Files.createTempDirectory("metrics");
        app.getBean(MetricsExport.class).export(dir);
        String csv = java.nio.file.Files.readString(dir.resolve("metrics.csv"));
        assertTrue(csv.startsWith(MetricsExport.HEADER + "\n"));
        // records: 4 in the week of 10-19 (old, d1, d2, d3) and 4 in the week of 10-26 (r1, a, b, c); consent on r1 and old; r1 has fixed steps.
        // -844: saved records have steps now (the app always sends them), so "steps_confirmed_records" counts them; old has none
        assertTrue(csv.contains("\n2026-10-19,"), csv);
        // week of 10-19: old consented without steps, d1-d3 with steps; active u2 (old) and u3 (d1-d3); nobody recorded the week before
        assertTrue(csv.contains(",4,0,0.0,1,3,0,2,0,0,"), csv);
        // week of 10-26: r1 consented with fixed steps (the one review candidate); a, b, c with steps; active u1, u2; u2 also recorded the
        // week before; missions: u1 egg (r1) and u2 "볶음밥 두 번" (c)
        assertTrue(csv.contains(",4,0,0.0,1,4,1,2,1,1,2,2\n"), csv);
        // 3 users, 8 records (7 with steps), none uploaded yet; 3 distinct active users; returning is per week only (empty); 1 candidate
        assertTrue(csv.contains("\ntotal,3,8,0,0.0,2,7,1,3,,1,"), csv);
        for (String personal : List.of("요리왕", "집밥러", "연속왕", "u1", "r1", "계란말이")) assertFalse(csv.contains(personal), personal);
        assertThrows(java.io.IOException.class, () -> app.getBean(MetricsExport.class).export(dir));
    }

    @Test @Order(20) void rankingShowsChangeAndRecordsWithoutRewards() throws Exception {
        // own users and weeks (2026-09-07, 2026-09-14) so earlier tests cannot change the order
        http("w1", "POST", "/users", Map.of("nickname", "구월일"));
        http("w2", "POST", "/users", Map.of("nickname", "구월이"));
        saved("w1", "x1", record("라면", "2026-09-08"));                                       // week 09-07: w1 first, w2 absent
        saved("w2", "y1", record("라면", "2026-09-15"));                                       // week 09-14: w2 two records
        saved("w2", "y2", record("우동", "2026-09-17"));
        saved("w1", "x2", record("라면", "2026-09-16"));
        JdbcTemplate q = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        Reply r = http("w1", "GET", "/ranking/weekly?week=2026-09-16", null);
        assertEquals(0, r.body().get("rewards").size());              // S15P31E109-922: no weekly rewards
        JsonNode top = r.body().get("top");
        JsonNode w2 = top.get(0), w1 = top.get(1);
        assertEquals("구월이", w2.get("nickname").asText());
        assertEquals(2, w2.get("records").asInt());
        assertEquals("2026-09-17", w2.get("last_on").asText());
        assertTrue(w2.get("change").isNull());                             // not ranked last week: NEW
        assertEquals(-1, w1.get("change").asInt());                        // 1st last week -> 2nd now
        assertEquals(0, w2.get("reward").asInt());
        assertEquals(-1, r.body().get("me").get("change").asInt());
        // S15P31E109-922: no weekly reward is paid any more, however often the ranking is opened
        http("w1", "GET", "/ranking/weekly?week=2026-09-16", null);
        assertEquals(0, q.queryForObject("SELECT count(*) FROM app_service.score_event WHERE kind = 'weekly' AND dedupe_key = 'weekly:2026-09-07'", Long.class));
        assertEquals(1, w1.get("score").asInt());                          // one record this week
    }

    @Test @Order(21) void followCountsCountPeopleNotTimes() throws Exception {
        assertEquals(true, http("u1", "POST", "/follows", Map.of("card_key", "f07562391")).body().get("new").asBoolean());
        assertEquals(false, http("u1", "POST", "/follows", Map.of("card_key", "f07562391")).body().get("new").asBoolean());
        http("u2", "POST", "/follows", Map.of("card_key", "f07562391"));
        assertEquals(400, http("u1", "POST", "/follows", Map.of("card_key", "../etc")).code());
        assertEquals(2, http("u1", "GET", "/follows/counts", null).body().get("f07562391").asInt());
        assertEquals(401, http(null, "GET", "/follows/counts", null).code());
    }

    @Test @Order(22) void clientErrorsNeedNoLoginButRejectLongMessages() throws Exception {
        assertEquals(202, http(null, "POST", "/client-errors", Map.of("where", "card.save", "message", "putVideo failed\nfake line", "app_version", "0.4.0", "platform", "web")).code());
        assertEquals(400, http(null, "POST", "/client-errors", Map.of("where", "x", "message", "a".repeat(301))).code());
    }

    @Test @Order(23) void friendsJoinByCodeAndSeeOnlyEachOther() throws Exception {
        String code = http("w2", "GET", "/friends", null).body().get("code").asText();
        assertTrue(code.matches("[A-Z2-9]{6}"));
        assertEquals(code, http("w2", "GET", "/friends", null).body().get("code").asText());   // same code every time
        assertEquals(400, http("w2", "POST", "/friends", Map.of("code", code)).code());          // not myself
        assertEquals(404, http("w1", "POST", "/friends", Map.of("code", "ZZZZZZ")).code());
        assertEquals("구월이", http("w1", "POST", "/friends", Map.of("code", code.toLowerCase())).body().get("nickname").asText());
        assertEquals("구월일", http("w2", "GET", "/friends", null).body().get("friends").get(0).asText());   // both ways
        Reply r = http("w1", "GET", "/ranking/weekly?week=2026-09-16&scope=friends", null);
        assertEquals("friends", r.body().get("scope").asText());
        JsonNode top = r.body().get("top");
        assertEquals(2, top.size());                                       // only w1 and w2
        assertEquals(1, top.get(0).get("rank").asInt());
        assertEquals(2, r.body().get("me").get("rank").asInt());
        assertEquals(0, top.get(0).get("reward").asInt());
        assertEquals(0, r.body().get("rewards").size());
    }

    @Test @Order(24) void unfriendRemovesBothWays() throws Exception {
        assertTrue(http("w2", "DELETE", "/friends/구월일", null).body().get("removed").asBoolean());
        assertEquals(0, http("w1", "GET", "/friends", null).body().get("friends").size());
        assertFalse(http("w2", "DELETE", "/friends/없는사람", null).body().get("removed").asBoolean());
    }

    @Test @Order(25) void stepEditsKeepWhichResultDeviceAndCaptureTheyCameFrom() throws Exception {
        http("w1", "PUT", "/records/pv", record("김치볶음밥", "2026-09-30"));
        Map<String, Object> ok = Map.of("label", "볶기", "start_s", 0, "end_s", 60, "confirmed", true);
        Map<String, Object> device = Map.of("model", "SM-S918N", "os", "android 15", "app_version", "0.4.0");
        Map<String, Object> capture = new java.util.HashMap<>(Map.of("width_px", 1280, "height_px", 720, "orientation", "landscape"));
        capture.put("fps", null);                                          // Expo gives no exact fps: allowed to be unknown
        String req = UUID.randomUUID().toString();
        // an AI result that was fixed: request and artifact together
        assertEquals(201, http("w1", "POST", "/records/pv/steps", Map.of("base_revision", 0, "analyzer", "s1:test", "steps", List.of(ok),
            "request_id", req, "artifact_id", "art-1", "device", device, "capture", capture)).code());
        // the app's own temporary split: no AI result to point at
        assertEquals(201, http("w1", "POST", "/records/pv/steps", Map.of("base_revision", 1, "analyzer", "app-placeholder", "steps", List.of(ok),
            "device", Map.of("os", "web"))).code());
        assertEquals(422, http("w1", "POST", "/records/pv/steps", Map.of("base_revision", 2, "analyzer", "s1:test", "steps", List.of(ok),
            "request_id", req)).code());                                  // a request without the artifact it fixed
        assertEquals(400, http("w1", "POST", "/records/pv/steps", Map.of("base_revision", 2, "analyzer", "x", "steps", List.of(ok),
            "capture", Map.of("orientation", "sideways"))).code());
        var rows = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test")).queryForList(
            "SELECT s.revision, s.request_id::text AS req, s.artifact_id, s.device->>'model' AS model, s.device->>'os' AS os, s.capture->>'width_px' AS w,"
            + " s.steps->0->>'confirmed' AS confirmed FROM app_service.step_revision s JOIN app_service.record r ON r.id = s.record_id"
            + " WHERE r.client_id = 'pv' ORDER BY s.revision");
        assertEquals(2, rows.size());
        assertEquals(req, rows.get(0).get("req"));
        assertEquals("art-1", rows.get(0).get("artifact_id"));
        assertEquals("SM-S918N", rows.get(0).get("model"));
        assertEquals("1280", rows.get(0).get("w"));
        assertEquals("true", rows.get(0).get("confirmed"));
        assertNull(rows.get(1).get("req"));
        assertNull(rows.get(1).get("model"));
        assertEquals("web", rows.get(1).get("os"));
    }

    @Test @Order(26) void recordsComeBackOnANewPhoneWithTheirLatestSteps() throws Exception {
        http("v1", "POST", "/users", Map.of("nickname", "되살림"));
        http("v1", "PUT", "/records/k1", record("된장찌개", "2026-09-29"));
        http("v1", "POST", "/records/k1/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", List.of(step("끓이기", 0, 100, false))));
        http("v1", "POST", "/records/k1/steps", Map.of("base_revision", 1, "analyzer", "app-placeholder", "steps", List.of(step("끓이기", 0, 90, true), step("담기", 90, 300, false))));
        http("v1", "PUT", "/records/k1/consent", Map.of("train", true));
        Reply r = http("v1", "GET", "/records", null);
        assertEquals(200, r.code());
        JsonNode k1 = r.body().get("records").get(0);
        assertEquals("k1", k1.get("client_id").asText());
        assertEquals("된장찌개", k1.get("dish").asText());
        assertEquals(2, k1.get("step_revision").asInt());                 // the latest revision only
        assertEquals(2, k1.get("steps").size());
        assertTrue(k1.get("train").asBoolean());
        assertEquals(0, http("u2", "GET", "/records", null).body().get("records").findValues("client_id").stream().filter(n -> n.asText().equals("k1")).count());
    }

    @Test @Order(27) void nicknameCanChangeButNotToOneInUse() throws Exception {
        assertEquals(409, http("v1", "PATCH", "/me", Map.of("nickname", "요리왕")).code());
        assertEquals(200, http("v1", "PATCH", "/me", Map.of("nickname", "되살린사람")).code());
        assertEquals("되살린사람", http("v1", "GET", "/me", null).body().get("nickname").asText());
    }

    @Test @Order(28) void deletingTheAccountRemovesEverythingAboutMe() throws Exception {
        http("v2", "POST", "/users", Map.of("nickname", "남는친구"));
        String code = http("v2", "GET", "/friends", null).body().get("code").asText();
        http("v1", "POST", "/friends", Map.of("code", code));
        http("v1", "POST", "/follows", Map.of("card_key", "f07562391"));
        assertEquals(204, http("v1", "DELETE", "/me", null).code());
        assertEquals(401, http("v1", "GET", "/me", null).code());                // no account any more
        assertEquals(0, http("v2", "GET", "/friends", null).body().get("friends").size());   // gone from the friend's list too
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.app_user WHERE nickname = '되살린사람'", Integer.class));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.record WHERE client_id = 'k1'", Integer.class));
        assertEquals(201, http("v1", "POST", "/users", Map.of("nickname", "새출발")).code());  // logging in again starts a new account
    }

    @Test @Order(29) void aNewUserHasNoPlaceUntilTheFirstRecord() throws Exception {
        http("z1", "POST", "/users", Map.of("nickname", "아직영점"));
        JsonNode me = http("z1", "GET", "/ranking/weekly?week=2026-10-28", null).body().get("me");
        assertTrue(me.get("rank").isNull());
        assertEquals(0, me.get("score").asInt());
    }

    @Test @Order(30) void friendCodeGuessingIsLimited() throws Exception {
        int last = 0;
        for (int i = 0; i < 12; i++) last = http("z1", "POST", "/friends", Map.of("code", "ZZZZZ" + (char) ('A' + i))).code();
        assertEquals(429, last);                                          // the 11th try in a minute is refused
    }

    @Test @Order(31) void howTheStepsWereConfirmedIsKept() throws Exception {
        http("z2", "POST", "/users", Map.of("nickname", "확인방식"));
        http("z2", "PUT", "/records/cm", record("라면", "2026-09-30"));
        assertEquals(201, http("z2", "POST", "/records/cm/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "confirm_mode", "all",
            "steps", List.of(Map.of("label", "끓이기", "start_s", 0, "end_s", 100, "confirmed", true)))).code());
        assertEquals(400, http("z2", "POST", "/records/cm/steps", Map.of("base_revision", 1, "analyzer", "app-placeholder", "confirm_mode", "maybe",
            "steps", List.of(step("끓이기", 0, 100, false)))).code());
        assertEquals("all", new JdbcTemplate(pg.getDatabase("postgres", "app_service_test")).queryForObject(
            "SELECT s.confirm_mode FROM app_service.step_revision s JOIN app_service.record r ON r.id = s.record_id WHERE r.client_id = 'cm'", String.class));
    }

    @Test @Order(32) void naverPublishingIsOffUntilConfiguredAndTokensStayServerSide() throws Exception {
        http("np", "POST", "/users", Map.of("nickname", "카페게시"));
        JsonNode st = http("np", "GET", "/publish/status", null).body().get("naver");
        assertFalse(st.get("available").asBoolean());                      // no NAVER_* settings in tests
        assertFalse(st.get("connected").asBoolean());
        assertEquals(503, http("np", "POST", "/publish/naver/start", Map.of("back", "web")).code());
        // a stale or made-up state goes back to settings with a reason, never to the cafe
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/naver/callback?code=x&state=nope")).GET().build(), HttpResponse.BodyHandlers.discarding());
        assertEquals(302, r.statusCode());
        assertTrue(r.headers().firstValue("location").orElse("").endsWith("/app/settings?naver=expired"));
        // deleting the account also removes the link and the post history
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        UUID me = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'np'", UUID.class);
        db.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at) VALUES (?, 'naver', 'a', 'r', now())", me);
        db.update("INSERT INTO app_service.publish_post(user_id, provider, target_url) VALUES (?, 'naver_cafe', 'https://cafe.naver.com/x')", me);
        assertTrue(http("np", "GET", "/publish/status", null).body().get("naver").get("connected").asBoolean());
        assertEquals(204, http("np", "DELETE", "/me", null).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.publish_link WHERE user_id = ?", Integer.class, me));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.publish_post WHERE user_id = ?", Integer.class, me));
    }

    @Test @Order(33) void googlePublishingIsOffUntilConfiguredAndPhotosArePublicOnlyByTheirRandomId() throws Exception {
        http("gp", "POST", "/users", Map.of("nickname", "블로그게시"));
        JsonNode st = http("gp", "GET", "/publish/google/status", null).body().get("google");
        assertFalse(st.get("available").asBoolean());                      // no GOOGLE_PUBLISH_* settings in tests
        assertFalse(st.get("connected").asBoolean());
        assertEquals(503, http("gp", "POST", "/publish/google/start", Map.of("back", "web")).code());
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/google/callback?code=x&state=nope")).GET().build(), HttpResponse.BodyHandlers.discarding());
        assertEquals(302, r.statusCode());
        assertTrue(r.headers().firstValue("location").orElse("").endsWith("/app/settings?google=expired"));
        // a kept photo is served to anyone with its id (blog readers), nothing else is
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        UUID me = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'gp'", UUID.class);
        String id = "0123456789abcdef0123456789abcdef";
        db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES (?, ?, 'image/jpeg', ?)", id, me, new byte[] {1, 2, 3});
        var got = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/media/" + id)).GET().build(), HttpResponse.BodyHandlers.ofByteArray());
        assertEquals(200, got.statusCode());
        assertEquals("image/jpeg", got.headers().firstValue("content-type").orElse(""));
        assertEquals(3, got.body().length);
        assertEquals(404, client.send(HttpRequest.newBuilder(URI.create(base + "/publish/media/" + "f".repeat(32))).GET().build(), HttpResponse.BodyHandlers.discarding()).statusCode());
        int trick = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/media/..%2F..%2Fetc")).GET().build(), HttpResponse.BodyHandlers.discarding()).statusCode();
        assertTrue(trick == 400 || trick == 404, "a path trick is refused, got " + trick);
        // a google link may now sit next to the naver one; deleting the account removes links, posts and kept photos
        db.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'google', 'a', 'r', now(), '1', 'https://x.blogspot.com/')", me);
        JsonNode on = http("gp", "GET", "/publish/google/status", null).body().get("google");
        assertTrue(on.get("connected").asBoolean());
        assertEquals("https://x.blogspot.com/", on.get("blog_url").asText());
        assertEquals(204, http("gp", "DELETE", "/me", null).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE user_id = ?", Integer.class, me));
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.publish_link WHERE user_id = ?", Integer.class, me));
    }

    @Test void bloggerPhotoMarkersBecomeKeptPhotoAddresses() {
        String html = "<p>a</p><p><img src='#0' /></p><p>b</p><p><img src='#1' /></p><p><img src='#5' /></p>";
        String out = GooglePublish.withPhotos(html, java.util.List.of("https://h/m/aa", "https://h/m/bb"));
        assertEquals("<p>a</p><p><img src=\"https://h/m/aa\" alt=\"\" style=\"max-width:100%\" /></p><p>b</p><p><img src=\"https://h/m/bb\" alt=\"\" style=\"max-width:100%\" /></p><p></p>", out);
    }

    @Test void phoneShortIsRenderedFromStepPhotosInTheAppDesign() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        java.util.List<org.springframework.web.multipart.MultipartFile> photos = new java.util.ArrayList<>();
        for (int[] wh : new int[][] {{1920, 1080}, {1080, 1920}}) {   // a landscape and a portrait step photo
            var img = new java.awt.image.BufferedImage(wh[0], wh[1], java.awt.image.BufferedImage.TYPE_INT_RGB);
            var bo = new java.io.ByteArrayOutputStream(); javax.imageio.ImageIO.write(img, "jpg", bo);
            photos.add(new org.springframework.mock.web.MockMultipartFile("image", "s.jpg", "image/jpeg", bo.toByteArray()));
        }
        java.nio.file.Path dir = java.nio.file.Files.createTempDirectory("shorttest");
        byte[] mp4 = r.make(dir, "김치볶음밥", 5, java.util.List.of("팬 달구기", "밥 넣고 볶기"), photos, true);
        assertTrue(mp4.length > 10_000, "an mp4 came out");
        assertEquals("ftyp", new String(mp4, 4, 4, java.nio.charset.StandardCharsets.US_ASCII));
        assertEquals(2 + 2.6 * 2 + 2, ShortRender.total(2, ShortRender.Look.of("info")), 1e-9);
        // the caption card is drawn with the bundled Korean font (S15P31E109-747: the timeline look's white lettering above its progress dots)
        var card = r.stepCard(0, java.util.List.of("양파 볶기"), ShortRender.Look.of("timeline"), 5);
        int lit = 0;
        for (int y = 1000; y < 1180; y += 2) for (int x = 40; x < 680; x += 2) {
            int p = card.getRGB(x, y);
            if ((p >>> 24) == 255 && ((p >> 16) & 255) > 230 && ((p >> 8) & 255) > 230 && (p & 255) > 230) lit++;
        }
        assertTrue(lit > 300, "caption pixels " + lit);
    }

    @Test void everyCreatorStyleDrawsItsOwnCardsAndLeavesTheFootageVisible() throws Exception {
        var r = new ShortRender(null, null, "ffmpeg");
        var out = java.nio.file.Path.of("target", "style-cards");
        java.nio.file.Files.createDirectories(out);
        java.util.Set<Integer> looks = new java.util.HashSet<>();
        for (String k : ShortRender.Look.KEYS) {
            var look = ShortRender.Look.of(k);
            assertEquals(k, look.key());
            var card = r.stepCard(1, java.util.List.of("기름 두르기", "양파 넣고 투명해질 때까지 볶기", "밥 넣기"), look, 5);
            javax.imageio.ImageIO.write(card, "png", out.resolve(k + "_step.png").toFile());
            javax.imageio.ImageIO.write(r.titleCard("새우 크림 리조또", 3, 5, look, "이거 안 해 먹으면 후회해요", java.util.List.of("기름 두르기", "양파 넣고 투명해질 때까지 볶기", "밥 넣기")), "png", out.resolve(k + "_title.png").toFile());
            javax.imageio.ImageIO.write(r.endCard("새우 크림 리조또", true, look, "저장해두고 오늘 바로 해보세요"), "png", out.resolve(k + "_end.png").toFile());
            // S15P31E109-534: the approved designs use the lower part of the screen (cards, bars), but the footage must stay visible:
            // more than half of every step card is see-through
            int clear = 0, all = 0;
            for (int y = 0; y < 1280; y += 4) for (int x = 0; x < 720; x += 4) { all++; if ((card.getRGB(x, y) >>> 24) < 255) clear++; }
            assertTrue(clear > all * (k.equals("polaroid") ? 0.35 : 0.55), k + " hides the footage: " + clear + " of " + all + " samples see-through");
            looks.add(java.util.Arrays.hashCode(card.getRGB(0, 0, 720, 1280, null, 0, 720)));
        }
        assertEquals(8, looks.size(), "eight different looks");
        // an older app still sends its old style name: the design is the new one, the pace and the narration stay the old ones
        assertEquals(1.8, ShortRender.Look.of("speed").step(), 1e-9);
        assertEquals(3.2, ShortRender.Look.of("vlog").step(), 1e-9);
        assertEquals("retro", ShortRender.Look.of("speed").key());
        assertEquals("speed", ShortRender.Look.of("speed").persona());
        assertEquals("retro", ShortRender.Look.of("nonsense").key());
    }

    // ---------- S15P31E109-534: 움직이는 숏폼 올리기와 음성 한도 ----------
    /** one multipart/form-data request: each part is {name, filename or null, content type or null, bytes} */
    Reply multipart(String owner, String path, List<Object[]> parts) throws Exception {
        String boundary = "----shorttest" + UUID.randomUUID();
        var out = new java.io.ByteArrayOutputStream();
        for (Object[] p : parts) {
            out.write(("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + p[0] + "\"" + (p[1] == null ? "" : "; filename=\"" + p[1] + "\"") + "\r\n"
                + (p[2] == null ? "" : "Content-Type: " + p[2] + "\r\n") + "\r\n").getBytes(java.nio.charset.StandardCharsets.UTF_8));
            out.write((byte[]) p[3]);
            out.write("\r\n".getBytes());
        }
        out.write(("--" + boundary + "--\r\n").getBytes());
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "multipart/form-data; boundary=" + boundary)
            .POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray()));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    static Object[] field(String name, String value) { return new Object[] {name, null, null, value.getBytes(java.nio.charset.StandardCharsets.UTF_8)}; }
    static Object[] jpg(String name, byte[] bytes) { return new Object[] {name, "f.jpg", "image/jpeg", bytes}; }
    static byte[] pic(int w, int h, int x) throws Exception { return ShortRenderTest.frame(w, h, x, 100, "p").getBytes(); }

    @Test void theShortUploadChecksItsPartsBeforeAnyRendering() throws Exception {
        assertEquals(201, http("up", "POST", "/users", Map.of("nickname", "숏폼올리기")).code());
        var base = new java.util.ArrayList<Object[]>(List.of(field("dish", "김치볶음밥"), field("minutes", "5"), field("style", "meme"), field("label", "팬 달구기"), field("label", "밥 볶기")));
        // nothing to draw: no frames and no photos
        assertEquals(422, multipart("up", "/publish/short", base).code());
        // frames for a step that does not exist
        var ghost = new java.util.ArrayList<>(base); ghost.add(jpg("frame_0", pic(90, 160, 5))); ghost.add(jpg("frame_1", pic(90, 160, 5))); ghost.add(jpg("frame_2", pic(90, 160, 5)));
        assertEquals(422, multipart("up", "/publish/short", ghost).code());
        // a step with no frames and no photo behind it
        var half = new java.util.ArrayList<>(base); half.add(jpg("frame_0", pic(90, 160, 5)));
        assertEquals(422, multipart("up", "/publish/short", half).code());
        // too many frames for one step
        var many = new java.util.ArrayList<>(base); many.add(jpg("frame_1", pic(90, 160, 5)));
        for (int i = 0; i < 25; i++) many.add(jpg("frame_0", pic(90, 160, i)));
        assertEquals(422, multipart("up", "/publish/short", many).code());
        // not a picture
        var fake = new java.util.ArrayList<>(base); fake.add(new Object[] {"frame_0", "a.jpg", "image/jpeg", "<html>hi</html>".getBytes()}); fake.add(jpg("frame_1", pic(90, 160, 5)));
        assertEquals(415, multipart("up", "/publish/short", fake).code());
        // frames of one step with different sizes
        var odd = new java.util.ArrayList<>(base); odd.add(jpg("frame_0", pic(90, 160, 5))); odd.add(jpg("frame_0", pic(80, 160, 5))); odd.add(jpg("frame_1", pic(90, 160, 5)));
        assertEquals(422, multipart("up", "/publish/short", odd).code());
        // old app: a photo count that does not match the steps
        var wrong = new java.util.ArrayList<>(base); wrong.add(jpg("image", pic(90, 160, 5)));
        assertEquals(422, multipart("up", "/publish/short", wrong).code());
        // somebody who never joined (a complete request, so the check that fails is the login)
        var fine = new java.util.ArrayList<>(base); fine.add(jpg("frame_0", pic(90, 160, 5))); fine.add(jpg("frame_1", pic(90, 160, 5)));
        assertEquals(401, multipart("nobody", "/publish/short", fine).code());
    }

    @Test void theShortUploadRendersFramesPhotosAndAMixOfBoth() throws Exception {
        Assumptions.assumeTrue(ShortRenderTest.ffmpegOk(), "ffmpeg is needed");
        assertEquals(201, http("up2", "POST", "/users", Map.of("nickname", "숏폼렌더")).code());
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        UUID me = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'up2'", UUID.class);
        var frames = new java.util.ArrayList<Object[]>(List.of(field("dish", "김치볶음밥"), field("minutes", "5"), field("style", "speed"), field("label", "팬 달구기"), field("label", "밥 볶기"),
            field("level", "쉬움"), field("serv", "2"), field("date", "2026-11-09"), field("at", "10"), field("at", "80"), field("voice", "on")));
        for (int s = 0; s < 2; s++) for (int i = 0; i < 6; i++) frames.add(jpg("frame_" + s, pic(180, 320, 10 + i * 20)));
        Reply r = multipart("up2", "/publish/short", frames);
        assertEquals(200, r.code());
        assertEquals(2, r.body().get("moving").asInt(), "both steps are moving clips");
        assertEquals("retro", r.body().get("style").asText(), "an older app's \"speed\" is drawn as the new retro look");
        assertEquals(2.0 + 1.8 * 2 + 2.0, r.body().get("seconds").asDouble(), 0.001, "the stand-in voice is a 0.8 s tone: it fits every slot, none grows");
        assertTrue(r.body().get("voice").asBoolean(), "voice=on: the style's own voice reads the captions");
        assertEquals("ok", r.body().get("voice_status").asText());
        assertEquals("Zephyr", r.body().get("voice_name").asText(), "A 예능's default voice");
        assertEquals(4, ttsCalls.get(), "opening, two steps, ending: one call each");
        assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.publish_media WHERE id = ? AND content_type = 'video/mp4' AND user_id = ?", Integer.class, r.body().get("media_id").asText(), me));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE user_id = ? AND style = 'speed' AND voice = 'Zephyr' AND chars > 20", Integer.class, me), "the characters sent are logged");
        // the same request again: the lines are remembered, nothing new is asked for or counted
        int before = ttsCalls.get();
        assertEquals(200, multipart("up2", "/publish/short", frames).code());
        assertEquals(before, ttsCalls.get());
        // a chosen voice, and the voice turned off (silent, nothing asked)
        var pick = new java.util.ArrayList<Object[]>(frames); pick.removeIf(p -> p[0].equals("voice")); pick.add(field("voice", "puck"));
        assertEquals("Puck", multipart("up2", "/publish/short", pick).body().get("voice_name").asText());
        // a new look takes the voice family of its table entry (neon = vlog): its own voice is Achernar, and the usage is logged under vlog
        var neon = new java.util.ArrayList<Object[]>(frames); neon.removeIf(p -> p[0].equals("style")); neon.add(field("style", "neon"));
        Reply nr = multipart("up2", "/publish/short", neon);
        assertEquals(200, nr.code());
        assertEquals("neon", nr.body().get("style").asText());
        assertEquals("Achernar", nr.body().get("voice_name").asText());
        assertEquals(2.0 + 2.8 * 2 + 2.0, nr.body().get("seconds").asDouble(), 0.001, "neon's own pace");
        assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE user_id = ? AND style = 'vlog' AND voice = 'Achernar'", Integer.class, me));
        var quiet = new java.util.ArrayList<Object[]>(frames); quiet.removeIf(p -> p[0].equals("voice")); quiet.add(field("voice", "off"));
        before = ttsCalls.get();
        Reply q = multipart("up2", "/publish/short", quiet);
        assertFalse(q.body().get("voice").asBoolean());
        assertEquals("off", q.body().get("voice_status").asText());
        assertEquals(before, ttsCalls.get(), "off means no call at all");
        // the old way: one photo per step, still accepted
        var old = new java.util.ArrayList<Object[]>(List.of(field("dish", "김치볶음밥"), field("label", "팬 달구기"), field("label", "밥 볶기"), jpg("image", pic(180, 320, 10)), jpg("image", pic(180, 320, 50))));
        Reply o = multipart("up2", "/publish/short", old);
        assertEquals(200, o.code());
        assertEquals(0, o.body().get("moving").asInt());
        // a mix: step 1 has frames, step 2 only a photo (a step whose frames could not be taken)
        var mix = new java.util.ArrayList<Object[]>(List.of(field("dish", "김치볶음밥"), field("label", "팬 달구기"), field("label", "밥 볶기"), jpg("image", pic(180, 320, 10)), jpg("image", pic(180, 320, 50))));
        for (int i = 0; i < 4; i++) mix.add(jpg("frame_0", pic(180, 320, 10 + i * 30)));
        Reply m = multipart("up2", "/publish/short", mix);
        assertEquals(200, m.code());
        assertEquals(1, m.body().get("moving").asInt());
    }

    @Test void theCardsAnswerTellsTheBrowserWhereTheFootageGoesAndWhichBarToDraw() throws Exception {
        assertEquals(201, http("cd", "POST", "/users", Map.of("nickname", "카드답")).code());
        Map<String, Object> in = Map.ofEntries(Map.entry("dish", "불고기"), Map.entry("minutes", 4), Map.entry("labels", List.of("양파 볶기", "고기 넣기")), Map.entry("mark", true),
            Map.entry("style", "polaroid"), Map.entry("hook", ""), Map.entry("cta", ""), Map.entry("level", "쉬움"), Map.entry("serv", "2"), Map.entry("date", "2026-11-09"),
            Map.entry("at", List.of(10, 50)));
        Reply polaroid = http("cd", "POST", "/publish/short/cards", in);
        assertEquals(200, polaroid.code());
        assertEquals("polaroid", polaroid.body().get("style").asText());
        assertEquals(1, polaroid.body().get("caption_facts_version").asInt(), "the web client can distinguish grounded captions from older servers");
        assertEquals(4, polaroid.body().get("cards").size(), "opening, two steps, ending");
        assertEquals(60, polaroid.body().get("box").get("x").asInt());
        assertEquals(260, polaroid.body().get("box").get("y").asInt());
        assertEquals(600, polaroid.body().get("box").get("w").asInt());
        assertEquals(600, polaroid.body().get("box").get("h").asInt());
        assertTrue(polaroid.body().get("bar").isNull(), "the cards draw their own progress: no bar over the footage");
        Reply retro = http("cd", "POST", "/publish/short/cards", Map.of("dish", "불고기", "labels", List.of("양파 볶기"), "style", "retro"));
        assertEquals(200, retro.code());
        assertEquals("retro", retro.body().get("style").asText());
        assertTrue(retro.body().get("bar").isNull(), "retro's bar is inside its cards, filled one step at a time");
        assertEquals(0, retro.body().get("bar_height").asInt());
        assertTrue(retro.body().get("box").isNull());
        assertEquals(1.8, retro.body().get("step").asDouble(), 1e-9);
        // an older app's names still get cards (the new design of that name) and every one of the eight looks answers
        Reply old = http("cd", "POST", "/publish/short/cards", Map.of("dish", "불고기", "labels", List.of("양파 볶기"), "style", "speed"));
        assertEquals(200, old.code());
        assertEquals("retro", old.body().get("style").asText());
        for (String k : ShortRender.Look.KEYS) {
            Reply each = http("cd", "POST", "/publish/short/cards", Map.of("dish", "불고기", "labels", List.of("양파 볶기", "고기 넣기"), "style", k));
            assertEquals(200, each.code(), k);
            assertEquals(k, each.body().get("style").asText());
            assertEquals(4, each.body().get("cards").size(), k);
        }
    }

    @Test void theVoiceDayLimitsStopSpendingAndAccountDeletionClearsTheLog() throws Exception {
        assertEquals(201, http("tt1", "POST", "/users", Map.of("nickname", "음성하나")).code());
        assertEquals(201, http("tt2", "POST", "/users", Map.of("nickname", "음성둘")).code());
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        UUID a = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'tt1'", UUID.class);
        UUID b = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'tt2'", UUID.class);
        // 100 more characters than today's total so far in all, 60 for one person (the other tests may have spent some already)
        long spent = db.queryForObject("SELECT coalesce(sum(chars), 0) FROM app_service.tts_usage WHERE created_at > date_trunc('day', now())", Long.class);
        var v = new ShortVoice(db, "k", (int) spent + 100, 60, "http://127.0.0.1:1");
        long first = v.reserve(a, "speed", "Aoede", 50);
        assertTrue(first >= 0);
        assertTrue(v.reserve(a, "speed", "Aoede", 10) >= 0);
        assertEquals(-1, v.reserve(a, "speed", "Aoede", 1), "the per-person limit");
        assertTrue(v.reserve(b, "meme", "Puck", 40) >= 0, "the other person still has room in the daily total");
        assertEquals(-1, v.reserve(b, "meme", "Puck", 1), "the daily total is used up");
        v.finish(first, 3, 1200, true, "");
        assertEquals(1200, db.queryForObject("SELECT ms FROM app_service.tts_usage WHERE id = ?", Integer.class, first));
        // a short asked for with the limit used up is made silent, with a reason the app can show
        assertEquals("limit", v.narrate(b, "meme", "", List.of("가나다")).status());
        assertEquals(spent + 100, db.queryForObject("SELECT sum(chars) FROM app_service.tts_usage WHERE created_at > date_trunc('day', now())", Long.class));
        // deleting the account takes its usage rows along
        assertEquals(204, http("tt1", "DELETE", "/me", null).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE user_id = ?", Integer.class, a));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.tts_usage WHERE user_id = ?", Integer.class, b));
    }

    @Test @Order(34) void instagramPublishingIsOffUntilConfiguredAndLinksCanBeKept() throws Exception {
        http("ig", "POST", "/users", Map.of("nickname", "인스타게시"));
        JsonNode st = http("ig", "GET", "/publish/instagram/status", null).body().get("instagram");
        assertFalse(st.get("available").asBoolean());                      // no INSTAGRAM_* settings in tests
        assertFalse(st.get("connected").asBoolean());
        assertEquals(503, http("ig", "POST", "/publish/instagram/start", Map.of("back", "web")).code());
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/publish/instagram/callback?code=x&state=nope")).GET().build(), HttpResponse.BodyHandlers.discarding());
        assertEquals(302, r.statusCode());
        assertTrue(r.headers().firstValue("location").orElse("").endsWith("/app/settings?instagram=expired"));
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        UUID me = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'ig'", UUID.class);
        db.update("INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at, target_id, target_url) VALUES (?, 'instagram', 'a', '', now() + interval '60 days', '1784', '@yori.king_jori.king')", me);
        JsonNode on = http("ig", "GET", "/publish/instagram/status", null).body().get("instagram");
        assertTrue(on.get("connected").asBoolean());
        assertEquals("@yori.king_jori.king", on.get("account").asText());
        assertTrue(on.get("days_left").asInt() >= 59);
        assertEquals(200, http("ig", "DELETE", "/publish/instagram", null).code());
        // old videos go in the nightly sweep, photos (shown on blogs) stay
        db.update("INSERT INTO app_service.publish_media(id, user_id, content_type, bytes, created_at) VALUES ('v1', ?, 'video/mp4', ?, now() - interval '8 days'), ('i1', ?, 'image/jpeg', ?, now() - interval '8 days'), ('v2', ?, 'video/mp4', ?, now())", me, new byte[] {1}, me, new byte[] {1}, me, new byte[] {1});
        assertEquals(1, new PublishMediaCleanup(db).sweep(7));
        assertEquals(java.util.List.of("i1", "v2"), db.queryForList("SELECT id FROM app_service.publish_media WHERE user_id = ? ORDER BY id", String.class, me));
        assertFalse(http("ig", "GET", "/publish/instagram/status", null).body().get("instagram").get("connected").asBoolean());
    }

    @Test void instagramStoryCardIsTheDishPhotoInNineBySixteenWithTheStyleCardOnTop() throws Exception {
        var ig = new InstagramPublish(null, null, new ShortRender(null, null, "ffmpeg"), "", "", "", "", "");
        var photo = new java.awt.image.BufferedImage(1920, 1080, java.awt.image.BufferedImage.TYPE_INT_RGB);
        var g = photo.createGraphics(); g.setColor(new java.awt.Color(0x8a, 0x5a, 0x30)); g.fillRect(0, 0, 1920, 1080); g.dispose();
        var bo = new java.io.ByteArrayOutputStream(); javax.imageio.ImageIO.write(photo, "jpg", bo);
        byte[] jpg = ig.storyCard(bo.toByteArray(), "새우 크림 리조또", 5, java.util.List.of("기름 두르기", "밥 넣기"), ShortRender.Look.of("polaroid"), "식단 중에도 리조또 먹어요");
        var card = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(jpg));
        assertEquals(720, card.getWidth());
        assertEquals(1280, card.getHeight());
        assertEquals((byte) 0xff, jpg[0]); assertEquals((byte) 0xd8, jpg[1]);   // a JPEG, as Instagram wants
    }

    @Test void cafeBodiesAreCleanedOfWhatNaverRefuses() {
        assertEquals("<p>제일 오래 걸린 건 “예열” 부분</p>", NaverPublish.cafeSafe("<p>제일 오래 걸린 건 \"예열\" 부분</p>"));
        assertEquals("<p>a</p>", NaverPublish.cafeSafe("<p style=\"color:#888\">a</p>"));
        assertEquals("<p>a<br>b</p><p><img src='#0' /></p>x", NaverPublish.plainParagraphs("<h3><p>a<br>b</p><p><img src='#0' /></p><b>x</b></h3>"));
    }

    @Test @Order(35) void stepReadingIsOffWithoutAKeyAndTheAppKeepsThePlainSplit() throws Exception {
        http("rd", "POST", "/users", Map.of("nickname", "판독시험"));
        JsonNode st = http("rd", "GET", "/read/status", null).body();
        assertFalse(st.get("available").asBoolean());                   // no READ_ENABLED / ANTHROPIC_API_KEY in tests
        assertEquals("claude-sonnet-5-5", st.get("model").asText());   // the API model id (agy asked for claude-sonnet-5-5-medium)
        var form = new org.springframework.util.LinkedMultiValueMap<String, Object>();
        var r = client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", "rd")
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofString("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n9\r\n--x--\r\n")).build(),
            HttpResponse.BodyHandlers.discarding());
        assertTrue(r.statusCode() == 503 || r.statusCode() == 400, "off or missing parts, got " + r.statusCode());
        // S15P31E109-468: a full reading is 160 frames, each a "t" and an "image" part. Tomcat's default of 50 parts per
        // request answered 413 to any video longer than about 75 s, so the reading never ran on a real cooking video.
        var big = new StringBuilder();
        for (int i = 0; i < 160; i++)
            big.append("--x\r\nContent-Disposition: form-data; name=\"t\"\r\n\r\n").append(i * 3).append("\r\n")
               .append("--x\r\nContent-Disposition: form-data; name=\"image\"; filename=\"t").append(i * 3).append(".jpg\"\r\nContent-Type: image/jpeg\r\n\r\nx\r\n");
        big.append("--x\r\nContent-Disposition: form-data; name=\"seconds\"\r\n\r\n480\r\n--x--\r\n");
        var full = client.send(HttpRequest.newBuilder(URI.create(base + "/read/steps")).header("X-Owner-Id", "rd")
            .header("Content-Type", "multipart/form-data; boundary=x").POST(HttpRequest.BodyPublishers.ofString(big.toString())).build(),
            HttpResponse.BodyHandlers.discarding());
        assertEquals(503, full.statusCode(), "160 frames must reach the reader (off in tests), not stop at the part limit");
    }

    @Test void stepReaderBuildsTheBenchmarkSheetsLogAndReadsTheLastJson() throws Exception {
        var frames = new java.util.ArrayList<org.springframework.web.multipart.MultipartFile>();
        var times = new java.util.ArrayList<Integer>();
        for (int i = 0; i < 14; i++) {
            var im = new java.awt.image.BufferedImage(1920, 1080, java.awt.image.BufferedImage.TYPE_INT_RGB);
            var bo = new java.io.ByteArrayOutputStream(); javax.imageio.ImageIO.write(im, "jpg", bo);
            frames.add(new org.springframework.mock.web.MockMultipartFile("image", "f.jpg", "image/jpeg", bo.toByteArray()));
            times.add(i * 3);
        }
        var sheets = StepReader.sheets(times, frames);
        assertEquals(2, sheets.size());                                   // 12 per sheet
        var first = javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(sheets.get(0)));
        assertEquals(4 * 448, first.getWidth());
        assertEquals(3 * 252, first.getHeight());
        var M = tools.jackson.databind.json.JsonMapper.builder().build();
        var rows = java.util.List.of(M.readTree("{\"t\":0,\"verb\":\"stir\",\"object\":\"Egg\",\"desc\":\"a\"}"),
            M.readTree("{\"t\":3,\"verb\":\"stir\",\"object\":\"egg\",\"desc\":\"b\"}"), M.readTree("{\"t\":6,\"verb\":\"add\",\"object\":\"cheese\",\"desc\":\"c\"}"));
        assertEquals("0-6 | stir egg | a\n6-8 | add cheese | c", StepReader.logText(rows, 8));
        // S15P31E109-468: a long video read every 6 s groups runs with the same 6 s gap
        var wide = java.util.List.of(M.readTree("{\"t\":0,\"verb\":\"cut\",\"object\":\"fish\",\"desc\":\"a\"}"),
            M.readTree("{\"t\":6,\"verb\":\"cut\",\"object\":\"fish\",\"desc\":\"b\"}"), M.readTree("{\"t\":12,\"verb\":\"pour\",\"object\":\"sauce\",\"desc\":\"c\"}"));
        assertEquals("0-12 | cut fish | a\n12-15 | pour sauce | c", StepReader.logText(wide, 15, 6));
        var r =new StepReader(null, null, null, false, "", "claude-sonnet-5-5", "medium", 160, 3, 20);
        assertEquals("b", r.lastJson("{\"ko\":[\"a\"]} oops, corrected: {\"ko\":[\"b\"]}").path("ko").get(0).asText());
        assertTrue(r.read.contains("{TIMESTAMPS}") && r.read.contains("{EVERY}") && r.recipe.contains("{LOG}"));   // the 402 prompts ship byte for byte
    }

    // S15P31E109-558: a step list of any length used to be stored as sent; 100 is the limit of the reading's draft and the rating's draft too
    @Test void aStepListOfMoreThanOneHundredIsRefused() throws Exception {
        assertEquals(201, http("many", "POST", "/users", Map.of("nickname", "단계많이")).code());
        assertEquals(200, http("many", "PUT", "/records/big", record("긴 요리", "2026-11-09")).code());
        List<Map<String, Object>> steps = new java.util.ArrayList<>();
        for (int i = 0; i < 101; i++) steps.add(step("단계" + i, i * 2, i * 2 + 1, false));
        assertEquals(400, http("many", "POST", "/records/big/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps)).code(), "101 steps");
        assertEquals(0, new JdbcTemplate(pg.getDatabase("postgres", "app_service_test")).queryForObject(
            "SELECT count(*) FROM app_service.step_revision s JOIN app_service.record r ON r.id = s.record_id WHERE r.client_id = 'big'", Integer.class), "nothing was stored");
        assertEquals(201, http("many", "POST", "/records/big/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", steps.subList(0, 100))).code(), "exactly 100 still fits");
    }

    static List<String> texts(JsonNode array) { List<String> out = new java.util.ArrayList<>(); for (JsonNode n : array) out.add(n.asText()); return out; }
    static List<String> clientIds(Reply r) { List<String> out = new java.util.ArrayList<>(); for (JsonNode n : r.body().get("records")) out.add(n.get("client_id").asText()); return out; }

    // S15P31E109-639: a record deleted on one phone came back on the others, because the server had no call that deletes one
    @Test void aDeletedRecordStaysDeletedOnEveryPhoneOfTheAccount() throws Exception {
        var db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_test"));
        assertEquals(201, http("del1", "POST", "/users", Map.of("nickname", "지운사람")).code());
        assertEquals(201, http("del2", "POST", "/users", Map.of("nickname", "옆사람")).code());
        http("del1", "PUT", "/records/g1", record("김치찌개", "2026-11-09"));
        http("del1", "POST", "/records/g1/steps", Map.of("base_revision", 0, "analyzer", "app-placeholder", "steps", List.of(step("끓이기", 0, 100, false))));
        http("del1", "PUT", "/records/g1/consent", Map.of("train", true));
        saved("del1", "g2", record("라면", "2026-11-09"));     // -844: a kept record has steps (/me counts the ones a new phone restores)
        assertEquals(List.of("g1", "g2"), clientIds(http("del1", "GET", "/records", null)));
        assertEquals(0, http("del1", "GET", "/records", null).body().get("deleted").size(), "nothing deleted yet");
        assertEquals(2, http("del1", "GET", "/me", null).body().get("records").asInt());

        assertEquals(204, http("del1", "DELETE", "/records/g1", null).code());
        Reply pull = http("del1", "GET", "/records", null);
        assertEquals(List.of("g2"), clientIds(pull), "a new phone does not get it back");
        assertEquals(List.of("g1"), texts(pull.body().get("deleted")), "a phone that still has it learns it is gone");
        assertEquals(1, http("del1", "GET", "/me", null).body().get("records").asInt(), "the connect message counts what is kept");
        assertEquals(204, http("del1", "DELETE", "/records/g1", null).code(), "asking again is fine");
        assertEquals(List.of("g1"), texts(http("del1", "GET", "/records", null).body().get("deleted")), "listed once");

        // nothing can be added to it any more; the answer to a re-send says why (the app removes its own copy on that code)
        Reply again = http("del1", "PUT", "/records/g1", record("김치찌개", "2026-11-09"));
        assertEquals(410, again.code());
        assertEquals("record_deleted", again.body().get("error").asText());
        assertEquals(404, http("del1", "POST", "/records/g1/steps", Map.of("base_revision", 1, "analyzer", "app-placeholder", "steps", List.of(step("끓이기", 0, 100, false)))).code());
        assertEquals(404, http("del1", "PUT", "/records/g1/consent", Map.of("train", true)).code(), "consent cannot be given again for a deleted record");
        // it is no longer used for training: the consent was taken back in the history, which keeps the earlier answer
        assertEquals(List.of(true, false), db.queryForList(
            "SELECT c.train FROM app_service.consent_event c JOIN app_service.record r ON r.id = c.record_id WHERE r.client_id = 'g1' ORDER BY c.seq", Boolean.class));
        assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.record WHERE client_id = 'g1'", Integer.class), "the row and its points are not touched");

        // a record the server never received (deleted while its send was on its way) can be deleted, and the late send is refused
        assertEquals(204, http("del1", "DELETE", "/records/late1", null).code());
        assertEquals(410, http("del1", "PUT", "/records/late1", record("늦은 기록", "2026-11-09")).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.record WHERE client_id = 'late1'", Integer.class), "nothing was made");
        assertEquals(List.of("g1", "late1"), texts(http("del1", "GET", "/records", null).body().get("deleted")));

        // nobody else is touched: the same id is another person's own record
        assertEquals(200, http("del2", "PUT", "/records/g1", record("옆사람 찌개", "2026-11-09")).code());
        assertEquals(List.of("g1"), clientIds(http("del2", "GET", "/records", null)));
        assertEquals(0, http("del2", "GET", "/records", null).body().get("deleted").size());
        assertEquals(400, http("del1", "DELETE", "/records/" + "x".repeat(65), null).code());
        assertEquals(401, http("nobody", "DELETE", "/records/g2", null).code());
        assertEquals(List.of("g2"), clientIds(http("del1", "GET", "/records", null)), "g2 was not touched");

        // deleting the account removes the marks with it, and a new account starts clean
        assertEquals(204, http("del1", "DELETE", "/me", null).code());
        assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.record_tombstone WHERE client_id IN ('g1', 'late1')", Integer.class));
        assertEquals(201, http("del1", "POST", "/users", Map.of("nickname", "새출발둘")).code());
        assertEquals(200, http("del1", "PUT", "/records/g1", record("김치찌개", "2026-11-09")).code(), "an old mark does not follow a new account");
    }

    @Test void publishTokensAreSealedAndOpenAgain() {
        var p = new NaverPublish(null, null, "id", "secret", "1", "1", java.util.Base64.getEncoder().encodeToString(new byte[32]));
        String sealed = p.seal("token-123");
        assertNotEquals("token-123", sealed);
        assertEquals("token-123", p.open(sealed));
        assertNotEquals(sealed, p.seal("token-123"));                     // a new nonce every time
    }
}
