package com.robotable.app;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class ParticipationBackfillTest {
    @Test void copiesReviewHistoryLinkedOnlyByReadId() throws Exception {
        try (var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE participation_backfill_fixture");
            try (var app=new SpringApplicationBuilder(Application.class).run(
                    "--server.address=127.0.0.1","--server.port=0",
                    "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/participation_backfill_fixture",
                    "--spring.datasource.username=postgres","--spring.datasource.password=")) {
                var db=app.getBean(JdbcTemplate.class);
                UUID user=UUID.randomUUID(), record=UUID.randomUUID(), read=UUID.randomUUID();
                UUID review=UUID.randomUUID(), revision=UUID.randomUUID(), event=UUID.randomUUID(), participation=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'backfill-owner','합성 사용자')",user);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'backfill-client','합성 요리',current_date,30)",record,user);
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,'backfill-client','requested-fixture','actual-fixture','medium','fixture-v1',?,3,1,3,'ok',clock_timestamp())",read,user,"0".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,'[{\"label\":\"초안\"}]'::jsonb,?,'fixture-v1','backfill-client')",read,"0".repeat(64));
                db.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source) VALUES (?,?,NULL,'backfill-review',?,'unknown')",review,user,read);
                db.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps,changes) VALUES (?,?,'backfill-revision','[{\"label\":\"수정\"}]'::jsonb,'[{\"op\":\"rename\"}]'::jsonb)",revision,review);
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'backfill-event','dissatisfied','{}'::jsonb)",event,review);
                db.update("INSERT INTO app_service.review_video_claim(review_id,video_sha256,video_size_bytes) VALUES (?,?,42)",review,"a".repeat(64));
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'fixture-campaign',1)",participation,user);
                db.update("INSERT INTO app_service.participation_record(registration_id,record_id) VALUES (?,?)",participation,record);
                db.queryForObject("SELECT app_service.participation_backfill(?,?)",Object.class,participation,record);
                for (String kind:new String[]{"review_session","review_event","review_revision","review_video_claim"})
                    assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_research_event WHERE participation_id=? AND source_table=?",Integer.class,participation,kind),kind);
                db.update("INSERT INTO app_service.participation_selection_event(registration_id,action,actor,reason) VALUES (?,'cancelled','fixture-admin','합성 선정 취소 사유')",participation);
                db.update("DELETE FROM app_service.participation_registration WHERE id=?",participation);
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_selection_event WHERE registration_id=?",Integer.class,participation),"withdrawal must retain the selection audit");
            }
        }
    }
}
