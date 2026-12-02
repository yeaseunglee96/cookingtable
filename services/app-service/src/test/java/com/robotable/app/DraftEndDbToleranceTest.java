package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-842. On 2026-11-16 a phone video of 120.163 s was read by the server as 121 s, so the draft the server registered ended its
 * last step at 121 (QA 1-6). S15P31E109-841 made the Java checks allow StepBounds.END_TOLERANCE_S = 1 s and cut new drafts to the video,
 * but the database function review_completion_matches (V32) still allowed 0.5 s for a review without a saved record, so the person's
 * confirmation of the draft already saved was refused (check_violation, now answered 422). V51 gives that function the same 1 s.
 * This is that draft as production holds it, through the real HTTP routes and the real database function, before and after V51.
 */
class DraftEndDbToleranceTest {
    static final BigDecimal RECORDED = new BigDecimal("120.163");   // record.duration_s the app reported
    static final BigDecimal REVIEWED = new BigDecimal("120.164");   // review_session.video_duration_s (the app rounds this one up)
    static final String LATE = "[{\"label\":\"다시마 삶기\",\"start_s\":0,\"end_s\":18},{\"label\":\"국물 끓이기\",\"start_s\":18,\"end_s\":69},"
        + "{\"label\":\"고기 넣고 삶기\",\"start_s\":69,\"end_s\":112},{\"label\":\"무 넣고 볶기\",\"start_s\":112,\"end_s\":121}]";
    static final String TOO_LATE = LATE.replace("\"end_s\":121", "\"end_s\":121.2");   // 1.037 s past the recorded video: refused
    final JsonMapper json = JsonMapper.builder().build();
    final HttpClient client = HttpClient.newHttpClient();

    record Reply(int code, String body) {}

    Reply post(String base, String path, Object body) throws Exception {
        var request = HttpRequest.newBuilder(URI.create(base + path)).header("X-Owner-Id", "owner").header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build();
        var response = client.send(request, HttpResponse.BodyHandlers.ofString());
        return new Reply(response.statusCode(), response.body());
    }

    List<Map<String, Object>> steps(String text) throws Exception {
        return json.readValue(text, new tools.jackson.core.type.TypeReference<List<Map<String, Object>>>() { });
    }

    /** a reading with its draft as the original-video path registers it (postprocess server-original-v1, bound to the record) */
    void seedRead(JdbcTemplate db, UUID read, UUID user, String stepsJson) throws Exception {
        db.update("""
            INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at)
            VALUES (?,?,'rmwikfeet','Qwen/Qwen3.5-27B-FP8','Qwen/Qwen3.5-27B-FP8','medium','402-v4f-e3',?,121,121,1,'ok',now())
            """, read, user, "a".repeat(64));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,'server-original-v1','rmwikfeet')",
            read, stepsJson, ReadTrailApi.stepsSha(steps(stepsJson)));
    }

    String startReview(String base, UUID read, String clientReviewId) throws Exception {
        var started = post(base, "/reads/" + read + "/reviews", Map.of("client_review_id", clientReviewId, "read_id", read.toString(),
            "video_duration_s", REVIEWED, "client_observed_at", "2026-11-16T10:14:43+09:00"));
        assertEquals(201, started.code(), started.body());
        return json.readTree(started.body()).path("review_id").asString();
    }

    @Test void aSavedDraftThatEndsOneSecondLateIsRatedAcceptedAndCorrectedAndOneThatEndsMoreThanOneSecondLateIsRefused() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE draft_end_http");
            String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/draft_end_http";
            try (var app = ReviewRecoveryIntegrationTest.start(url)) {
                var db = app.getBean(JdbcTemplate.class);
                String base = "http://127.0.0.1:" + app.getEnvironment().getProperty("local.server.port") + "/api/app/v1";
                UUID user = UUID.randomUUID(), accepted = UUID.randomUUID(), corrected = UUID.randomUUID(), tooLate = UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "owner", "초과시험");
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-16',?)",
                    UUID.randomUUID(), user, "rmwikfeet", "떡국", RECORDED);
                seedRead(db, accepted, user, LATE);
                seedRead(db, corrected, user, LATE);
                seedRead(db, tooLate, user, TOO_LATE);

                // rating with the last step flagged as wrong (its span ends at 121 too)
                Map<String, Object> rating = new HashMap<>();
                rating.put("client_rating_id", "rate-incident-01"); rating.put("score", 1); rating.put("scale", 2); rating.put("reasons", List.of("boundary_wrong"));
                rating.put("rated_at", "2026-11-16T10:21:24+09:00"); rating.put("read_id", accepted.toString());
                rating.put("problem_steps", List.of(Map.of("index", 3, "start_s", 112, "end_s", 121)));
                var rated = post(base, "/records/rmwikfeet/ratings", rating);
                assertEquals(201, rated.code(), rated.body());

                // review accepted as shown (a session without a record): it was check_violation in the database function at V50
                String review = startReview(base, accepted, "review-incident-1");
                var done = post(base, "/reviews/" + review + "/events", Map.of("client_event_id", "event-incident-1", "kind", "accepted_unchanged", "accepted_steps", steps(LATE)));
                assertEquals(201, done.code(), done.body());
                assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.review_event WHERE session_id=?::uuid AND kind='accepted_unchanged'", Integer.class, review));

                // review corrected: one label changed, the unedited last step still ends at 121 (revision, change snapshots, completion)
                String reviewB = startReview(base, corrected, "review-incident-2");
                List<Map<String, Object>> after = new ArrayList<>();
                for (var step : steps(LATE)) after.add(new HashMap<>(step));
                after.get(0).put("label", "다시마 우리기");
                var revision = post(base, "/reviews/" + reviewB + "/revisions", Map.of("client_revision_id", "revision-incident-1", "steps", after,
                    "changes", List.of(Map.of("client_change_id", "change-incident-1", "kind", "label_change", "before", steps(LATE), "after", after))));
                assertEquals(201, revision.code(), revision.body());
                String revisionId = json.readTree(revision.body()).path("review_revision_id").asString();
                var correctedDone = post(base, "/reviews/" + reviewB + "/events", Map.of("client_event_id", "event-incident-2", "kind", "corrected", "review_revision_id", revisionId));
                assertEquals(201, correctedDone.code(), correctedDone.body());

                // more than 1 s late: the Java check refuses it, and so would the database function (the next test), so nothing is stored
                String reviewC = startReview(base, tooLate, "review-incident-3");
                assertEquals(422, post(base, "/reviews/" + reviewC + "/events",
                    Map.of("client_event_id", "event-incident-3", "kind", "accepted_unchanged", "accepted_steps", steps(TOO_LATE))).code());
                assertEquals(0, db.queryForObject("SELECT count(*) FROM app_service.review_event WHERE session_id=?::uuid", Integer.class, reviewC));
            }
        }
    }

    /** The same drafts and sessions as production holds them, before and after V51, asked of the database function the trigger uses. */
    @Test void theDatabaseFunctionRefusedThatCompletionAtV50AndAcceptsItAfterV51ButNotMoreThanOneSecondLate() throws Exception {
        try (var pg = EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses", "127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE draft_end_function");
            String url = "jdbc:postgresql://127.0.0.1:" + pg.getPort() + "/draft_end_function";
            Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").target("50").load().migrate();
            var db = new JdbcTemplate(new DriverManagerDataSource(url, "postgres", ""));
            UUID user = UUID.randomUUID(), record = UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)", user, "fixture", "함수시험");
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-16',?)", record, user, "rmwikfeet", "떡국", RECORDED);
            String onTimeSteps = LATE.replace("\"end_s\":121", "\"end_s\":120.163");
            // one session for each draft: late (121), too late (121.2), on time (120.163), and a late draft whose session has a saved record
            UUID late = seed(db, user, null, LATE, "late")[0], tooLate = seed(db, user, null, TOO_LATE, "too-late")[0], onTime = seed(db, user, null, onTimeSteps, "on-time")[0];
            UUID[] recorded = seed(db, user, record, LATE, "with-record");
            UUID withRecord = recorded[0];
            db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id) VALUES (?,1,'read:fixture',?::jsonb,0,?)", record, LATE, recorded[1]);
            String sql = "SELECT app_service.review_completion_matches(?, ?, ?::jsonb)";
            String acceptedLate = "{\"accepted_steps\":" + LATE + "}", acceptedTooLate = "{\"accepted_steps\":" + TOO_LATE + "}", acceptedOnTime = "{\"accepted_steps\":" + onTimeSteps + "}";
            // a correction of the late draft that keeps its end, and one that moves the end to 121.2 (1.036 s past the 120.164 s video)
            UUID keeps = revision(db, late, LATE.replace("다시마 삶기", "다시마 우리기")), muchLater = revision(db, late, LATE.replace("다시마 삶기", "다시마 우리기").replace("\"end_s\":121", "\"end_s\":121.2"));
            String viaKeeps = "{\"review_revision_id\":\"" + keeps + "\"}", viaMuchLater = "{\"review_revision_id\":\"" + muchLater + "\"}";

            // V50: without a record the database allowed 0.5 s only, so the QA phone's completion was refused (with a record it already had 1 s)
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "accepted_unchanged", acceptedLate));
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "corrected", viaKeeps));
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, withRecord, "accepted_unchanged", "{\"revision\":1}"));
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, onTime, "accepted_unchanged", acceptedOnTime));
            assertThrows(Exception.class, () -> ReviewEventIntegrityIntegrationTest.insert(db, UUID.randomUUID(), late, "event-v50-1", "accepted_unchanged", acceptedLate));

            Flyway.configure().dataSource(url, "postgres", "").schemas("app_service").defaultSchema("app_service").load().migrate();
            assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.flyway_schema_history WHERE version='51' AND success", Integer.class), "V51 is applied");
            // V51: the QA phone's completion goes through, accepted as shown or corrected elsewhere ...
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, late, "accepted_unchanged", acceptedLate));
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, late, "corrected", viaKeeps));
            // ... it is still compared with the immutable draft ...
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "corrected", acceptedLate), "an unchanged draft is not a correction");
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "accepted_unchanged", viaKeeps), "a correction is not the draft");
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "accepted_unchanged", acceptedTooLate), "steps that differ from the saved draft");
            // ... and more than 1 s past the video is still refused (the draft's own end, a correction's end), a completion with a record is as before
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, tooLate, "accepted_unchanged", acceptedTooLate));
            assertEquals(Boolean.FALSE, db.queryForObject(sql, Boolean.class, late, "corrected", viaMuchLater), "121.2 is 1.036 s past the 120.164 s video");
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, onTime, "accepted_unchanged", acceptedOnTime));
            assertEquals(Boolean.TRUE, db.queryForObject(sql, Boolean.class, withRecord, "accepted_unchanged", "{\"revision\":1}"));
            // the trigger itself
            ReviewEventIntegrityIntegrationTest.insert(db, UUID.randomUUID(), late, "event-v51-1", "accepted_unchanged", acceptedLate);
            assertThrows(Exception.class, () -> ReviewEventIntegrityIntegrationTest.insert(db, UUID.randomUUID(), tooLate, "event-v51-2", "accepted_unchanged", acceptedTooLate));
            assertEquals(1, db.queryForObject("SELECT count(*) FROM app_service.review_event WHERE kind='accepted_unchanged'", Integer.class));
        }
    }

    /** a reading with its draft and a review session on it (without a record unless one is given), 120.164 s long: {session, read} */
    UUID[] seed(JdbcTemplate db, UUID user, UUID record, String stepsJson, String name) {
        UUID read = UUID.randomUUID();
        db.update("""
            INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at)
            VALUES (?,?,'rmwikfeet','fixture','medium','v1',?,121,121,1,'ok',now())
            """, read, user, "a".repeat(64));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,'server-original-v1','rmwikfeet')",
            read, stepsJson, "b".repeat(64));
        UUID session = UUID.randomUUID();
        db.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source,video_duration_s) VALUES (?,?,?,?,?,'unknown',?)",
            session, user, record, "session-" + name, read, REVIEWED);
        return new UUID[] {session, read};
    }

    /** a review revision of the session (what a person's correction is saved as) */
    UUID revision(JdbcTemplate db, UUID session, String stepsJson) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps) VALUES (?,?,?,?::jsonb)", id, session, "rev-" + id.toString().substring(0, 12), stepsJson);
        return id;
    }
}
