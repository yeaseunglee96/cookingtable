package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** 오류 리포트 (S15P31E109-537): real HTTP + Flyway + disposable PostgreSQL 16. No model calls. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ErrorReportsIntegrationTest {
    static final String KEY = "itest-admin-key";
    static final String NO_STEPS = "{\"dish\":\"불고기\",\"labels\":[]}";
    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    String base;
    JdbcTemplate db;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE app_service_err");
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/app_service_err",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off", "--app.auth.mode=dev-header", "--app.admin-key=" + KEY);
        base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
        db = new JdbcTemplate(pg.getDatabase("postgres", "app_service_err"));
        assertEquals(201, http("er", null, "POST", "/users", "{\"nickname\":\"오류시험\"}").code());
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    Reply http(String owner, String adminKey, String method, String path, String body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8));
        if (owner != null) b.header("X-Owner-Id", owner);
        if (adminKey != null) b.header("X-Admin-Key", adminKey);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    int rows(String where) { return db.queryForObject("SELECT count(*) FROM app_service.error_report WHERE " + where, Integer.class); }
    int groupsOf(String where) { return db.queryForObject("SELECT count(DISTINCT fingerprint) FROM app_service.error_report WHERE " + where, Integer.class); }

    @Test @Order(1) void aRefusedShortRequestIsKeptWithItsStageCodeAndReasonAndTheAnswerIsUnchanged() throws Exception {
        // 422: no steps. The answer is the same Spring error body as before (no reason text leaks to the client).
        Reply r = http("er", null, "POST", "/publish/short/cards", NO_STEPS);
        assertEquals(422, r.code());
        assertFalse(r.body().toString().contains("dish 1~40"), "the reason stays on the server");
        assertEquals(1, rows("source = 'server' AND feature = 'short' AND stage = 'POST /api/app/v1/publish/short/cards' AND http_status = 422"
            + " AND error_class = 'ResponseStatusException' AND message LIKE 'dish 1~40%' AND location LIKE 'ShortRender.cards:%'"));
        // the same failure again lands in the same group
        http("er", null, "POST", "/publish/short/cards", NO_STEPS);
        assertEquals(1, groupsOf("true"));
        assertEquals(2, rows("true"));
    }

    @Test @Order(2) void loginProblemsAndUnknownAddressesAreNotKeptButBrokenRequestsToAMakingAddressAre() throws Exception {
        int before = rows("true");
        assertEquals(401, http(null, null, "POST", "/publish/short/cards", "{\"dish\":\"불고기\",\"labels\":[\"볶기\"]}").code());
        assertEquals(404, http("er", null, "GET", "/no-such-thing", null).code());
        assertEquals(409, http("other", null, "POST", "/users", "{\"nickname\":\"오류시험\"}").code());   // a coded refusal (-690)
        assertEquals(before, rows("true"), "401, 404 and a 4xx outside the making addresses leave no row");
        // -690: coded refusals keep their own status instead of counting as server errors (500)
        assertEquals(410, ErrorReports.statusOf(new Reward.Refusal(org.springframework.http.HttpStatus.GONE, "record_deleted")));
        assertEquals(429, ErrorReports.statusOf(new StepReader.Limit("member_daily_limit")));
        assertEquals(400, http("er", null, "POST", "/publish/short/cards", "{\"dish\":").code());
        assertEquals(before + 1, rows("true"));
        assertEquals(1, rows("http_status = 400 AND feature = 'short'"));
    }

    @Test @Order(3) void anAppReportIsKeptWithItsFeatureRecordAndCodeAndOldAppsStillWork() throws Exception {
        assertEquals(202, http(null, null, "POST", "/client-errors",
            "{\"where\":\"short.render\",\"message\":\"앱 서비스 오류(503)\",\"app_version\":\"0.4.0\",\"platform\":\"android\",\"feature\":\"short\",\"record_id\":\"rec-123\",\"status\":503}").code());
        assertEquals(1, rows("source = 'app' AND feature = 'short' AND stage = 'short.render' AND record_id = 'rec-123' AND http_status = 503 AND platform = 'android'"));
        // an older app sends only the four original fields; the feature comes from where
        assertEquals(202, http(null, null, "POST", "/client-errors", "{\"where\":\"analyze\",\"message\":\"frame 12 failed\",\"app_version\":\"0.4.0\",\"platform\":\"web\"}").code());
        assertEquals(202, http(null, null, "POST", "/client-errors", "{\"where\":\"analyze\",\"message\":\"frame 97 failed\",\"app_version\":\"0.4.0\",\"platform\":\"web\"}").code());
        assertEquals(2, rows("source = 'app' AND feature = 'read' AND stage = 'analyze'"));
        assertEquals(1, groupsOf("stage = 'analyze'"), "messages that differ only in numbers are one group");
        assertEquals(400, http(null, null, "POST", "/client-errors", "{\"where\":\"x\",\"message\":\"m\",\"feature\":\"" + "a".repeat(21) + "\"}").code());
    }

    @Test @Order(4) void theAdminListNeedsTheKeyAndGroupsTheSameErrorTogether() throws Exception {
        assertEquals(401, http(null, null, "GET", "/admin/error-reports", null).code());
        assertEquals(401, http(null, "wrong", "GET", "/admin/error-reports", null).code());
        int before = rows("true");
        Reply r = http(null, KEY, "GET", "/admin/error-reports?days=7", null);
        assertEquals(200, r.code());
        assertEquals(before, rows("true"), "asking for the list is never itself an error row");
        JsonNode groups = r.body().get("groups");
        assertEquals(4, groups.size(), "422 cards, 400 cards, app short.render, app analyze");
        assertEquals(4, r.body().get("totals").get("new").asInt());
        JsonNode cards = null;
        for (JsonNode g : groups) if (g.get("http_status").asInt(0) == 422) cards = g;
        assertNotNull(cards);
        assertEquals(2, cards.get("count").asInt());
        assertEquals("new", cards.get("state").asText());
        assertEquals(2, cards.get("recent").size());
        assertTrue(cards.get("last_at").asText().endsWith("Z"));
        for (JsonNode g : groups) if ("short.render".equals(g.get("stage").asText())) assertEquals("rec-123", g.get("recent").get(0).get("record_id").asText());
    }

    @Test @Order(5) void aGroupCanBeMarkedSeenThenFixedAndComesBackAsReopenedWhenItHappensAgain() throws Exception {
        String fp = db.queryForObject("SELECT fingerprint FROM app_service.error_report WHERE http_status = 422 LIMIT 1", String.class);
        assertEquals(401, http(null, null, "PATCH", "/admin/error-groups/" + fp, "{\"status\":\"seen\"}").code());
        assertEquals(422, http(null, KEY, "PATCH", "/admin/error-groups/" + fp, "{\"status\":\"done\"}").code());
        assertEquals(404, http(null, KEY, "PATCH", "/admin/error-groups/0000000000000000", "{\"status\":\"seen\"}").code());
        assertEquals(200, http(null, KEY, "PATCH", "/admin/error-groups/" + fp, "{\"status\":\"seen\",\"note\":\"단계 없는 요청, 앱에서 막을 것\"}").code());
        assertEquals(200, http(null, KEY, "PATCH", "/admin/error-groups/" + fp, "{\"status\":\"fixed\"}").code());
        JsonNode g = find(fp);
        assertEquals("fixed", g.get("state").asText());
        assertEquals("단계 없는 요청, 앱에서 막을 것", g.get("note").asText(), "a status change without a note keeps the note");
        // it happens again after being marked fixed
        db.update("UPDATE app_service.error_group SET status_at = now() - interval '1 minute' WHERE fingerprint = ?", fp);
        http("er", null, "POST", "/publish/short/cards", NO_STEPS);
        assertEquals("reopened", find(fp).get("state").asText());
        assertEquals(1, http(null, KEY, "GET", "/admin/error-reports", null).body().get("totals").get("reopened").asInt());
    }
    JsonNode find(String fp) throws Exception {
        for (JsonNode g : http(null, KEY, "GET", "/admin/error-reports", null).body().get("groups")) if (fp.equals(g.get("fingerprint").asText())) return g;
        return null;
    }

    @Test @Order(6) void withoutAKeyOnTheServerTheAdminAddressesDoNotExist() throws Exception {
        var bean = app.getBean(ErrorReports.class);
        String keep = bean.adminKey;
        bean.adminKey = "";
        try {
            assertEquals(404, http(null, KEY, "GET", "/admin/error-reports", null).code());
            assertEquals(404, http(null, "", "PATCH", "/admin/error-groups/x", "{\"status\":\"seen\"}").code());
        } finally { bean.adminKey = keep; }
    }

    @Test void addressesAreShapedSoIdsDoNotSplitGroups() {
        assertEquals("/api/app/v1/records/{id}/steps", ErrorReports.shape("/api/app/v1/records/r-2026-abc/steps"));
        assertEquals("/api/app/v1/publish/media/{id}", ErrorReports.shape("/api/app/v1/publish/media/2ea7f889226e462321930a191dd49ea6"));
        assertEquals("/api/app/v1/publish/short", ErrorReports.shape("/api/app/v1/publish/short"));
        assertTrue(ErrorReports.worthKeeping("/api/app/v1/users", 500));
        assertFalse(ErrorReports.worthKeeping("/api/app/v1/users", 409));
        assertFalse(ErrorReports.worthKeeping("/api/app/v1/admin/error-reports", 500));
        assertEquals("card", ErrorReports.featureOfWhere("sns.cards"));
        assertEquals("post", ErrorReports.featureOfWhere("blog.make"));
    }
}
