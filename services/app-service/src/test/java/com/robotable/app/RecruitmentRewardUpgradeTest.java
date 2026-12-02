package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

class RecruitmentRewardUpgradeTest {
 @Test void 기존캠페인과동의및원장을보존한다() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE reward_upgrade_test");
   String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/reward_upgrade_test";
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("36").load().migrate();
   var db=new JdbcTemplate(new DriverManagerDataSource(url,"postgres",""));
   UUID user=UUID.randomUUID(),rec=UUID.randomUUID(),sub=UUID.randomUUID(),event=UUID.randomUUID();
   db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'owner','시험자')",user);
   db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'rec','요리',current_date,120)",rec,user);
   db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",rec);
   db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",rec);
   db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text) VALUES (?,?,'video_use',1,'withdrawn','event-001','v1','기존 안내')",event,user);
   db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,hold_days,starts_at,ends_at) VALUES ('old','v1',123,10000,7,now()-interval '1 day',now()+interval '1 day')");
   assertEquals("in_review",db.queryForObject("SELECT reward.submit(?,'old',?,NULL,?::char(64),120)",String.class,sub,rec,"a".repeat(64)));
   assertEquals(123L,db.queryForObject("SELECT reward.approve(?,'admin:fixture')",Long.class,sub));
   var oldConsent=db.queryForMap("SELECT * FROM app_service.consent_event WHERE record_id=?",rec);
   var oldUsage=db.queryForMap("SELECT * FROM app_service.usage_consent_event WHERE id=?",event);
   var oldLedger=db.queryForList("SELECT * FROM reward.ledger WHERE submission_id=?",sub);
   var oldSubmission=db.queryForMap("SELECT * FROM reward.submission WHERE id=?",sub);
   var oldCampaign=db.queryForMap("SELECT id,rules_version,base_points,budget,spent FROM reward.campaign WHERE id='old'");
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate();
   assertEquals("legacy_train",db.queryForObject("SELECT consent_basis FROM reward.campaign WHERE id='old'",String.class));
   assertEquals(oldCampaign,db.queryForMap("SELECT id,rules_version,base_points,budget,spent FROM reward.campaign WHERE id='old'"));
   assertEquals(oldConsent,db.queryForMap("SELECT * FROM app_service.consent_event WHERE record_id=?",rec));
   assertEquals(oldUsage,db.queryForMap("SELECT * FROM app_service.usage_consent_event WHERE id=?",event));
   assertEquals(oldLedger,db.queryForList("SELECT * FROM reward.ledger WHERE submission_id=?",sub));
   // S15P31E109-839(V52): 제출 행에 time_points 칸이 생긴다. 기존 원화 제출은 비어 있고 나머지 값은 그대로여야 한다.
   var newSubmission=new java.util.LinkedHashMap<String,Object>(db.queryForMap("SELECT * FROM reward.submission WHERE id=?",sub));
   assertTrue(newSubmission.containsKey("time_points")); assertNull(newSubmission.remove("time_points"));
   assertEquals(oldSubmission,newSubmission);
   assertEquals("won_per_video",db.queryForObject("SELECT reward_unit FROM reward.campaign WHERE id='old'",String.class));
  }
 }
 @Test void 마스터V34사진을보존하며새번호로올린다() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE cover_upgrade_test");
   String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/cover_upgrade_test";
   Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("34").load().migrate();
   var db=new JdbcTemplate(new DriverManagerDataSource(url,"postgres","")); UUID user=UUID.randomUUID();
   db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'cover-owner','시험자')",user);
   byte[] jpeg=new byte[]{(byte)0xff,(byte)0xd8,(byte)0xff,0};
   db.update("INSERT INTO app_service.record_cover(user_id,client_id,jpeg) VALUES (?,'cover-fixture',?)",user,jpeg);
   var upgrade=Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load();
   upgrade.migrate();
   assertArrayEquals(jpeg,db.queryForObject("SELECT jpeg FROM app_service.record_cover WHERE user_id=? AND client_id='cover-fixture'",byte[].class,user));
   // S15P31E109-756 (QA): this pinned the last version to "38" and failed once V39~V44 were added. What it checks is that the
   // renumbered V35~V38 go on top of master's V34 and that nothing is left over, whatever comes after them.
   assertEquals(4,db.queryForObject("SELECT count(*) FROM app_service.flyway_schema_history WHERE success AND version IN ('35','36','37','38')",Integer.class));
   assertEquals(0,upgrade.info().pending().length);
  }
 }
}
