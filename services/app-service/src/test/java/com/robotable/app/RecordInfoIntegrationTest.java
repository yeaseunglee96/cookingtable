package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.ArrayList;
import java.util.LinkedHashMap;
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

/**
 * 기록의 레시피 정보 (S15P31E109-972) end to end: real HTTP, Flyway V1~V57, disposable PostgreSQL 16. No model calls, no shared DB.
 * 갤럭시 S22(2026-11-20)에서 2인분·보통을 골라 저장하고 로그아웃 → 로그인하자 인분·난이도가 빈 값으로 돌아왔다. 서버에 레시피 정보를 둘 곳이 없었기 때문이다.
 * What is checked: the server keeps exactly the seven boxes the app sends (infosync.ts InfoWire) and answers them again in GET /records (what a new login restores),
 * only the owner can write or read them, what is refused (a record that is not this person's, a deleted one, text the table cannot keep, a body the API does not know),
 * and that the info leaves with the record and with the account.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class RecordInfoIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    record Reply(int code, byte[] body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE info_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/info_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-deletion-callers=auth-worker");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply send(String owner, String deleting, String method, String path, String type, HttpRequest.BodyPublisher body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).method(method, body);
        if (type != null) b.header("Content-Type", type);
        if (owner != null) b.header("X-Owner-Id", owner);
        if (deleting != null) b.header("X-Deletion-Owner", deleting);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body());
    }
    Reply http(String owner, String method, String path, Object body) throws Exception {
        return send(owner, null, method, path, "application/json", body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
    }
    JsonNode node(Reply r) throws Exception { return json.readTree(r.body()); }
    JsonNode tree(Object value) throws Exception { return json.readTree(json.writeValueAsBytes(value)); }
    Reply putInfo(String owner, String id, Object body) throws Exception { return http(owner, "PUT", "/records/" + id + "/info", body); }
    /** the body is sent as written, with the content type given: for bodies the app never sends */
    Reply putRaw(String owner, String id, String type, String text) throws Exception {
        return send(owner, null, "PUT", "/records/" + id + "/info", type, text == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(text));
    }

    /** the seven boxes in the order the app writes them (infosync.ts infoWire) */
    static Map<String, Object> info(String ingr, String serv, String level, String note, String tip, boolean servChosen, boolean levelChosen) {
        var m = new LinkedHashMap<String, Object>();
        m.put("ingr", ingr); m.put("serv", serv); m.put("level", level); m.put("note", note); m.put("tip", tip);
        m.put("serv_confirmed", servChosen); m.put("level_confirmed", levelChosen);
        return m;
    }
    /** the S22 case: 2인분 · 보통 chosen on the chips of the card */
    static final Map<String, Object> CHOSEN = info("소고기 300g, 양파 1/2개", "2", "보통", "냉장고 털이로 만든 불고기", "양념은 하루 전에 재워 두기", true, true);

    void person(String owner, String nick, String... records) throws Exception {
        assertEquals(201, http(owner, "POST", "/users", Map.of("nickname", nick)).code());
        for (String r : records) record(owner, r);
    }
    void record(String owner, String id) throws Exception {
        assertEquals(200, http(owner, "PUT", "/records/" + id, Map.of("dish", "불고기", "recorded_on", "2026-11-20", "duration_s", 95)).code());
    }
    /** a record of GET /records by its app id, or null */
    JsonNode listed(String owner, String id) throws Exception {
        Reply r = http(owner, "GET", "/records", null);
        assertEquals(200, r.code());
        for (JsonNode rec : node(r).path("records")) if (id.equals(rec.path("client_id").asText())) return rec;
        return null;
    }
    /** what a new login would restore for this record: its `info` as the server answers it */
    JsonNode infoOf(String owner, String id) throws Exception {
        JsonNode rec = listed(owner, id);
        assertNotNull(rec, "the record is listed: " + id);
        assertTrue(rec.has("info"), "`info` is always there, null when none was sent: " + rec);
        return rec.get("info");
    }
    void assertInfo(String owner, String id, Map<String, Object> expected) throws Exception {
        JsonNode got = infoOf(owner, id);
        assertTrue(got.isObject(), "an info object: " + got);
        assertEquals(tree(expected), got, "exactly what was sent comes back");
        assertEquals(7, got.size(), "the seven boxes and nothing else: " + got);
    }
    UUID userId(String owner) { return sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner); }
    int infos(String owner) { return sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ?", Integer.class, userId(owner)); }
    int infos(String owner, String id) { return sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ? AND client_id = ?", Integer.class, userId(owner), id); }
    String error(Reply r) throws Exception { return node(r).path("error").asText(); }

    @Test @Order(1) void aPersonStoresTheInfoOfTheirOwnRecordAndTheListAnswersExactlyWhatWasSent() throws Exception {
        person("u1", "요리왕", "r1", "r2");
        person("u2", "집밥러", "r1");                          // the same app record id on another person's account
        assertEquals(401, putInfo(null, "r1", CHOSEN).code(), "no login");
        assertEquals(401, putInfo("stranger", "r1", CHOSEN).code(), "a login without an account");
        assertEquals(0, infos("u1"));
        // before anything is sent: `info` is there and is null, for a record and for the account's other records
        assertTrue(infoOf("u1", "r1").isNull());
        assertTrue(infoOf("u1", "r2").isNull());

        assertEquals(204, putInfo("u1", "r1", CHOSEN).code());
        assertInfo("u1", "r1", CHOSEN);
        assertTrue(infoOf("u1", "r2").isNull(), "another record of the same person has none");
        assertEquals(1, infos("u1", "r1"));

        // sending again replaces it, as one row
        var before = sql.queryForObject("SELECT updated_at FROM app_service.record_info WHERE user_id = ? AND client_id = 'r1'", java.sql.Timestamp.class, userId("u1"));
        var changed = info("소고기 300g", "4", "어려움", "", "팁 없음", true, false);
        assertEquals(204, putInfo("u1", "r1", changed).code());
        assertInfo("u1", "r1", changed);
        assertEquals(1, infos("u1", "r1"));
        assertTrue(sql.queryForObject("SELECT updated_at FROM app_service.record_info WHERE user_id = ? AND client_id = 'r1'", java.sql.Timestamp.class, userId("u1")).after(before));
        // the same thing again is fine (a retry after a lost answer)
        assertEquals(204, putInfo("u1", "r1", changed).code());
        assertInfo("u1", "r1", changed);

        // someone else's record with the same app id, a record the server never got, an id the app never makes
        assertTrue(infoOf("u2", "r1").isNull(), "u1's info is not u2's");
        assertEquals(204, putInfo("u2", "r1", CHOSEN).code());
        assertInfo("u1", "r1", changed);                       // u2's did not touch u1's
        assertInfo("u2", "r1", CHOSEN);
        Reply notMine = putInfo("u2", "r2", CHOSEN);
        assertEquals(404, notMine.code(), "u1's record r2 is not u2's");
        assertEquals("record_not_found", error(notMine), "a code of its own: a plain 404 is what a server without this call answers");
        assertEquals(0, infos("u2", "r2"));
        assertTrue(infoOf("u1", "r2").isNull(), "and u2's try changed nothing of u1's");
        Reply nope = putInfo("u1", "nope", CHOSEN);
        assertEquals(404, nope.code(), "the record is not on the server");
        assertEquals("record_not_found", error(nope));
        assertEquals(400, putInfo("u1", "a.b", CHOSEN).code(), "an id the app never makes");
        assertEquals(400, putInfo("u1", "x".repeat(65), CHOSEN).code());
    }

    @Test @Order(2) void whatWasSentIsKeptAsItWasAndNotTidiedUp() throws Exception {
        record("u1", "r3");
        var odd = info("  소고기\n양파\t1/2개  ", "1~2인분", "\"쉬움\"", "한 줄 'A' \\ B <b>굵게</b>", "'; DROP TABLE app_service.record_info; -- 😀 tip", false, true);
        assertEquals(204, putInfo("u1", "r3", odd).code());
        assertInfo("u1", "r3", odd);                           // spaces, a line break, a tab, quotes, a backslash, markup, SQL and an emoji: nothing trimmed or escaped
        // the two flags are separate: 인분 chosen and 난이도 not, and the other way round
        var servOnly = info("a", "2", "보통", "", "", true, false);
        assertEquals(204, putInfo("u1", "r3", servOnly).code());
        assertInfo("u1", "r3", servOnly);
        var levelOnly = info("a", "2", "보통", "", "", false, true);
        assertEquals(204, putInfo("u1", "r3", levelOnly).code());
        assertInfo("u1", "r3", levelOnly);
        assertEquals(1, infos("u1", "r3"));
        assertEquals("app_service.record_info", sql.queryForObject("SELECT to_regclass('app_service.record_info')::text", String.class), "the table is still there after the SQL-looking text");
    }

    @Test @Order(3) void anInfoThePersonEmptiedIsKeptAsEmptyNotAsTheOldOne() throws Exception {
        record("u1", "r4");
        assertEquals(204, putInfo("u1", "r4", CHOSEN).code());
        var emptied = info("", "", "", "", "", false, false);
        assertEquals(204, putInfo("u1", "r4", emptied).code());
        // empty strings and false flags, not null and not the old text: a new login must not bring back what the person took away
        assertInfo("u1", "r4", emptied);
        assertEquals(1, infos("u1", "r4"));
    }

    @Test @Order(4) void theLimitsAreTheOnesOfTheCardAndARefusedInfoDoesNotReplaceTheOneKept() throws Exception {
        record("u1", "r5");
        var atLimit = info("재".repeat(300), "인".repeat(20), "난".repeat(20), "한".repeat(60), "팁".repeat(120), true, true);
        assertEquals(204, putInfo("u1", "r5", atLimit).code(), "exactly at the limits");
        assertInfo("u1", "r5", atLimit);
        for (String box : List.of("ingr", "serv", "level", "note", "tip")) {
            var over = new LinkedHashMap<>(CHOSEN);
            over.put(box, "가".repeat(Map.of("ingr", 301, "serv", 21, "level", 21, "note", 61, "tip", 121).get(box)));
            assertEquals(400, putInfo("u1", "r5", over).code(), box + " one over the limit");
        }
        assertInfo("u1", "r5", atLimit);                      // none of those replaced what was kept
    }

    @Test @Order(5) void aBodyTheApiDoesNotKnowIsRefusedWholeAndNothingIsStored() throws Exception {
        record("u1", "r6");
        // every box is needed: the app always sends all seven (an empty box is "", not a missing one)
        for (String box : CHOSEN.keySet()) {
            var missing = new LinkedHashMap<>(CHOSEN);
            missing.remove(box);
            assertEquals(400, putInfo("u1", "r6", missing).code(), box + " missing");
            var nul = new LinkedHashMap<>(CHOSEN);
            nul.put(box, null);
            assertEquals(400, putInfo("u1", "r6", nul).code(), box + " null");
        }
        var extra = new LinkedHashMap<>(CHOSEN);
        extra.put("photo", "x");
        assertEquals(400, putInfo("u1", "r6", extra).code(), "a box the server does not know (it refuses an unknown field, like the rest of the API)");
        var wrongType = new LinkedHashMap<>(CHOSEN);
        wrongType.put("serv_confirmed", "yes");
        assertEquals(400, putInfo("u1", "r6", wrongType).code(), "a flag that is not true or false");
        assertEquals(400, putRaw("u1", "r6", "application/json", null).code(), "no body");
        assertEquals(400, putRaw("u1", "r6", "application/json", "").code(), "an empty body");
        assertEquals(400, putRaw("u1", "r6", "application/json", "[]").code(), "a list");
        assertEquals(400, putRaw("u1", "r6", "application/json", "not json").code());
        assertEquals(415, putRaw("u1", "r6", "text/plain", json.writeValueAsString(CHOSEN)).code(), "the content type must say JSON");
        // PostgreSQL text cannot hold a NUL: that is a 400 here, not a 500 at the insert
        var nulText = new LinkedHashMap<>(CHOSEN);
        nulText.put("tip", "a\u0000b");
        assertEquals(400, putInfo("u1", "r6", nulText).code());
        assertEquals(0, infos("u1", "r6"), "none of those stored anything");
        assertTrue(infoOf("u1", "r6").isNull());
    }

    @Test @Order(6) void theListKeepsItsOtherFieldsAndOnlyTheOwnersRecords() throws Exception {
        JsonNode r1 = listed("u1", "r1");
        assertEquals("불고기", r1.path("dish").asText());
        assertTrue(r1.has("has_cover") && r1.has("step_revision") && r1.has("steps") && r1.has("train"), "what the list had before is still there: " + r1);
        for (JsonNode rec : node(http("u2", "GET", "/records", null)).path("records"))
            assertEquals("r1", rec.path("client_id").asText(), "u2's list has only u2's record");
        assertInfo("u2", "r1", CHOSEN);
        assertEquals(401, http(null, "GET", "/records", null).code(), "no login, no list");
    }

    @Test @Order(7) void deletingARecordDeletesItsInfoAndNoInfoCanBeAddedAfterwards() throws Exception {
        assertEquals(204, putInfo("u1", "r2", info("a", "2", "보통", "b", "c", true, true)).code());
        assertTrue(infos("u1") >= 2);
        assertEquals(204, http("u1", "DELETE", "/records/r1", null).code());
        assertEquals(0, infos("u1", "r1"), "the info went with the record");
        assertEquals(1, infos("u1", "r2"), "the other record keeps its info");
        Reply gone = putInfo("u1", "r1", CHOSEN);
        assertEquals(410, gone.code(), "a deleted record takes no new info");
        assertEquals("record_deleted", error(gone), "the same answer PUT /records gives");
        assertEquals(0, infos("u1", "r1"));
        assertEquals(204, http("u1", "DELETE", "/records/r1", null).code(), "deleting again is fine");
        // a record the server never received can be deleted too (a send on its way), and then no info is taken for it either
        assertEquals(204, http("u1", "DELETE", "/records/ghost", null).code());
        assertEquals(410, putInfo("u1", "ghost", CHOSEN).code());
        assertEquals(0, infos("u1", "ghost"));
        // the list leaves the deleted record out, so there is no info for it either
        assertNull(listed("u1", "r1"));
        assertInfo("u1", "r2", info("a", "2", "보통", "b", "c", true, true));
        // u2's r1 is another record with the same app id
        assertInfo("u2", "r1", CHOSEN);
    }

    @Test @Order(8) void aDeleteAndAnInfoSentAtTheSameTimeNeverLeaveAnInfoBehind() throws Exception {
        person("u4", "동시에", "d0");
        for (int round = 0; round < 20; round++) {
            String id = "d" + round;
            if (round > 0) record("u4", id);
            assertEquals(204, putInfo("u4", id, CHOSEN).code());
            var both = new CompletableFuture<?>[]{
                CompletableFuture.supplyAsync(() -> { try { return putInfo("u4", id, info("x", "3", "쉬움", "y", "z", true, true)).code(); } catch (Exception e) { throw new RuntimeException(e); } }),
                CompletableFuture.supplyAsync(() -> { try { return http("u4", "DELETE", "/records/" + id, null).code(); } catch (Exception e) { throw new RuntimeException(e); } }),
            };
            CompletableFuture.allOf(both).get();
            int put = (Integer) both[0].get(), del = (Integer) both[1].get();
            assertTrue(put == 204 || put == 410, "the info answer was " + put);
            assertEquals(204, del);
            assertEquals(0, infos("u4", id), "round " + round + ": the record is deleted, so no info may stay (the info answer was " + put + ")");
            assertNull(listed("u4", id));
        }
    }

    @Test @Order(9) void sameRecordSentManyTimesAtOnceLeavesOneRowWithOneWholeInfo() throws Exception {
        person("u5", "한꺼번에", "race");
        var calls = new ArrayList<CompletableFuture<Integer>>();
        for (int i = 0; i < 8; i++) { int seed = i; calls.add(CompletableFuture.supplyAsync(() -> {
            try { return putInfo("u5", "race", info("재료" + seed, "s" + seed, "l" + seed, "n" + seed, "t" + seed, seed % 2 == 0, seed % 2 == 1)).code(); } catch (Exception e) { throw new RuntimeException(e); } })); }
        for (var c : calls) assertEquals(204, c.get());
        assertEquals(1, infos("u5", "race"));
        JsonNode kept = infoOf("u5", "race");
        int seed = Integer.parseInt(kept.path("serv").asText().substring(1));
        assertEquals(tree(info("재료" + seed, "s" + seed, "l" + seed, "n" + seed, "t" + seed, seed % 2 == 0, seed % 2 == 1)), kept, "one of the eight, whole: not a mix of two");
    }

    @Test @Order(10) void theTableItselfRefusesTextThatIsTooLongAndAnIdTheAppNeverMakes() {
        UUID u1 = userId("u1");
        String sqlInsert = "INSERT INTO app_service.record_info(user_id, client_id, ingr, serv, level, note, tip, serv_confirmed, level_confirmed) VALUES (?, ?, ?, ?, ?, ?, ?, false, false)";
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw1", "가".repeat(301), "", "", "", ""), "ingr over 300");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw2", "", "가".repeat(21), "", "", ""), "serv over 20");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw3", "", "", "가".repeat(21), "", ""), "level over 20");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw4", "", "", "", "가".repeat(61), ""), "note over 60");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw5", "", "", "", "", "가".repeat(121)), "tip over 120");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "bad id", "", "", "", "", ""), "an id the app never makes");
        assertThrows(Exception.class, () -> sql.update(sqlInsert, u1, "raw6", null, "", "", "", ""), "a box that is not there");
        assertEquals(0, infos("u1", "raw1") + infos("u1", "raw2") + infos("u1", "raw3") + infos("u1", "raw4") + infos("u1", "raw5") + infos("u1", "raw6"), "none of those was kept");
    }

    @Test @Order(11) void deletingTheAccountDeletesItsInfo() throws Exception {
        UUID u2 = userId("u2");
        assertEquals(1, infos("u2"));
        assertEquals(204, http("u2", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ?", Integer.class, u2));
        assertTrue(infos("u1") >= 1, "u1's info is still there");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id NOT IN (SELECT id FROM app_service.app_user)", Integer.class), "no info without an owner");
    }

    @Test @Order(12) void anAccountThatStaysForItsRewardsStillLosesItsInfo() throws Exception {
        // a person who took part in rewards keeps a pseudonymised user row and records (V11): the text they wrote is personal and must go anyway
        person("u6", "리워드받음", "k1", "k2");
        assertEquals(204, putInfo("u6", "k1", CHOSEN).code());
        assertEquals(204, putInfo("u6", "k2", info("재료", "1", "쉬움", "소개", "팁", true, true)).code());
        UUID u6 = userId("u6");
        sql.update("INSERT INTO reward.ledger(user_id, bucket, delta, kind, dedupe_key, created_by) VALUES (?, 'available', 1, 'adjust', 'fixture-info', 'admin:fixture')", u6);
        assertEquals(204, http("u6", "DELETE", "/me", null).code());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id = ? AND owner_id LIKE 'deleted:%'", Integer.class, u6), "the row stays, pseudonymised");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ?", Integer.class, u6), "but what they wrote does not");
    }

    @Test @Order(13) void theDeletionWorkersPurgeDeletesTheInfoToo() throws Exception {
        for (String u : List.of("o-gone", "o-keep")) { person(u, "닉" + u.substring(2), "w1"); assertEquals(204, putInfo(u, "w1", CHOSEN).code()); }
        assertEquals(200, send("auth-worker", "o-gone", "POST", "/internal/owners/o-gone/block", "application/json", HttpRequest.BodyPublishers.noBody()).code());
        assertEquals(410, putInfo("o-gone", "w1", info("x", "1", "쉬움", "y", "z", true, true)).code(), "a blocked owner's token is refused, so nothing is added or read any more");
        assertEquals(410, http("o-gone", "GET", "/records", null).code());
        UUID gone = userId("o-gone");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ?", Integer.class, gone), "blocking alone removes nothing yet");
        assertEquals(200, send("auth-worker", "o-gone", "POST", "/internal/owners/o-gone/purge", "application/json", HttpRequest.BodyPublishers.noBody()).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_info WHERE user_id = ?", Integer.class, gone));
        assertEquals(1, infos("o-keep"), "the other person's info is untouched");
        assertInfo("o-keep", "w1", CHOSEN);
    }
}
