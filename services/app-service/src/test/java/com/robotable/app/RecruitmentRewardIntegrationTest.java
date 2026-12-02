package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.util.UUID;
import java.net.URI;
import java.net.http.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.flywaydb.core.Flyway;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class RecruitmentRewardIntegrationTest {
 @Test void 기존과모집정책을분리하고동의를만들지않는다() throws Exception {
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE recruitment_test");
   String dbUrl="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/recruitment_test";
   Flyway.configure().dataSource(dbUrl,"postgres","").schemas("app_service").defaultSchema("app_service").target("36").load().migrate();
   var before=new JdbcTemplate(new DriverManagerDataSource(dbUrl,"postgres",""));
   before.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at) VALUES ('preexisting','v0',123,10000,now()-interval '1 day',now()+interval '1 day')");
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/recruitment_test","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin","--app.reward.enabled=true")) {
    var db=app.getBean(JdbcTemplate.class);
    assertEquals("legacy_train",db.queryForObject("SELECT consent_basis FROM reward.campaign WHERE id='preexisting'",String.class));
    assertEquals(123L,db.queryForObject("SELECT base_points FROM reward.campaign WHERE id='preexisting'",Long.class));
    UUID user=UUID.randomUUID(),old=UUID.randomUUID(),fresh=UUID.randomUUID(),oldSub=UUID.randomUUID(),newSub=UUID.randomUUID();
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'owner','시험자')",user);
    db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'old','요리',current_date,120),(?,?,'new','요리',current_date,120)",old,user,fresh,user);
    for(UUID rec:new UUID[]{old,fresh})db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",rec);
    db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",old);
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,hold_days,starts_at,ends_at) VALUES ('old','v1',100,10000,0,now()-interval '1 day',now()+interval '1 day')");
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,hold_days,starts_at,ends_at,consent_basis) VALUES ('new','v2',100,10000,0,now()-interval '1 day',now()+interval '1 day','recruitment_only')");
    assertEquals("legacy_train",db.queryForObject("SELECT consent_basis FROM reward.campaign WHERE id='old'",String.class));
    assertThrows(org.springframework.dao.DataAccessException.class,()->db.update("UPDATE reward.campaign SET consent_basis='recruitment_only' WHERE id='old'"));
    assertEquals("in_review",db.queryForObject("SELECT reward.submit(?,'old',?,NULL,?::char(64),120)",String.class,oldSub,old,"a".repeat(64)));
    assertEquals("in_review",db.queryForObject("SELECT reward.submit(?,'new',?,NULL,?::char(64),120)",String.class,newSub,fresh,"b".repeat(64)));
    assertEquals("recruitment_policy; individual_confirmation_unknown",db.queryForObject("SELECT value FROM reward.check_result WHERE submission_id=? AND name='G1_recruitment_basis'",String.class,newSub));
    assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.consent_event WHERE record_id=?",Integer.class,fresh));
    assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event WHERE user_id=?",Integer.class,user));
    assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,fresh));
    assertEquals(100L,db.queryForObject("SELECT reward.approve(?,'admin:fixture')",Long.class,oldSub));
    assertEquals(100L,db.queryForObject("SELECT reward.approve(?,'admin:fixture')",Long.class,newSub));
    db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,2,false)",old);
    var result=db.queryForMap("SELECT * FROM reward.release_due()");assertEquals(1,((Number)result.get("released")).intValue());assertEquals(1,((Number)result.get("revoked")).intValue());
    assertEquals("revoked",db.queryForObject("SELECT state FROM reward.submission WHERE id=?",String.class,oldSub));
    assertEquals("released",db.queryForObject("SELECT state FROM reward.submission WHERE id=?",String.class,newSub));
    String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
    String campaignBody="{\"id\":\"api-new\",\"rules_version\":\"v3\",\"base_points\":100,\"budget\":10000,\"starts_at\":\"2026-11-11T00:00:00Z\",\"ends_at\":\"2026-11-30T00:00:00Z\",\"consent_basis\":\"recruitment_only\"}";
    assertEquals(403,http(root+"/admin/rewards/campaigns","owner",campaignBody).statusCode());
    assertEquals(201,http(root+"/admin/rewards/campaigns","admin",campaignBody).statusCode());
    assertEquals("recruitment_only",db.queryForObject("SELECT consent_basis FROM reward.campaign WHERE id='api-new'",String.class));
    UUID another=UUID.randomUUID();db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s,request_id) VALUES (?,?,'third','요리',current_date,120,?)",another,user,UUID.randomUUID());
    var mismatch=http(root+"/rewards/submissions","owner","{\"client_id\":\"third\",\"campaign_id\":\"different\"}");
    assertEquals(409,mismatch.statusCode(),mismatch.body());assertTrue(mismatch.body().contains("campaign_changed"));
    assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,another));

   }
  }
 }
 static HttpResponse<String> http(String url,String owner,String body) throws Exception {
  var request=HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body)).build();
  return HttpClient.newHttpClient().send(request,HttpResponse.BodyHandlers.ofString());
 }
}
