package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.ByteArrayInputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.ArrayList;
import java.util.Arrays;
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
 * 기록의 대표 사진 (S15P31E109-692) end to end: real HTTP, Flyway V1~V34, disposable PostgreSQL 16. No model calls, no shared DB.
 * The picture is a still from the person's video, so what is checked is who may read it, what is refused (type, size, bytes), and that it
 * leaves with the record and with the account.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class RecordCoverIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    record Reply(int code, byte[] body, HttpHeaders headers) {
        String header(String name) { return headers.firstValue(name).orElse(""); }
    }

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE cover_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/cover_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-deletion-callers=auth-worker", "--app.cover.max-per-user=3");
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
        return new Reply(r.statusCode(), r.body(), r.headers());
    }
    Reply http(String owner, String method, String path, Object body) throws Exception {
        return send(owner, null, method, path, "application/json", body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
    }
    JsonNode node(Reply r) throws Exception { return json.readTree(r.body()); }
    Reply put(String owner, String id, byte[] bytes) throws Exception { return put(owner, id, "image/jpeg", bytes); }
    Reply put(String owner, String id, String type, byte[] bytes) throws Exception {
        return send(owner, null, "PUT", "/records/" + id + "/cover", type, HttpRequest.BodyPublishers.ofByteArray(bytes));
    }
    Reply get(String owner, String id) throws Exception { return send(owner, null, "GET", "/records/" + id + "/cover", null, HttpRequest.BodyPublishers.noBody()); }

    /** the start and the end of a JPEG file around filler bytes: what the server checks is the first three */
    static byte[] jpeg(int size, int seed) {
        byte[] b = new byte[size];
        for (int i = 0; i < size; i++) b[i] = (byte) ((i * 31 + seed) % 251);
        b[0] = (byte) 0xFF; b[1] = (byte) 0xD8; b[2] = (byte) 0xFF; b[3] = (byte) 0xE0;
        if (size >= 6) { b[size - 2] = (byte) 0xFF; b[size - 1] = (byte) 0xD9; }
        return b;
    }
    void person(String owner, String nick, String... records) throws Exception {
        assertEquals(201, http(owner, "POST", "/users", Map.of("nickname", nick)).code());
        for (String r : records) record(owner, r);
    }
    void record(String owner, String id) throws Exception {
        assertEquals(200, http(owner, "PUT", "/records/" + id, Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-12", "duration_s", 60)).code());
    }
    UUID userId(String owner) { return sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner); }
    int covers(String owner) { return sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, userId(owner)); }
    int covers(String owner, String id) { return sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ? AND client_id = ?", Integer.class, userId(owner), id); }

    @Test @Order(1) void aPersonStoresAndReadsTheCoverOfTheirOwnRecordOnly() throws Exception {
        person("u1", "요리왕", "r1", "r2");
        person("u2", "집밥러", "r1");                       // the same app record id on another person's account
        assertEquals(401, put(null, "r1", jpeg(5000, 1)).code(), "no login");
        assertEquals(401, get(null, "r1").code());
        assertEquals(404, get("u1", "r1").code(), "nothing was sent yet");

        assertEquals(204, put("u1", "r1", jpeg(5000, 1)).code());
        Reply got = get("u1", "r1");
        assertEquals(200, got.code());
        assertArrayEquals(jpeg(5000, 1), got.body());
        assertEquals("image/jpeg", got.header("content-type"));
        assertTrue(got.header("cache-control").contains("private") && got.header("cache-control").contains("no-cache"), got.header("cache-control"));
        assertEquals("nosniff", got.header("x-content-type-options"));

        // sending again replaces it, as one row
        var before = sql.queryForObject("SELECT updated_at FROM app_service.record_cover WHERE user_id = ? AND client_id = 'r1'", java.sql.Timestamp.class, userId("u1"));
        assertEquals(204, put("u1", "r1", jpeg(7000, 2)).code());
        assertArrayEquals(jpeg(7000, 2), get("u1", "r1").body());
        assertEquals(1, covers("u1", "r1"));
        assertTrue(sql.queryForObject("SELECT updated_at FROM app_service.record_cover WHERE user_id = ? AND client_id = 'r1'", java.sql.Timestamp.class, userId("u1")).after(before));

        // someone else's record, a record the server never got, and an id the app never makes
        assertEquals(404, get("u2", "r1").code(), "u2's own r1 has no cover, and u1's is not u2's");
        assertEquals(204, put("u2", "r1", jpeg(3000, 3)).code());
        assertArrayEquals(jpeg(7000, 2), get("u1", "r1").body(), "u2's cover did not touch u1's");
        assertEquals(404, put("u1", "nope", jpeg(3000, 4)).code(), "the record is not on the server");
        assertEquals(404, get("u1", "nope").code());
        assertEquals(404, put("u2", "r2", jpeg(3000, 4)).code(), "u1's record r2 is not u2's");
        assertEquals(400, put("u1", "a.b", jpeg(3000, 4)).code(), "an id the app never makes");
        assertEquals(400, get("u1", "a.b").code());
        assertEquals(401, put("stranger", "r1", jpeg(3000, 4)).code(), "a login without an account");
    }

    @Test @Order(2) void onlyJpegFilesUnderTheLimitAreKept() throws Exception {
        byte[] good = get("u1", "r1").body();
        // the Content-Type must say JPEG
        assertEquals(415, put("u1", "r1", "text/plain", jpeg(1000, 5)).code());
        assertEquals(415, put("u1", "r1", "image/png", jpeg(1000, 5)).code());
        assertEquals(415, put("u1", "r1", "application/json", jpeg(1000, 5)).code());
        // and so must the bytes, whatever the label says
        byte[] png = new byte[2000]; Arrays.fill(png, (byte) 7);
        png[0] = (byte) 0x89; png[1] = 'P'; png[2] = 'N'; png[3] = 'G';
        assertEquals(422, put("u1", "r1", png).code(), "a PNG labelled image/jpeg");
        assertEquals(422, put("u1", "r1", "<svg onload=alert(1)>".getBytes()).code(), "an SVG labelled image/jpeg");
        assertEquals(422, put("u1", "r1", new byte[0]).code(), "an empty body");
        assertEquals(422, put("u1", "r1", new byte[]{(byte) 0xFF, (byte) 0xD8, (byte) 0xFF}).code(), "only the three first bytes");
        // the limit is 300 KB = 307200 bytes
        assertEquals(204, put("u1", "r1", jpeg(307_200, 6)).code(), "exactly at the limit");
        assertEquals(307_200, get("u1", "r1").body().length);
        assertEquals(413, put("u1", "r1", jpeg(307_201, 7)).code(), "one byte over");
        assertEquals(307_200, get("u1", "r1").body().length, "a refused cover does not replace the one kept");
        // a body of unknown length (chunked) is cut off at the limit too, without being read to the end
        var chunked = HttpRequest.BodyPublishers.ofInputStream(() -> new ByteArrayInputStream(jpeg(400_000, 8)));
        assertEquals(413, send("u1", null, "PUT", "/records/r1/cover", "image/jpeg", chunked).code());
        assertEquals(307_200, get("u1", "r1").body().length);
        assertEquals(204, put("u1", "r1", good).code(), "back to a small one");
        assertArrayEquals(good, get("u1", "r1").body());
        assertEquals(1, covers("u1", "r1"));
    }

    @Test @Order(3) void theTableItselfRefusesWhatIsNotAJpegOrIsTooBig() {
        UUID u1 = userId("u1");
        assertThrows(Exception.class, () -> sql.update("INSERT INTO app_service.record_cover(user_id, client_id, jpeg) VALUES (?, 'raw1', ?)", u1, new byte[]{1, 2, 3, 4, 5}),
            "not a JPEG");
        assertThrows(Exception.class, () -> sql.update("INSERT INTO app_service.record_cover(user_id, client_id, jpeg) VALUES (?, 'raw2', ?)", u1, jpeg(307_201, 1)),
            "over 300 KB");
        assertThrows(Exception.class, () -> sql.update("INSERT INTO app_service.record_cover(user_id, client_id, jpeg) VALUES (?, 'bad id', ?)", u1, jpeg(100, 1)),
            "an id the app never makes");
        assertEquals(1, covers("u1"), "none of those was kept");
    }

    @Test @Order(4) void theRecordListSaysWhichRecordsHaveACover() throws Exception {
        JsonNode list = node(http("u1", "GET", "/records", null)).path("records");
        assertEquals(2, list.size());
        for (JsonNode r : list) assertEquals(r.path("client_id").asText().equals("r1"), r.path("has_cover").asBoolean(), r.toString());
        assertTrue(node(http("u2", "GET", "/records", null)).path("records").get(0).path("has_cover").asBoolean(), "u2 has its own");
        // an account with no cover at all answers false, not a missing field
        person("u7", "표지없음", "x1");
        assertTrue(node(http("u7", "GET", "/records", null)).path("records").get(0).has("has_cover"));
        assertFalse(node(http("u7", "GET", "/records", null)).path("records").get(0).path("has_cover").asBoolean());
        assertEquals(204, http("u7", "DELETE", "/me", null).code());
    }

    @Test @Order(5) void deletingARecordDeletesItsCoverAndNoCoverCanBeAddedAfterwards() throws Exception {
        assertEquals(204, put("u1", "r2", jpeg(4000, 9)).code());
        assertEquals(2, covers("u1"));
        assertEquals(204, http("u1", "DELETE", "/records/r1", null).code());
        assertEquals(0, covers("u1", "r1"), "the cover went with the record");
        assertEquals(1, covers("u1", "r2"), "the other record keeps its cover");
        assertEquals(404, get("u1", "r1").code());
        Reply gone = put("u1", "r1", jpeg(4000, 10));
        assertEquals(410, gone.code(), "a deleted record takes no new cover");
        assertEquals("record_deleted", node(gone).path("error").asText(), "the same answer PUT /records gives");
        assertEquals(0, covers("u1", "r1"));
        assertEquals(204, http("u1", "DELETE", "/records/r1", null).code(), "deleting again is fine");
        // a record the server never received can be deleted too (a send on its way), and then no cover is taken for it either
        assertEquals(204, http("u1", "DELETE", "/records/ghost", null).code());
        assertEquals(410, put("u1", "ghost", jpeg(4000, 11)).code());
        assertEquals(0, covers("u1", "ghost"));
        // the list leaves the deleted record out, so there is no has_cover for it either
        assertEquals(List.of("r2"), names(node(http("u1", "GET", "/records", null)).path("records")));
        // u2's r1 is another record with the same app id
        assertArrayEquals(jpeg(3000, 3), get("u2", "r1").body());
    }
    List<String> names(JsonNode records) { var out = new ArrayList<String>(); for (JsonNode r : records) out.add(r.path("client_id").asText()); return out; }

    @Test @Order(6) void aDeleteAndANewCoverSentAtTheSameTimeNeverLeaveACoverBehind() throws Exception {
        person("u4", "동시에", "d0");
        for (int round = 0; round < 20; round++) {
            final int seed = round;
            String id = "d" + round;
            if (round > 0) record("u4", id);
            assertEquals(204, put("u4", id, jpeg(2000, seed)).code());
            var both = new CompletableFuture<?>[]{
                CompletableFuture.supplyAsync(() -> { try { return put("u4", id, jpeg(2500, seed)).code(); } catch (Exception e) { throw new RuntimeException(e); } }),
                CompletableFuture.supplyAsync(() -> { try { return http("u4", "DELETE", "/records/" + id, null).code(); } catch (Exception e) { throw new RuntimeException(e); } }),
            };
            CompletableFuture.allOf(both).get();
            int put = (Integer) both[0].get(), del = (Integer) both[1].get();
            assertTrue(put == 204 || put == 410, "the cover answer was " + put);
            assertEquals(204, del);
            assertEquals(0, covers("u4", id), "round " + round + ": the record is deleted, so no cover may stay (the cover answer was " + put + ")");
            assertEquals(404, get("u4", id).code());
        }
    }

    @Test @Order(7) void sameRecordSentManyTimesAtOnceLeavesOneRow() throws Exception {
        person("u5", "한꺼번에", "race");
        var calls = new ArrayList<CompletableFuture<Integer>>();
        for (int i = 0; i < 8; i++) { int seed = i; calls.add(CompletableFuture.supplyAsync(() -> { try { return put("u5", "race", jpeg(1000 + seed * 100, seed)).code(); } catch (Exception e) { throw new RuntimeException(e); } })); }
        for (var c : calls) assertEquals(204, c.get());
        assertEquals(1, covers("u5", "race"));
        byte[] kept = get("u5", "race").body();
        assertTrue(kept.length >= 1000 && kept.length <= 1700, "one of the eight, whole: " + kept.length);
    }

    @Test @Order(8) void onePersonKeepsOnlyALimitedNumberOfCovers() throws Exception {
        // this server runs with app.cover.max-per-user=3
        person("u3", "많이찍음", "c1", "c2", "c3", "c4");
        for (String id : List.of("c1", "c2", "c3")) assertEquals(204, put("u3", id, jpeg(1500, 1)).code());
        assertEquals(409, put("u3", "c4", jpeg(1500, 1)).code(), "a fourth new cover");
        assertEquals(0, covers("u3", "c4"));
        assertEquals(204, put("u3", "c1", jpeg(1600, 2)).code(), "replacing one that exists is not a new cover");
        assertEquals(204, http("u3", "DELETE", "/records/c2", null).code());
        assertEquals(204, put("u3", "c4", jpeg(1500, 3)).code(), "deleting a record frees its place");
        assertEquals(3, covers("u3"));
        assertEquals(204, http("u3", "DELETE", "/me", null).code());
    }

    @Test @Order(9) void deletingTheAccountDeletesItsCovers() throws Exception {
        UUID u2 = userId("u2");
        assertEquals(1, covers("u2"));
        assertEquals(204, http("u2", "DELETE", "/me", null).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, u2));
        assertEquals(1, covers("u1"), "u1's cover is still there");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id NOT IN (SELECT id FROM app_service.app_user)", Integer.class), "no cover without an owner");
    }

    @Test @Order(10) void anAccountThatStaysForItsRewardsStillLosesItsCovers() throws Exception {
        // a person who took part in rewards keeps a pseudonymised user row and records (V11): the pictures are personal and must go anyway
        person("u6", "리워드받음", "k1", "k2");
        assertEquals(204, put("u6", "k1", jpeg(2000, 1)).code());
        assertEquals(204, put("u6", "k2", jpeg(2000, 2)).code());
        UUID u6 = userId("u6");
        sql.update("INSERT INTO reward.ledger(user_id, bucket, delta, kind, dedupe_key, created_by) VALUES (?, 'available', 1, 'adjust', 'fixture-cover', 'admin:fixture')", u6);
        assertEquals(204, http("u6", "DELETE", "/me", null).code());
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id = ? AND owner_id LIKE 'deleted:%'", Integer.class, u6), "the row stays, pseudonymised");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, u6), "but the pictures do not");
    }

    @Test @Order(11) void theDeletionWorkersPurgeDeletesTheCoversToo() throws Exception {
        for (String u : List.of("o-gone", "o-keep")) { person(u, "닉" + u.substring(2), "w1"); assertEquals(204, put(u, "w1", jpeg(2000, 1)).code()); }
        assertEquals(200, send("auth-worker", "o-gone", "POST", "/internal/owners/o-gone/block", "application/json", HttpRequest.BodyPublishers.noBody()).code());
        assertEquals(410, get("o-gone", "w1").code(), "a blocked owner's token is refused, so nothing is read or added any more");
        assertEquals(410, put("o-gone", "w1", jpeg(2000, 2)).code());
        UUID gone = userId("o-gone");
        assertEquals(1, sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, gone), "blocking alone removes nothing yet");
        assertEquals(200, send("auth-worker", "o-gone", "POST", "/internal/owners/o-gone/purge", "application/json", HttpRequest.BodyPublishers.noBody()).code());
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.record_cover WHERE user_id = ?", Integer.class, gone));
        assertEquals(1, covers("o-keep"), "the other person's cover is untouched");
    }
}
