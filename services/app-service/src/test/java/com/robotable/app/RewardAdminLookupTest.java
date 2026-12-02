package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-550 (found reviewing the operator screens, MR !439): an operator asking about an id that does not exist gets
 * 404 with a code instead of 500, and GET /admin/rewards/me tells the app who is an operator and whether rewards are on.
 * Two servers on one disposable PostgreSQL 16: rewards on and rewards off.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class RewardAdminLookupTest {
    EmbeddedPostgres pg;
    ConfigurableApplicationContext on, off;
    String baseOn, baseOff;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    ConfigurableApplicationContext start(String dbName, boolean rewards) {
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE " + dbName);
        return new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/" + dbName,
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.reward.enabled=" + rewards, "--app.reward.payout-provider=mock",
            "--app.reward.send-interval-ms=3600000", "--app.dev-admin-owners=boss");
    }
    static String base(ConfigurableApplicationContext c) { return "http://127.0.0.1:" + c.getEnvironment().getProperty("local.server.port") + "/api/app/v1"; }

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        on = start("lookup_on", true); off = start("lookup_off", false);
        baseOn = base(on); baseOff = base(off);
    }
    @AfterAll void stop() throws Exception { if (on != null) on.close(); if (off != null) off.close(); if (pg != null) pg.close(); }

    Reply http(String base, String owner, String method, String path, Object body) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(base + path)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        if (owner != null) b.header("X-Owner-Id", owner);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 && r.headers().firstValue("content-type").orElse("").contains("json") ? json.readTree(r.body()) : null);
    }
    void refused(Reply r, int status, String code, String what) {
        assertEquals(status, r.code(), what + ": " + r.body());
        assertEquals(code, r.body().path("error").asText(), what);
    }

    @Test void unknownIdsAreNotFoundWithACode() throws Exception {
        String sub = UUID.randomUUID().toString(), pay = UUID.randomUUID().toString();
        refused(http(baseOn, "boss", "POST", "/admin/rewards/submissions/" + sub + "/approve", null), 404, "no_submission", "approve");
        refused(http(baseOn, "boss", "POST", "/admin/rewards/submissions/" + sub + "/reject", Map.of("reason", "없음")), 404, "no_submission", "reject");
        refused(http(baseOn, "boss", "POST", "/admin/rewards/submissions/" + sub + "/revoke", Map.of("reason", "없음")), 404, "no_submission", "revoke");
        refused(http(baseOn, "boss", "POST", "/admin/rewards/payouts/" + pay + "/approve", null), 404, "no_payout", "payout approve");
        refused(http(baseOn, "boss", "POST", "/admin/rewards/payouts/" + pay + "/cancel", null), 404, "no_payout", "payout cancel");
        assertEquals(0, on.getBean(JdbcTemplate.class).queryForObject("SELECT count(*) FROM reward.admin_action", Integer.class), "nothing recorded");
    }

    @Test void meSaysWhoIsAnOperatorAndWhetherRewardsAreOn() throws Exception {
        Reply a = http(baseOn, "boss", "GET", "/admin/rewards/me", null);
        assertEquals(200, a.code());
        assertEquals("admin:boss", a.body().path("operator").asText());
        assertTrue(a.body().path("rewards_enabled").asBoolean());
        Reply b = http(baseOff, "boss", "GET", "/admin/rewards/me", null);
        assertEquals(200, b.code(), "an operator still gets an answer while rewards are off");
        assertFalse(b.body().path("rewards_enabled").asBoolean());
        assertEquals(403, http(baseOn, "someone", "GET", "/admin/rewards/me", null).code(), "not an operator");
        assertEquals(403, http(baseOff, "someone", "GET", "/admin/rewards/me", null).code());
    }
}
