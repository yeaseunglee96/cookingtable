package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.web.server.ResponseStatusException;

class V41PaperPreservationTest {
 @Test void v41PreservesPaperAndEvaluationBoundaries() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE v41_fixture");
   String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/v41_fixture";
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("40").load().migrate();
   var db=new JdbcTemplate(new DriverManagerDataSource(url,"postgres",""));
   UUID u=UUID.randomUUID(),record=UUID.randomUUID(),train=UUID.randomUUID(),upload=UUID.randomUUID();
   db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'fixture-owner','합성 사용자')",u);
   db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,paper_test) VALUES ('paper','v1',100,10000,'2026-11-01','2026-11-18','recruitment_only',true)");
   db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'eval','합성 평가',current_date,10),(?,?,'training','합성 일반',current_date,10)",record,u,train,u);
   db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true),(?,1,true)",record,train);
   db.update("INSERT INTO app_service.evaluation_record(record_id,campaign_id) VALUES (?,'paper')",record);
   db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id) VALUES (?,?,1,repeat('a',64),'evaluation','paper')",upload,record);
   db.update("INSERT INTO app_service.my_voice(user_id,ref_wav,seconds,prompt_text,consent_text,consent_at,consent_source,policy_campaign_id,policy_applied_at) VALUES (?,decode('010203','hex'),4,'합성',NULL,NULL,'paper_test','paper',now())",u);
   db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text) VALUES (?,?,'video_use',1,'withdrawn','fixture-event','v1','합성 문구')",UUID.randomUUID(),u);
   db.update("INSERT INTO app_service.record_tombstone(user_id,client_id) VALUES (?,'previous-deletion')",u);
   String[] tables={"reward.campaign","app_service.record","app_service.consent_event","app_service.evaluation_record","app_service.record_video","app_service.my_voice","app_service.usage_consent_event","app_service.record_tombstone"};
   Map<String,List<String>> before=new LinkedHashMap<>(); for(String t:tables) before.put(t,db.queryForList("SELECT row_to_json(x)::text FROM "+t+" x ORDER BY 1",String.class));
   assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,record));assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,train));
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate();
   for(String t:tables) assertEquals(before.get(t),db.queryForList("SELECT row_to_json(x)::text FROM "+t+" x ORDER BY 1",String.class),t);
   assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,record));assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,train));
   assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_document",Integer.class));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_registration",Integer.class));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_pledge",Integer.class));
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url="+url,"--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--VOICE_WORKER_TOKEN=","--READ_ENABLED=false","--ANTHROPIC_API_KEY=","--GOOGLE_TTS_API_KEY=","--app.video.sweep-initial-delay-ms=3600000")) {
    assertFalse(app.getBean(RewardApi.class).paperTestEnabled); var participation=app.getBean(ParticipationApi.class);assertFalse(participation.enabled); assertEquals(503,assertThrows(ResponseStatusException.class,participation::documentForCampaign).getStatusCode().value());
    var api=new AppApi(db,null,null);api.deleteRecord("fixture-owner","eval");
    assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.record_tombstone WHERE user_id=? AND client_id='eval'",Integer.class,u));
    assertEquals(false,db.queryForObject("SELECT train FROM app_service.consent_event WHERE record_id=? ORDER BY seq DESC LIMIT 1",Boolean.class,record));
    assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,record));
    assertEquals(before.get("app_service.my_voice"),db.queryForList("SELECT row_to_json(x)::text FROM app_service.my_voice x ORDER BY 1",String.class));
    System.out.println("V41_FIXTURE_OK preserved_tables=8 evaluation_trainable=0 control_trainable=1 participation_default=off paper_default=off delete_tombstone=1 train=false");
   }
  }
 }
}

