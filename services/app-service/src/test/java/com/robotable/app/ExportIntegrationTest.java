package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 학습용 내보내기 기록 (S15P31E109-530) end to end: real HTTP, Flyway V1~V14, disposable PostgreSQL 16.
 * Export → withdrawal → pre-training check → copy marked → account deletion, plus a consent change racing an export.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ExportIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    CandidateExport exporter;
    String base;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}
    @TempDir Path tmp;
    UUID batch1;
    String r1, r2, r3;

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE export_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/export_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.dev-admin-owners=boss");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        sql = app.getBean(JdbcTemplate.class);
        exporter = app.getBean(CandidateExport.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    // a record with confirmed steps and a training consent; returns its internal id
    String record(String owner, String clientId, boolean train) throws Exception {
        assertEquals(200, http(owner, "PUT", "/records/" + clientId, Map.of("dish", "김치볶음밥", "recorded_on", "2026-11-09", "duration_s", 60)).code());
        var steps = List.of(Map.of("label", "썰기", "start_s", 0, "end_s", 30), Map.of("label", "볶기", "start_s", 30, "end_s", 60));
        assertEquals(201, http(owner, "POST", "/records/" + clientId + "/steps", Map.of("base_revision", 0, "analyzer", "manual", "steps", steps)).code());
        assertEquals(200, http(owner, "PUT", "/records/" + clientId + "/consent", Map.of("train", train)).code());
        return sql.queryForObject("SELECT r.id::text FROM app_service.record r JOIN app_service.app_user u ON u.id = r.user_id WHERE u.owner_id = ? AND r.client_id = ?",
            String.class, owner, clientId);
    }
    JsonNode needed() throws Exception { return http("boss", "GET", "/admin/exports/action-needed", null).body(); }

    @Test @Order(1) void anExportRecordsWhatWentWhereUnderWhichConsent() throws Exception {
        for (String u : List.of("u1", "u2", "u3")) assertEquals(201, http(u, "POST", "/users", Map.of("nickname", "사람" + u)).code());
        r1 = record("u1", "a1", true); r2 = record("u1", "a2", false); r3 = record("u2", "b1", true);
        Path dir = tmp.resolve("first");
        assertEquals(2, exporter.export(dir), "only records with training consent");
        batch1 = exporter.lastBatch;
        JsonNode b = http("boss", "GET", "/admin/exports/" + batch1, null).body();
        assertEquals("complete", b.path("state").asText());
        assertEquals("candidate_csv", b.path("kind").asText());
        assertEquals(dir.toAbsolutePath().toString(), b.path("destination").asText(), "where the copy lives");
        assertEquals(CandidateExport.sha256(Files.readAllBytes(dir.resolve("manifest.csv"))), b.path("manifest_sha256").asText());
        assertEquals(2, b.path("items").size());
        for (JsonNode i : b.path("items")) assertEquals(1, i.path("consent_seq").asInt(), "the consent version at export time");
        assertFalse(b.toString().contains(r2), "the record without consent is not in the batch");
        assertEquals(403, http("u1", "GET", "/admin/exports/action-needed", null).code(), "operators only");
        JsonNode n = needed();
        assertEquals("exclude", n.path("policy").asText(), "decided 2026-11-09: take withdrawn data out of training");
        assertEquals(0, n.path("count").asInt());
    }

    @Test @Order(2) void aWithdrawalAfterTheExportIsSeenAndSkippedBeforeTraining() throws Exception {
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", false)).code());
        JsonNode n = needed();
        assertEquals(1, n.path("count").asInt());
        assertEquals(r1, n.path("rows").get(0).path("record_id").asText());
        assertEquals("consent_off", n.path("rows").get(0).path("now_state").asText());
        assertEquals("exclude", n.path("rows").get(0).path("required").asText());
        JsonNode tc = http("boss", "POST", "/admin/exports/" + batch1 + "/training-check", Map.of("purpose", "training_start")).body();
        assertEquals(1, tc.path("use").asInt());
        assertEquals(1, tc.path("skip").asInt());
        for (JsonNode i : tc.path("items"))
            assertEquals(i.path("record_id").asText().equals(r1) ? "skip" : "use", i.path("decision").asText());
        JsonNode checks = http("boss", "GET", "/admin/exports/" + batch1, null).body().path("checks");
        assertEquals(1, checks.size());
        assertEquals("admin:boss", checks.get(0).path("checked_by").asText(), "who checked (the operator id from Caller.Admin)");
        assertEquals(404, http("boss", "POST", "/admin/exports/" + UUID.randomUUID() + "/training-check", Map.of("purpose", "x")).code());
    }

    @Test @Order(3) void copiesOnlyMoveForward() throws Exception {
        assertEquals(400, http("boss", "POST", "/admin/exports/" + batch1 + "/copies", Map.of("item_ref", r1 + ".csv", "state", "present")).code());
        Reply ex = http("boss", "POST", "/admin/exports/" + batch1 + "/copies", Map.of("item_ref", r1 + ".csv", "state", "excluded"));
        assertEquals(200, ex.code(), String.valueOf(ex.body()));
        assertEquals(0, needed().path("count").asInt(), "excluded is what the policy asks");
        assertEquals(200, http("boss", "POST", "/admin/exports/" + batch1 + "/copies", Map.of("item_ref", r1 + ".csv", "state", "deleted")).code());
        assertEquals(409, http("boss", "POST", "/admin/exports/" + batch1 + "/copies", Map.of("item_ref", r1 + ".csv", "state", "excluded")).code(), "no going back");
        assertEquals(404, http("boss", "POST", "/admin/exports/" + batch1 + "/copies", Map.of("item_ref", "nope.csv", "state", "excluded")).code());
        assertEquals(200, http("u1", "PUT", "/records/a1/consent", Map.of("train", true)).code());
        JsonNode tc = http("boss", "POST", "/admin/exports/" + batch1 + "/training-check", Map.of("purpose", "training_start")).body();
        for (JsonNode i : tc.path("items")) if (i.path("record_id").asText().equals(r1))
            assertEquals("copy_deleted", i.path("reason").asText(), "a deleted copy is not used even after consenting again");
    }

    @Test @Order(4) void deletedAccountsLeaveTrainingIncludingRecordsKeptForRewards() throws Exception {
        assertEquals(204, http("u2", "DELETE", "/me", null).code());
        JsonNode n = needed();
        assertTrue(n.toString().contains(r3) && n.toString().contains("record_deleted"), "the copy of a deleted record is listed");
        // a person who took part in rewards keeps a pseudonymized user row and records (V11). Same state, made directly:
        String r4 = record("u3", "c1", true);
        assertEquals(2, exporter.export(tmp.resolve("second")), "a1 again (consent on) and c1");
        UUID batch2 = exporter.lastBatch;
        sql.update("UPDATE app_service.app_user SET owner_id = 'deleted:' || id WHERE owner_id = 'u3'");
        JsonNode rows = needed().path("rows");
        boolean seen = false;
        for (JsonNode r : rows) if (r.path("record_id").asText().equals(r4)) { seen = true; assertEquals("account_deleted", r.path("now_state").asText()); assertEquals(batch2.toString(), r.path("batch_id").asText()); }
        assertTrue(seen, "a pseudonymized account's copy is listed even though its record and consent are kept");
        assertEquals(1, exporter.export(tmp.resolve("third")), "and it is not exported again");
    }

    @Test @Order(5) void aConsentChangeAndAnExportHappenOneAfterTheOther() throws Exception {
        assertEquals(201, http("u4", "POST", "/users", Map.of("nickname", "경쟁")).code());
        String r5 = record("u4", "d1", true);
        javax.sql.DataSource ds = app.getBean(javax.sql.DataSource.class);
        try (Connection c = ds.getConnection()) {
            c.setAutoCommit(false);
            // the same order as AppApi.consent: lock the record, add the next consent row, not committed yet
            try (var st = c.prepareStatement("SELECT id FROM app_service.record WHERE id = ?::uuid FOR UPDATE")) { st.setString(1, r5); st.executeQuery(); }
            try (var st = c.prepareStatement("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?::uuid, 2, false)")) { st.setString(1, r5); st.executeUpdate(); }
            CompletableFuture<Integer> export = CompletableFuture.supplyAsync(() -> {
                try { return exporter.export(tmp.resolve("race")); } catch (Exception e) { throw new RuntimeException(e); }
            });
            Thread.sleep(500);
            assertFalse(export.isDone(), "the export waits for the consent change");
            c.commit();
            export.get(30, TimeUnit.SECONDS);
        }
        assertFalse(Files.exists(tmp.resolve("race").resolve(r5 + ".csv")), "the withdrawal that came first is respected");
        assertEquals(0, sql.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id = ? AND record_id = ?::uuid", Integer.class, exporter.lastBatch, r5));
    }
}
