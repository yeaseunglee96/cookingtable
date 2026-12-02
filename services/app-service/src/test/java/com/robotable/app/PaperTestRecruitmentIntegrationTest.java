package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class PaperTestRecruitmentIntegrationTest {
 @Test void 종이시험은명시된모집에만적용하고개인이력과삭제를보존한다(@TempDir Path temp) throws Exception {
  var uploads=new ConcurrentHashMap<UUID,String>();var purged=ConcurrentHashMap.<UUID>newKeySet();
  var fake=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  fake.createContext("/internal/v1/delivery/uploads/",ex->{try(ex){UUID id=UUID.fromString(ex.getRequestURI().getPath().substring("/internal/v1/delivery/uploads/".length()));String owner=uploads.get(id);if(owner==null){ex.sendResponseHeaders(404,-1);return;}String body;if(ex.getRequestMethod().equals("DELETE")){purged.add(id);body="{\"purged\":true}";}else body="{\"upload_id\":\""+id+"\",\"owner_id\":\""+owner+"\",\"state\":\"finalized\",\"size_bytes\":100,\"sha256\":\""+"a".repeat(64)+"\"}";byte[] b=body.getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});fake.start();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE paper_test_fixture");
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/paper_test_fixture","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin","--app.reward.enabled=true","--app.paper-test.enabled=true","--app.request-service-url=http://127.0.0.1:"+fake.getAddress().getPort(),"--app.request-service-key=fixture","--app.video.export-root="+temp,"--app.video.sweep-initial-delay-ms=3600000")) {
    var db=app.getBean(JdbcTemplate.class);var json=JsonMapper.builder().build();String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
    UUID user=UUID.randomUUID(),record=UUID.randomUUID(),upload=UUID.randomUUID();uploads.put(upload,"owner");
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'owner','시험자')",user);
    db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'paper-record','요리',current_date,120)",record,user);
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,paper_test) VALUES ('paper','v1',100,10000,now()-interval '1 day','2026-11-18 23:59:00+09','recruitment_only',true)");
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('normal','v1',100,10000,now()-interval '2 days','2026-11-18 23:59:00+09','recruitment_only','2026-11-20 00:00:00+09')");
    String policy=root+"/rewards/paper-test-policy?campaign_id=paper";var p=get(policy,null);assertEquals(200,p.statusCode());assertTrue(p.headers().firstValue("cache-control").orElse("").contains("no-store"));var active=json.readTree(p.body());assertTrue(active.path("active").asBoolean());assertDoesNotThrow(()->java.time.OffsetDateTime.parse(active.path("ends_at").asString()));assertEquals("indefinite",active.path("retention").asString());assertEquals("unknown",active.path("individual_confirmation").asString());assertFalse(active.path("training_export").asBoolean());
    assertFalse(json.readTree(get(root+"/rewards/paper-test-policy?campaign_id=normal",null).body()).path("active").asBoolean());
    var admin=(RewardAdmin)org.springframework.test.util.AopTestUtils.getTargetObject(app.getBean(RewardAdmin.class));admin.paperTestEnabled=false;
    String create="{\"id\":\"upcoming\",\"rules_version\":\"v1\",\"base_points\":100,\"budget\":10000,\"starts_at\":\"2026-11-17T00:00:00+09:00\",\"ends_at\":\"2026-11-18T23:00:00+09:00\",\"consent_basis\":\"recruitment_only\",\"paper_test\":true}";
    assertEquals(409,EvaluationMediaIntegrationTest.post(root+"/admin/rewards/campaigns","admin",create).statusCode());admin.paperTestEnabled=true;assertEquals(201,EvaluationMediaIntegrationTest.post(root+"/admin/rewards/campaigns","admin",create).statusCode());
    var usage=json.readTree(get(root+"/me/usage-consents?campaign_id=paper","owner").body());assertEquals("unanswered",usage.path("purposes").get(0).path("state").asString());assertFalse(usage.path("purposes").get(0).has("effective"));assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event",Integer.class));
    assertEquals(200,EvaluationMediaIntegrationTest.put(root+"/records/paper-record/video","owner",EvaluationMediaIntegrationTest.body(upload,"paper")).statusCode());
    assertEquals(409,EvaluationMediaIntegrationTest.del(root+"/records/paper-record/evaluation-uploads/"+upload,"owner").statusCode());assertFalse(purged.contains(upload));
    UUID replacement=UUID.randomUUID();uploads.put(replacement,"owner");assertEquals(200,EvaluationMediaIntegrationTest.put(root+"/records/paper-record/video","owner",EvaluationMediaIntegrationTest.body(replacement,"paper")).statusCode());assertFalse(purged.contains(upload),"교체된 종이모집 영상도 보존한다");
    db.update("INSERT INTO app_service.evaluation_upload_cleanup(upload_id,record_id,user_id) VALUES (?,?,?)",upload,record,user);app.getBean(VideoRetention.class).sweep();assertFalse(purged.contains(upload),"기존 정리 큐도 보존 대상을 지우지 않는다");
    UUID failed=UUID.randomUUID();uploads.put(failed,"owner");assertEquals(200,EvaluationMediaIntegrationTest.del(root+"/records/paper-record/evaluation-uploads/"+failed,"owner").statusCode());assertTrue(purged.contains(failed),"미등록 실패 업로드 정리는 유지한다");
    db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,false)",record);assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,record));
    db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",record);
    UUID submission=UUID.randomUUID();db.queryForObject("SELECT reward.submit(?,'paper',?,NULL,?::char(64),120)",String.class,submission,record,"c".repeat(64));assertTrue(db.queryForObject("SELECT passed FROM reward.check_result WHERE submission_id=? AND name='G1_recruitment_basis'",Boolean.class,submission));
    db.update("UPDATE app_service.record_video SET registered_at=clock_timestamp()-interval '60 days' WHERE upload_id=?",upload);
    Path folder=Files.createDirectory(temp.resolve("batch")),copy=folder.resolve(record+".mp4");Files.write(copy,new byte[]{1,2,3});
    UUID batch=UUID.randomUUID();db.update("INSERT INTO app_service.export_batch(id,kind,purpose,destination,exported_by,state,exported_at) VALUES (?,'candidate_video','fixture',?,'fixture','complete',clock_timestamp()-interval '40 days')",batch,folder.toString());
    db.update("INSERT INTO app_service.export_item(batch_id,record_id,item_ref,consent_seq) VALUES (?,?,?,1)",batch,record,record+".mp4");
    assertEquals(200,EvaluationMediaIntegrationTest.put(root+"/records/paper-record/consent","owner","{\"train\":false}").statusCode());app.getBean(VideoRetention.class).sweep();assertFalse(purged.contains(upload));assertTrue(Files.exists(copy));
    ((RewardApi)org.springframework.test.util.AopTestUtils.getTargetObject(app.getBean(RewardApi.class))).paperTestEnabled=false;
    ((VideoApi)org.springframework.test.util.AopTestUtils.getTargetObject(app.getBean(VideoApi.class))).paperTestEnabled=false;
    ((UsageConsentApi)org.springframework.test.util.AopTestUtils.getTargetObject(app.getBean(UsageConsentApi.class))).paperTestEnabled=false;
    assertFalse(json.readTree(get(policy,null).body()).path("active").asBoolean());assertFalse(json.readTree(get(root+"/me/usage-consents?campaign_id=paper","owner").body()).path("purposes").get(0).has("effective"));
    assertEquals("normal",json.readTree(get(root+"/rewards/me","owner").body()).path("campaign").path("id").asString());
    app.getBean(VideoRetention.class).sweep();assertFalse(purged.contains(upload),"정책 플래그를 꺼도 기존 무기한 보관 자료를 만료 처리하지 않는다");
    ((RewardApi)org.springframework.test.util.AopTestUtils.getTargetObject(app.getBean(RewardApi.class))).paperTestEnabled=true;
    db.update("UPDATE reward.campaign SET ends_at=clock_timestamp()-interval '1 second' WHERE id='paper'");assertFalse(json.readTree(get(policy,null).body()).path("active").asBoolean());app.getBean(VideoRetention.class).sweep();assertFalse(purged.contains(upload));
    assertEquals(204,EvaluationMediaIntegrationTest.del(root+"/records/paper-record","owner").statusCode());assertTrue(purged.contains(upload),"명시적인 기록 삭제는 유지한다");assertTrue(purged.contains(replacement));assertFalse(Files.exists(copy),"명시적인 기록 삭제 때 서버 사본도 정리한다");
    assertThrows(org.springframework.dao.DataAccessException.class,()->db.update("UPDATE reward.campaign SET paper_test=false WHERE id='paper'"));
    assertThrows(org.springframework.dao.DataAccessException.class,()->db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,paper_test) VALUES ('late','v1',100,10000,now(),'2026-11-19 00:01:00+09','recruitment_only',true)"));
   }
  } finally {fake.stop(0);}
 }
 static HttpResponse<String> get(String url,String owner)throws Exception{var b=HttpRequest.newBuilder(URI.create(url));if(owner!=null)b.header("X-Owner-Id",owner);return HttpClient.newHttpClient().send(b.GET().build(),HttpResponse.BodyHandlers.ofString());}
}
