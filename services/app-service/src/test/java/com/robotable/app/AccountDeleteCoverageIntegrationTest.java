package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.regex.Pattern;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-938 (장효준 결정 2026-11-17: "DB가 거부해 탈퇴가 실패할 것을 확실하게 막아야 한다").
 * 계정 삭제(DELETE /me, 로그인 서비스 삭제 작업 OwnerDeletionApi.purge도 같은 AppApi.purgeUser)가 외래 키로 거부되어 500이 된 일이 두 번 있었다:
 * S15P31E109-919(analysis_result_binding)와 V55의 participation_payout(대시보드에서 지급·보류·거절을 받은 사람).
 *
 * 1) 구조 시험: 실제 DB의 외래 키 전부를 읽어, 계정 삭제가 지우는 표를 가리키는 모든 표가 삭제 코드에서 지워지거나(DELETE FROM),
 *    지워지는 표를 따라 함께 지워지거나(ON DELETE CASCADE), 리워드 증거로 남기는 표(KEPT)인지 본다. 새 표가 생겨 계정 삭제를 막으면 여기서 실패한다.
 * 2) 동작 시험: 관련 표마다 줄을 넣은 계정을 지우면 204이고 남겨야 할 것(지급·보냄 기록과 그 이력, 가명 처리된 사용자 행)만 남는다.
 * 3) 장효준 결정 2026-11-17: 지급(paid)했지만 아직 보내지 않은 돈이 있으면 그 돈을 보낼 수 있도록 이름·전화(participation_contact)만 남기고,
 *    운영자가 마지막 지급을 "보냄"(sent)으로 기록하는 순간 지운다. 보낼 돈이 없으면 탈퇴할 때 바로 지운다.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class AccountDeleteCoverageIntegrationTest {
    static final String ORIGIN = "https://dash.example.test", KEY = "k".repeat(48), CAMPAIGN = "ssafy-20261113-online";

    /**
     * 계정 삭제가 지우지 않고 남기는 표와 그 까닭. 여기 있는 표는 삭제 코드가 "남길지"를 판단할 때 반드시 읽어야 하므로(rewarded·kept),
     * 표 이름이 purgeUserRows 안에 나와야 한다. 새 표를 여기에 더할 때는 그 표 때문에 사용자 행이나 기록이 남도록 삭제 코드도 고친다.
     */
    static final Map<String, String> KEPT = Map.of(
        "reward.submission", "리워드 제출: 무엇에 얼마를 줬는지의 증거. 기록과 사용자 행(가명)이 남는다",
        "reward.bonus", "추가 리워드: 같은 이유로 남는다(근거 주소·메모만 지운다)",
        "reward.ledger", "원화 장부",
        "reward.payout", "출금 요청",
        "reward.account", "원화 잔액",
        "reward.point_account", "시간 비례 포인트 잔액",
        "reward.point_ledger", "시간 비례 포인트 장부",
        "app_service.participation_payout", "모집 영상 지급 기록: paid·sent만 남고 나머지(held·rejected)는 지운다",
        "app_service.participation_contact", "모집 신청 이름·전화: 아직 보내지 않은 지급(paid)이 있으면 보낼 때까지만 남는다(보내면 ParticipationPayouts.decide가 지운다)");

    /** 계정 삭제가 일부 줄만 지우는 표(남는 줄이 있음). 이 표를 따라 CASCADE로 지워지는 표도 함께 남을 수 있다 */
    static final Set<String> PARTIAL = Set.of("app_service.app_user", "app_service.record", "app_service.participation_registration",
        "app_service.participation_payout", "app_service.participation_payout_event", "app_service.participation_contact");

    EmbeddedPostgres pg;
    ConfigurableApplicationContext app;
    JdbcTemplate sql;
    String base, internal;
    final HttpClient client = HttpClient.newHttpClient();
    final JsonMapper json = JsonMapper.builder().build();
    record Reply(int code, JsonNode body) {}

    @BeforeAll void start() throws Exception {
        pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE delete_coverage_test");
        Path key = Files.createTempFile("dash-key", ".txt");
        Files.writeString(key, KEY);
        app = new SpringApplicationBuilder(Application.class).run("--server.port=0",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/delete_coverage_test",
            "--spring.datasource.username=postgres", "--spring.datasource.password=", "--spring.main.banner-mode=off",
            "--app.auth.mode=dev-header", "--app.video.sweep-initial-delay-ms=3600000",
            "--app.dashboard.key-file=" + key, "--app.dashboard.public-origin=" + ORIGIN);
        String port = app.getEnvironment().getProperty("local.server.port");
        base = "http://127.0.0.1:" + port + "/api/app/v1";
        internal = "http://127.0.0.1:" + port + "/internal/dashboard/v1/rewards";
        sql = app.getBean(JdbcTemplate.class);
    }
    @AfterAll void stop() throws Exception { if (app != null) app.close(); if (pg != null) pg.close(); }

    // ---------- 1) 구조: 모든 외래 키 ----------

    /** the text of AppApi.purgeUserRows: what the deletion names */
    static String purgeSource() throws Exception {
        String src = Files.readString(Path.of("src/main/java/com/robotable/app/AppApi.java"));
        int from = src.indexOf("private void purgeUserRows(UUID user) {");
        assertTrue(from > 0, "AppApi.purgeUserRows not found");
        int to = src.indexOf("\n    }\n", from);
        return src.substring(from, to);
    }

    record Fk(String child, String parent, char onDelete, String name) {}

    List<Fk> foreignKeys() {
        return sql.query("""
            SELECT cn.nspname || '.' || c.relname AS child, pn.nspname || '.' || p.relname AS parent, k.confdeltype AS on_delete, k.conname
              FROM pg_constraint k
              JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace cn ON cn.oid = c.relnamespace
              JOIN pg_class p ON p.oid = k.confrelid JOIN pg_namespace pn ON pn.oid = p.relnamespace
             WHERE k.contype = 'f' ORDER BY 1, 2, 4""",
            (rs, i) -> new Fk(rs.getString(1), rs.getString(2), rs.getString(3).charAt(0), rs.getString(4)));
    }

    @Test void everyForeignKeyIntoADeletedTableIsHandledByTheAccountDeletion() throws Exception {
        String purge = purgeSource();
        List<Fk> fks = foreignKeys();
        Set<String> explicit = new TreeSet<>();
        for (Fk f : fks) if (Pattern.compile("DELETE FROM " + Pattern.quote(f.child()) + "\\b").matcher(purge).find()) explicit.add(f.child());
        // a table is emptied of the account's rows when the deletion removes them itself, or when it cascades from a table that is emptied
        Set<String> emptied = new TreeSet<>();
        for (String t : explicit) if (!PARTIAL.contains(t)) emptied.add(t);
        for (boolean grew = true; grew; ) {
            grew = false;
            for (Fk f : fks) if (f.onDelete() == 'c' && emptied.contains(f.parent()) && !PARTIAL.contains(f.child()) && emptied.add(f.child())) grew = true;
        }
        // tables the deletion removes rows from: the account and its records, everything it deletes, and what cascades from those
        Set<String> deleted = new TreeSet<>(List.of("app_service.app_user", "app_service.record"));
        deleted.addAll(explicit);
        for (boolean grew = true; grew; ) {
            grew = false;
            for (Fk f : fks) if (f.onDelete() == 'c' && deleted.contains(f.parent()) && deleted.add(f.child())) grew = true;
        }
        List<String> problems = new ArrayList<>();
        for (Fk f : fks) {
            if (!deleted.contains(f.parent())) continue;
            if (f.child().equals(f.parent())) continue;   // a table pointing at itself goes as a whole
            if (KEPT.containsKey(f.child())) {
                if (!purge.contains(f.child())) problems.add(f.child() + " is listed as kept but purgeUserRows never looks at it (" + f.name() + ")");
                continue;
            }
            if (explicit.contains(f.child()) || emptied.contains(f.child())) continue;
            boolean dbHandles = f.onDelete() == 'c' || f.onDelete() == 'n' || f.onDelete() == 'd';
            // a cascade from app_user alone is not enough: a rewarded account's user row stays (pseudonymised), so its rows would stay with it
            if (dbHandles && !f.parent().equals("app_service.app_user")) continue;
            problems.add(f.child() + " → " + f.parent() + " (" + f.name() + ", on delete " + f.onDelete() + ")");
        }
        assertEquals(List.of(), problems, """
            계정 삭제(AppApi.purgeUserRows)가 다루지 않는 외래 키가 있다. 이대로면 그 표에 줄이 있는 사람의 탈퇴가 500으로 실패하거나(외래 키 거부),
            가명으로 남은 사용자에게 개인 기록이 남는다. 그 표의 줄을 purgeUserRows에서 지우거나, 증거로 남겨야 하면 KEPT에 까닭과 함께 더하고
            삭제 코드가 그 표를 보고 사용자 행·기록을 남기게 한다.""");
        assertTrue(deleted.contains("app_service.participation_payout_event") && explicit.contains("app_service.participation_payout"),
            "the V55 tables are seen by this test");
    }

    // ---------- 2) 동작: 관련 표마다 줄이 있는 계정 ----------

    Reply call(String url, String method, Object body, Map<String, String> headers) throws Exception {
        var b = HttpRequest.newBuilder(URI.create(url)).header("Content-Type", "application/json")
            .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)));
        headers.forEach(b::header);
        var r = client.send(b.build(), HttpResponse.BodyHandlers.ofByteArray());
        return new Reply(r.statusCode(), r.body().length > 0 ? json.readTree(r.body()) : null);
    }
    Reply appCall(String owner, String method, String path, Object body) throws Exception { return call(base + path, method, body, Map.of("X-Owner-Id", owner)); }
    Reply dash(String method, String path, Object body) throws Exception {
        return call(internal + path, method, body, Map.of("X-Robotable-Dashboard-Key", KEY, "X-Robotable-Dashboard-Actor", "robotable", "Origin", ORIGIN));
    }
    int count(String q, Object... args) { return sql.queryForObject(q, Integer.class, args); }
    /** the user's recruitment contact rows (name and phone, sealed) */
    int contacts(UUID user) {
        return count("SELECT count(*) FROM app_service.participation_contact c JOIN app_service.participation_registration r ON r.id = c.registration_id WHERE r.user_id = ?", user);
    }

    UUID enrolled(String owner, String nick) throws Exception {
        assertEquals(201, appCall(owner, "POST", "/users", Map.of("nickname", nick)).code());
        UUID user = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        UUID reg = UUID.randomUUID();
        sql.update("INSERT INTO app_service.participation_registration(id, user_id, campaign_id, created_at, planned_video_count) VALUES (?,?,?, clock_timestamp() - interval '1 hour', 3)",
            reg, user, CAMPAIGN);
        sql.update("INSERT INTO app_service.participation_contact(registration_id, key_id, nonce, ciphertext) VALUES (?, 'test', ?, ?)", reg, new byte[12], new byte[] {1, 2, 3});
        return user;
    }

    /** a record with consent, steps, a reading bound to a server original (S15P31E109-919), a rating, a cover and the recipe info (S15P31E109-972) */
    UUID fullRecord(String owner, UUID user, String client, String dish) throws Exception {
        assertEquals(200, appCall(owner, "PUT", "/records/" + client, Map.of("dish", dish, "recorded_on", "2026-11-17", "duration_s", 300, "share_mark", true)).code());
        assertEquals(201, appCall(owner, "POST", "/records/" + client + "/steps", Map.of("base_revision", 0, "analyzer", "s1s4:test",
            "steps", List.of(Map.of("label", "재료 손질", "start_s", 0, "end_s", 100), Map.of("label", "볶기", "start_s", 100, "end_s", 300)))).code());
        assertEquals(200, appCall(owner, "PUT", "/records/" + client + "/consent", Map.of("train", true)).code());
        UUID record = sql.queryForObject("SELECT id FROM app_service.record WHERE user_id = ? AND client_id = ?", UUID.class, user, client);
        UUID read = UUID.randomUUID();
        sql.update("INSERT INTO app_service.step_read(id, user_id, record_client_id, requested_model, effort, prompt_version, prompt_sha256, seconds, frames, every_s, state, finished_at) "
            + "VALUES (?, ?, ?, 'stand-in', 'medium', 'test', ?, 60, 60, 1, 'ok', clock_timestamp())", read, user, client, "0".repeat(64));
        sql.update("INSERT INTO app_service.analysis_result_binding(request_id, source_upload_id, owner_id, source_sha256, record_id, read_id, artifact_sha256) "
            + "VALUES (?, ?, ?, ?, ?, ?, ?)", UUID.randomUUID(), UUID.randomUUID(), owner, "1".repeat(64), record, read, "2".repeat(64));
        sql.update("INSERT INTO app_service.result_rating(id, user_id, record_id, client_rating_id, score, scale, rated_at, rated_revision, draft_steps, train_consent_at_rating) "
            + "VALUES (?, ?, ?, ?, 2, 2, clock_timestamp(), 1, '[]'::jsonb, true)", UUID.randomUUID(), user, record, "rating-" + client + "-0001");
        sql.update("INSERT INTO app_service.record_cover(user_id, client_id, jpeg) VALUES (?, ?, decode('ffd8ffe0', 'hex'))", user, client);
        assertEquals(204, appCall(owner, "PUT", "/records/" + client + "/info",
            Map.of("ingr", "소고기 300g", "serv", "2", "level", "보통", "note", "한 줄", "tip", "팁", "serv_confirmed", true, "level_confirmed", true)).code());
        sql.update("INSERT INTO app_service.feed_visibility_event(user_id, client_id, seq, visible) VALUES (?, ?, 1, false)", user, client);
        return record;
    }

    /** rows of the account that are not about one record: bank account, friends, follows */
    void accountRows(UUID user, UUID friend) {
        sql.update("INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc) VALUES (?, '004', 'sealed', 'sealed')", user);
        sql.update("INSERT INTO app_service.friend_code(user_id, code) VALUES (?, 'DELXYZ')", user);
        sql.update("INSERT INTO app_service.friendship(user_id, friend_id) VALUES (?, ?), (?, ?)", user, friend, friend, user);
        sql.update("INSERT INTO app_service.follow(user_id, card_key) VALUES (?, 'card-1')", user);
    }

    @Test void aRecruitWhoWasPaidHeldAndRejectedCanDeleteTheAccountAndOnlyThePaymentEvidenceStays() throws Exception {
        assertEquals(201, appCall("friend938", "POST", "/users", Map.of("nickname", "친구938")).code());
        UUID friend = sql.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id = 'friend938'", UUID.class);
        UUID user = enrolled("paid938", "지급받은사람");
        UUID paid = fullRecord("paid938", user, "p1", "제육볶음");
        UUID sent = fullRecord("paid938", user, "p2", "어묵탕");
        UUID held = fullRecord("paid938", user, "h1", "감자조림");
        UUID rejected = fullRecord("paid938", user, "j1", "김치찌개");
        UUID waiting = fullRecord("paid938", user, "q1", "된장찌개");
        accountRows(user, friend);
        assertEquals(200, dash("POST", "/" + paid + "/pay", Map.of()).code());
        assertEquals(200, dash("POST", "/" + sent + "/pay", Map.of()).code());
        assertEquals(200, dash("POST", "/" + sent + "/sent", Map.of("method", "naverpay")).code());
        assertEquals(200, dash("POST", "/" + held + "/hold", Map.of("note", "확인 필요")).code());
        assertEquals(200, dash("POST", "/" + rejected + "/reject", Map.of("note", "요리 아님")).code());

        assertEquals(204, appCall("paid938", "DELETE", "/me", null).code(), "the deletion goes through (a foreign key refused it before)");

        // kept: the paid and sent videos, their payment rows and history, their consent history, the registration, the user row (pseudonymised),
        // and the name and phone, because one payment (paid) is still to be sent
        assertEquals(Set.of(paid, sent), new HashSet<>(sql.queryForList("SELECT id FROM app_service.record WHERE user_id = ?", UUID.class, user)));
        assertEquals(0, count("SELECT count(*) FROM app_service.record WHERE user_id = ? AND dish <> '삭제된 기록'", user), "dish names go");
        assertEquals(Set.of("paid", "sent"), new HashSet<>(sql.queryForList("SELECT state FROM app_service.participation_payout WHERE user_id = ?", String.class, user)));
        assertEquals(3, count("SELECT count(*) FROM app_service.participation_payout_event WHERE record_id IN (?, ?)", paid, sent), "pay, pay, sent");
        assertEquals(0, count("SELECT count(*) FROM app_service.participation_payout_event WHERE record_id IN (?, ?, ?)", held, rejected, waiting));
        assertEquals(2, count("SELECT count(*) FROM app_service.consent_event WHERE record_id IN (?, ?)", paid, sent));
        assertEquals(1, count("SELECT count(*) FROM app_service.participation_registration WHERE user_id = ?", user));
        assertEquals(1, contacts(user), "the name and phone stay until the paid money is sent");
        assertEquals(1, count("SELECT count(*) FROM app_service.app_user WHERE id = ? AND owner_id LIKE 'deleted:%' AND nickname LIKE 'deleted-%'", user));
        // gone: everything else of the account
        for (String t : List.of("step_revision", "result_rating", "analysis_result_binding")) assertEquals(0,
            count("SELECT count(*) FROM app_service." + t + " WHERE record_id IN (?, ?, ?, ?, ?)", paid, sent, held, rejected, waiting), t);
        for (String t : List.of("app_service.step_read", "app_service.record_cover", "app_service.record_info", "app_service.feed_visibility_event", "app_service.follow",
                                "app_service.friend_code", "reward.payout_method"))
            assertEquals(0, count("SELECT count(*) FROM " + t + " WHERE user_id = ?", user), t);
        assertEquals(0, count("SELECT count(*) FROM app_service.friendship WHERE user_id = ? OR friend_id = ?", user, user));

        // the dashboard still shows the payments, as someone who left, and the money can still be recorded as sent
        JsonNode list = dash("GET", "?state=paid", null).body();
        JsonNode item = null;
        for (JsonNode it : list.get("items")) if (paid.toString().equals(it.get("record_id").asText())) item = it;
        assertNotNull(item, "the paid video is still listed: " + list);
        assertEquals("탈퇴한 참여자", item.get("nickname").asText());
        assertTrue(item.get("withdrawn").asBoolean());
        assertTrue(item.get("contact_until_sent").asBoolean());
        assertEquals("탈퇴한 참여자 · 보낸 뒤 연락처 삭제", item.get("withdrawn_note").asText());
        assertEquals("삭제된 기록", item.get("dish").asText());
        assertEquals(0, item.get("steps").size());
        assertEquals(404, dash("POST", "/" + paid + "/reopen", Map.of()).code(), "nothing else is decided on a left account's video");
        assertEquals(200, dash("POST", "/" + paid + "/sent", Map.of("method", "naverpay")).code(), "the money owed can still be recorded as sent");
        assertEquals(0, contacts(user), "nothing is left to send, so the name and phone go with that same request");
        assertEquals(403, appCall("paid938", "GET", "/participation/me/rewards", null).code(), "the old login finds no account (owner_id is 'deleted:…')");
    }

    // 운영 2026-11-17: participation_payout 줄은 0개지만 지급 → 되돌림 이력(participation_payout_event)이 2개 계정의 기록 5편에 남아 있었다.
    // 되돌리면 장부 줄은 지워지고 이력만 남는데, 그 이력이 기록을 가리켜 이 두 사람의 탈퇴도 500이 됐을 것이다.
    @Test void aRecruitWhoWasOnlyHeldOrRejectedIsDeletedCompletely() throws Exception {
        UUID user = enrolled("held938", "보류만");
        UUID held = fullRecord("held938", user, "h1", "감자조림");
        UUID rejected = fullRecord("held938", user, "j1", "김치찌개");
        UUID reopened = fullRecord("held938", user, "r1", "떡볶이");
        assertEquals(200, dash("POST", "/" + reopened + "/pay", Map.of()).code());
        assertEquals(200, dash("POST", "/" + reopened + "/reopen", Map.of()).code());
        assertEquals(0, count("SELECT count(*) FROM app_service.participation_payout WHERE record_id = ?", reopened), "only the history is left");
        sql.update("INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc) VALUES (?, '004', 'sealed', 'sealed')", user);
        assertEquals(200, dash("POST", "/" + held + "/hold", Map.of("note", "확인 필요")).code());
        assertEquals(200, dash("POST", "/" + rejected + "/reject", Map.of("note", "요리 아님")).code());
        assertEquals(200, dash("POST", "/" + rejected + "/hold", Map.of("note", "다시 보기")).code());

        assertEquals(204, appCall("held938", "DELETE", "/me", null).code());
        assertEquals(0, count("SELECT count(*) FROM app_service.app_user WHERE id = ?", user), "nothing was paid, so the user row goes too");
        assertEquals(0, count("SELECT count(*) FROM app_service.record WHERE id IN (?, ?, ?)", held, rejected, reopened));
        assertEquals(0, count("SELECT count(*) FROM app_service.participation_payout_event WHERE record_id IN (?, ?, ?)", held, rejected, reopened));
        assertEquals(0, count("SELECT count(*) FROM app_service.participation_registration WHERE user_id = ?", user));
        assertEquals(0, contacts(user), "nothing is owed, so the name and phone go at once");
    }

    // ---------- 3) 보낼 돈이 남은 사람의 연락처 (장효준 결정 2026-11-17) ----------

    JsonNode paidItem(UUID record) throws Exception {
        for (String state : List.of("paid", "sent"))
            for (JsonNode it : dash("GET", "?state=" + state, null).body().get("items")) if (record.toString().equals(it.get("record_id").asText())) return it;
        return null;
    }

    @Test void aRecruitWithOnePaymentStillToSendKeepsOnlyTheContactUntilItIsSent() throws Exception {
        UUID user = enrolled("owed938", "보낼돈남음");
        UUID owed = fullRecord("owed938", user, "o1", "잡채");
        assertEquals(200, dash("POST", "/" + owed + "/pay", Map.of()).code());
        // someone else, still a member, whose money is sent: the sent step does not touch their contact
        UUID stay = enrolled("stay938", "남아있음");
        UUID stayRecord = fullRecord("stay938", stay, "s1", "불고기");
        assertEquals(200, dash("POST", "/" + stayRecord + "/pay", Map.of()).code());

        assertEquals(204, appCall("owed938", "DELETE", "/me", null).code());
        assertEquals(1, contacts(user), "one paid video is still to be sent, so the name and phone stay");
        assertEquals(1, count("SELECT count(*) FROM app_service.app_user WHERE id = ? AND owner_id LIKE 'deleted:%' AND nickname LIKE 'deleted-%'", user),
            "the rest of the account is pseudonymised as before");
        JsonNode item = paidItem(owed);
        assertNotNull(item);
        assertEquals("paid", item.get("state").asText());
        assertTrue(item.get("withdrawn").asBoolean());
        assertTrue(item.get("contact_until_sent").asBoolean());
        assertEquals("탈퇴한 참여자 · 보낸 뒤 연락처 삭제", item.get("withdrawn_note").asText());

        assertEquals(200, dash("POST", "/" + owed + "/sent", Map.of("method", "naverpay")).code());
        assertEquals(0, contacts(user), "sent: the name and phone go in the same request");
        item = paidItem(owed);
        assertEquals("sent", item.get("state").asText());
        assertFalse(item.get("contact_until_sent").asBoolean());
        assertEquals("탈퇴한 참여자", item.get("withdrawn_note").asText());
        assertEquals(1, count("SELECT count(*) FROM app_service.participation_payout WHERE record_id = ? AND state = 'sent'", owed), "the payment evidence stays");

        assertEquals(200, dash("POST", "/" + stayRecord + "/sent", Map.of("method", "naverpay")).code());
        assertEquals(1, contacts(stay), "a member who did not leave keeps their contact after being sent money");
        assertFalse(paidItem(stayRecord).get("withdrawn").asBoolean());
    }

    @Test void aRecruitWhoseMoneyWasAllSentLosesTheContactAtOnce() throws Exception {
        UUID user = enrolled("done938", "다받음");
        UUID done = fullRecord("done938", user, "d1", "비빔밥");
        assertEquals(200, dash("POST", "/" + done + "/pay", Map.of()).code());
        assertEquals(200, dash("POST", "/" + done + "/sent", Map.of("method", "naverpay")).code());

        assertEquals(204, appCall("done938", "DELETE", "/me", null).code());
        assertEquals(0, contacts(user), "no paid money is left to send, so the name and phone go with the deletion");
        assertEquals(1, count("SELECT count(*) FROM app_service.participation_payout WHERE record_id = ? AND state = 'sent'", done));
        JsonNode item = paidItem(done);
        assertTrue(item.get("withdrawn").asBoolean());
        assertFalse(item.get("contact_until_sent").asBoolean());
        assertTrue(item.get("name").isNull() && item.get("phone").isNull());
    }

    @Test void theLoginServicesDeletionWorkerUsesTheSameRemoval() throws Exception {
        String worker = Files.readString(Path.of("src/main/java/com/robotable/app/OwnerDeletionApi.java"));
        assertTrue(worker.contains("app.purgeUser(u)"), "OwnerDeletionApi.purge calls AppApi.purgeUser, which DELETE /me uses too");
    }
}
