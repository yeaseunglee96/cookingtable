package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-923 (장효준 결정 2026-11-17): the app is handed out only through the recruitment link and everyone who has it agreed to
 * training use, so the app no longer asks. With app.training.consent-by-default (production: TRAINING_CONSENT_BY_DEFAULT=true) a record
 * seen for the first time gets one train=true event; V54 gives one to every record that is not consented yet, except deleted records.
 * No provider or model calls.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class TrainingConsentDefaultIntegrationTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    JdbcTemplate db;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE consent_default_test");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/consent_default_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.video.sweep-initial-delay-ms=3600000", "--app.training.consent-by-default=true");
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        db = app.getBean(JdbcTemplate.class);
        assertEquals(201, http("c1", "POST", "/users", Map.of("nickname", "동의기본")));
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    int http(String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        return client.send(b.build(), HttpResponse.BodyHandlers.discarding()).statusCode();
    }
    static Map<String, Object> record(String dish) { return Map.of("dish", dish, "recorded_on", "2026-11-17", "duration_s", 219, "share_mark", true); }
    UUID id(String clientId) { return db.queryForObject("SELECT id FROM app_service.record WHERE client_id = ?", UUID.class, clientId); }
    List<Boolean> events(UUID record) { return db.queryForList("SELECT train FROM app_service.consent_event WHERE record_id = ? ORDER BY seq", Boolean.class, record); }

    @Test void aNewRecordIsConsentedOnceAndAnEarlierChoiceIsKept() throws Exception {
        assertEquals(200, http("c1", "PUT", "/records/n1", record("라면")));
        assertEquals(List.of(true), events(id("n1")));
        // the app sends the record again (sync, a second phone): no second event
        assertEquals(200, http("c1", "PUT", "/records/n1", record("라면")));
        assertEquals(List.of(true), events(id("n1")));
        // a record that already has events keeps them as they are (an older app's choice is history, V54 handles the rest)
        assertEquals(200, http("c1", "PUT", "/records/n1/consent", Map.of("train", false)));
        assertEquals(200, http("c1", "PUT", "/records/n1", record("라면")));
        assertEquals(List.of(true, false), events(id("n1")));
    }

    @Test void v54ConsentsEveryRecordThatIsNotConsentedExceptDeletedOnes() throws Exception {
        UUID user = db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'c1'", UUID.class);
        // records as production has them: none, switched off, already on, and deleted (deleting switches consent off)
        for (String c : List.of("m-none", "m-off", "m-on", "m-gone"))
            db.update("INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s, share_mark) VALUES (?,?,?,?,DATE '2026-11-10',60,true)",
                UUID.randomUUID(), user, c, "볶음밥");
        db.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?,1,true),(?,2,false)", id("m-off"), id("m-off"));
        db.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?,1,true)", id("m-on"));
        db.update("INSERT INTO app_service.consent_event(record_id, seq, train) VALUES (?,1,true),(?,2,false)", id("m-gone"), id("m-gone"));
        db.update("INSERT INTO app_service.record_tombstone(user_id, client_id) VALUES (?, 'm-gone')", user);

        String v54 = Files.readString(Path.of("src/main/resources/db/migration/V54__all_records_training_consent.sql"), StandardCharsets.UTF_8);
        db.execute(v54);

        assertEquals(List.of(true), events(id("m-none")));
        assertEquals(List.of(true, false, true), events(id("m-off")), "switched off earlier: a new true event, the old ones stay");
        assertEquals(List.of(true), events(id("m-on")), "already consented: nothing added");
        assertEquals(List.of(true, false), events(id("m-gone")), "a deleted record stays off so its video is removed");
    }
}
