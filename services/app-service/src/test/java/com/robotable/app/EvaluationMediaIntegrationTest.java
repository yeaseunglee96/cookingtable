package com.robotable.app;
import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import org.junit.jupiter.api.io.TempDir;
import java.util.*;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class EvaluationMediaIntegrationTest {
 @Test void 모집자료등록과학습경계를분리한다(@TempDir Path temp) throws Exception {
  var facts=new java.util.concurrent.ConcurrentHashMap<UUID,String>(); var uploads=new java.util.concurrent.ConcurrentHashMap<UUID,String>(); var purged=java.util.concurrent.ConcurrentHashMap.<UUID>newKeySet(); var down=new java.util.concurrent.atomic.AtomicBoolean();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   var fake=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
   fake.createContext("/api/v1/requests/",ex->{try(ex){String owner=ex.getRequestHeaders().getFirst("X-Owner-Id");UUID id=UUID.fromString(ex.getRequestURI().getPath().substring("/api/v1/requests/".length()));String sha=facts.get(id);if(!"owner".equals(owner)){ex.sendResponseHeaders(403,-1);return;}if(sha==null){ex.sendResponseHeaders(404,-1);return;}byte[] b=("{\"state\":\"succeeded\",\"result\":{\"analysis\":{\"source\":{\"sha256\":\""+sha+"\"},\"media\":{\"duration_s\":120}}}}").getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});
   fake.createContext("/internal/v1/delivery/uploads/",ex->{try(ex){String id=ex.getRequestURI().getPath().substring("/internal/v1/delivery/uploads/".length());String owner=uploads.get(UUID.fromString(id));if(owner==null){ex.sendResponseHeaders(404,-1);return;} if(ex.getRequestMethod().equals("DELETE")){if(down.get()){ex.sendResponseHeaders(503,-1);return;}purged.add(UUID.fromString(id));byte[] d="{\"purged\":true}".getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,d.length);ex.getResponseBody().write(d);return;}byte[] b=("{\"upload_id\":\""+id+"\",\"owner_id\":\""+owner+"\",\"state\":\"finalized\",\"size_bytes\":100,\"sha256\":\""+"a".repeat(64)+"\"}").getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});fake.start();
   try {
    new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE evaluation_test");
    try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/evaluation_test","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.request-service-url=http://127.0.0.1:"+fake.getAddress().getPort(),"--app.request-service-key=fixture","--app.video.sweep-initial-delay-ms=3600000","--app.video.export-root="+temp.toString())) {
     var db=app.getBean(JdbcTemplate.class); UUID user=UUID.randomUUID(),rec=UUID.randomUUID(),legacy=UUID.randomUUID();
     db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'owner','시험자')",user);
     db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'other-owner','다른 시험자')",UUID.randomUUID());
     db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'rec','요리',current_date,120),(?,?,'legacy','요리',current_date,120)",rec,user,legacy,user);
     for(UUID r:new UUID[]{rec,legacy}){db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",r);db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",r);}
     db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('eval','v1',100,10000,now()-interval '1 day',now()+interval '1 day','recruitment_only',now()+interval '2 days')");
     db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis) VALUES ('missing','v1',100,10000,now()-interval '1 day',now()+interval '1 day','recruitment_only')");
     for(UUID x:new UUID[]{rec,legacy}) {
      db.update("INSERT INTO app_service.result_rating(id,user_id,record_id,client_rating_id,score,scale,rated_at,draft_steps,train_consent_at_rating) VALUES (?,?,?, ?,1,2,now(),'[]'::jsonb,true)",UUID.randomUUID(),user,x,"rating-"+x);
      db.update("INSERT INTO app_service.content_feedback(id,user_id,record_id,client_feedback_id,target,channel,verdict,rated_at,train_consent_at_feedback) VALUES (?,?,?, ?,'cards','sns','good',now(),true)",UUID.randomUUID(),user,x,"feedback-"+x);
     }
     // 기존 export가 읽기 잠금을 잡은 동안 평가는 같은 기록 잠금을 기다린다.
     UUID race=UUID.randomUUID(),raceUpload=UUID.randomUUID();uploads.put(raceUpload,"owner");
     db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'race','요리',current_date,120)",race,user);
     String raceUrl="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/records/race/video";
     var pool=java.util.concurrent.Executors.newSingleThreadExecutor();
     try(var connection=app.getBean(javax.sql.DataSource.class).getConnection()) {
      connection.setAutoCommit(false);try(var lock=connection.prepareStatement("SELECT id FROM app_service.record WHERE id=? FOR SHARE")){lock.setObject(1,race);lock.executeQuery();}
      var started=new java.util.concurrent.CountDownLatch(1);var future=pool.submit(()->{started.countDown();return put(raceUrl,"owner",body(raceUpload,"eval"));});
      assertTrue(started.await(2,java.util.concurrent.TimeUnit.SECONDS));
      boolean waiting=false;for(int i=0;i<50 && !waiting;i++){waiting=db.queryForObject("SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE wait_event_type='Lock' AND query LIKE '%SELECT id FROM app_service.record WHERE id = %FOR UPDATE%')",Boolean.class);if(!waiting)Thread.sleep(100);}
      assertTrue(waiting,"등록이 기록 잠금에서 대기해야 한다");assertFalse(future.isDone());
      connection.commit();assertEquals(200,future.get(10,java.util.concurrent.TimeUnit.SECONDS).statusCode());
     } finally {pool.shutdownNow();}
     // 평가 매핑이 기록 잠금을 잡은 동안 대기한 신규 학습 등록은 커밋 후 거절된다.
     UUID raceTrainingRecord=UUID.randomUUID(),raceTrainingUpload=UUID.randomUUID();uploads.put(raceTrainingUpload,"owner");
     db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'race-training','요리',current_date,120)",raceTrainingRecord,user);
     db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",raceTrainingRecord);
     var pool2=java.util.concurrent.Executors.newSingleThreadExecutor();
     try(var connection=app.getBean(javax.sql.DataSource.class).getConnection()) {
      connection.setAutoCommit(false);try(var lock=connection.prepareStatement("SELECT id FROM app_service.record WHERE id=? FOR UPDATE")){lock.setObject(1,raceTrainingRecord);lock.executeQuery();}
      String url="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/records/race-training/video";
      var future=pool2.submit(()->put(url,"owner","{\"upload_id\":\""+raceTrainingUpload+"\"}"));
      boolean waiting=false;for(int i=0;i<50 && !waiting;i++){waiting=db.queryForObject("SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE wait_event_type='Lock' AND query LIKE '%SELECT id FROM app_service.record WHERE id = %FOR UPDATE%')",Boolean.class);if(!waiting)Thread.sleep(100);}
      assertTrue(waiting);try(var add=connection.prepareStatement("INSERT INTO app_service.evaluation_record(record_id,campaign_id) VALUES (?,'eval')")){add.setObject(1,raceTrainingRecord);add.executeUpdate();}
      connection.commit();assertEquals(409,future.get(10,java.util.concurrent.TimeUnit.SECONDS).statusCode());
      assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=?",Integer.class,raceTrainingRecord));
     } finally {pool2.shutdownNow();}
     UUID oldVideoBatch=UUID.randomUUID();Path oldDir=Files.createDirectory(temp.resolve("old-batch"));Path oldFile=oldDir.resolve(rec+".mp4");Files.write(oldFile,new byte[]{1,2,3});
     db.update("INSERT INTO app_service.export_batch(id,kind,purpose,destination,exported_by,state) VALUES (?,'candidate_video','fixture',?,'fixture','complete')",oldVideoBatch,oldDir.toString());
     db.update("INSERT INTO app_service.export_item(batch_id,record_id,item_ref,consent_seq) VALUES (?,?,?,1)",oldVideoBatch,rec,rec+".mp4");
     UUID oldBatch=UUID.randomUUID();db.queryForList("SELECT * FROM app_service.begin_candidate_export(?,'fixture','fixture','fixture')",oldBatch);db.queryForObject("SELECT app_service.finish_export(?,true,NULL)",String.class,oldBatch);
     assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id=?",Integer.class,oldBatch));
     UUID training=UUID.randomUUID(),evaluation=UUID.randomUUID(),bad=UUID.randomUUID();uploads.put(training,"owner");uploads.put(evaluation,"owner");uploads.put(bad,"other");
     String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/records/rec/video";
     assertEquals(200,put(root,"owner","{\"upload_id\":\""+training+"\"}").statusCode());
     assertEquals(404,put(root,"owner",body(bad,"eval")).statusCode());
     assertEquals(409,put(root,"owner",body(evaluation,"missing")).statusCode());
     assertEquals(200,put(root,"owner",body(evaluation,"eval")).statusCode());
     assertEquals(200,put(root,"owner",body(evaluation,"eval")).statusCode());
     // 이미 등록된 학습 영상 재확인은 허용하고 새로운 학습 영상은 거절한다.
     assertEquals(200,put(root,"owner","{\"upload_id\":\""+training+"\"}").statusCode());
     UUID blockedTraining=UUID.randomUUID();uploads.put(blockedTraining,"owner");
     assertEquals(409,put(root,"owner","{\"upload_id\":\""+blockedTraining+"\"}").statusCode());
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=? AND purpose='training' AND purged_at IS NULL AND superseded_at IS NULL",Integer.class,rec));
     String evaluationSteps=root.replace("/video","/evaluation-steps?campaign_id=eval");
     String stepBody="{\"base_revision\":1,\"analyzer\":\"manual\",\"confirm_mode\":\"step\",\"steps\":[{\"label\":\"자르기\",\"start_s\":0,\"end_s\":20,\"confirmed\":true}]}";
     assertEquals(409,post(evaluationSteps.replace("/records/rec/","/records/legacy/"),"owner",stepBody).statusCode());
     assertEquals(404,post(evaluationSteps,"other-owner",stepBody).statusCode());
     assertEquals(201,post(evaluationSteps,"owner",stepBody).statusCode());
     var visible=new com.fasterxml.jackson.databind.ObjectMapper().readTree(get(root.substring(0,root.indexOf("/records/"))+"/records","owner").body());
     var own=visible.path("records");boolean found=false;for(var row:own){if(row.path("client_id").asText().equals("rec")){found=true;assertEquals(2,row.path("step_revision").asInt());assertEquals("step",row.path("confirm_mode").asText());assertTrue(row.path("read_id").isNull());assertEquals("eval",row.path("evaluation_campaign_id").asText());}}
     assertTrue(found);
     var otherVisible=new com.fasterxml.jackson.databind.ObjectMapper().readTree(get(root.substring(0,root.indexOf("/records/"))+"/records","other-owner").body());assertEquals(0,otherVisible.path("records").size());
     assertEquals(409,post(evaluationSteps,"owner",stepBody).statusCode());
     String otherRead=stepBody.replace("\"confirm_mode\"", "\"read_id\":\""+UUID.randomUUID()+"\",\"confirm_mode\"").replace("\"base_revision\":1","\"base_revision\":2");
     assertEquals(422,post(evaluationSteps,"owner",otherRead).statusCode());
     assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.step_revision WHERE record_id=?",Integer.class,rec));
     assertEquals(409,put(root,"owner",body(training,"eval")).statusCode());
     assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=? AND purged_at IS NULL AND superseded_at IS NULL",Integer.class,rec));
     assertEquals("recruitment",db.queryForObject("SELECT source FROM app_service.evaluation_record WHERE record_id=?",String.class,rec));
     assertEquals("unknown",db.queryForObject("SELECT personal_confirmation FROM app_service.evaluation_record WHERE record_id=?",String.class,rec));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,rec));
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.trainable_record WHERE record_id=?",Integer.class,legacy));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.rating_export WHERE record_id=?",Integer.class,rec));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.content_feedback_export WHERE record_id=?",Integer.class,rec));
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.rating_export WHERE record_id=?",Integer.class,legacy));
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.content_feedback_export WHERE record_id=?",Integer.class,legacy));
     app.getBean(VideoRetention.class).sweep();assertTrue(Files.exists(oldFile),"기존 훈련 사본은 평가 등록만으로 지우지 않는다");
     assertEquals("evaluation_only",db.queryForObject("SELECT now_state FROM app_service.export_item_status WHERE batch_id=? AND record_id=?",String.class,oldBatch,rec));
     assertEquals("skip",db.queryForObject("SELECT decision FROM app_service.training_check(?,'fixture','fixture') WHERE record_id=?",String.class,oldBatch,rec));
     assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id=?",Integer.class,oldBatch));
     UUID batch=UUID.randomUUID();db.queryForList("SELECT * FROM app_service.begin_candidate_export(?,'fixture','fixture','fixture')",batch);
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id=? AND record_id=?",Integer.class,batch,rec));
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.export_item WHERE batch_id=? AND record_id=?",Integer.class,batch,legacy));
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.consent_event WHERE record_id=? AND train=true",Integer.class,rec));
     String cancel=root.replace("/video", "/evaluation-uploads/");
     assertEquals(409,del(cancel+training,"owner").statusCode()); assertFalse(purged.contains(training));
     UUID unregistered=UUID.randomUUID(); uploads.put(unregistered,"owner");
     assertEquals(200,del(cancel+unregistered,"owner").statusCode()); assertTrue(purged.contains(unregistered));
     assertEquals(200,del(cancel+evaluation,"owner").statusCode()); assertTrue(purged.contains(evaluation));
     assertFalse(purged.contains(training));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.evaluation_upload_cleanup",Integer.class));
     UUID retry=UUID.randomUUID();uploads.put(retry,"owner");down.set(true);
     assertEquals(200,del(cancel+retry,"owner").statusCode());assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.evaluation_upload_cleanup WHERE upload_id=?",Integer.class,retry));
     down.set(false);app.getBean(VideoRetention.class).sweep();assertTrue(purged.contains(retry));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.evaluation_upload_cleanup WHERE upload_id=?",Integer.class,retry));
     // S15P31E109-923: 모집 평가 자료도 학습 동의를 켤 수 있다(예전에는 409 evaluation_training_blocked). 철회도 그대로 된다.
     String consent=root.replace("/video","/consent");
     assertEquals(200,put(consent,"owner","{\"train\":true}").statusCode());
     assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.consent_event WHERE record_id=?",Integer.class,rec));
     assertEquals(200,put(consent,"owner","{\"train\":false}").statusCode());
     assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.consent_event WHERE record_id=? AND train=false",Integer.class,rec));
     assertEquals(200,put(consent.replace("/records/rec/","/records/legacy/"),"owner","{\"train\":true}").statusCode());
     UUID next=UUID.randomUUID();uploads.put(next,"owner");assertEquals(200,put(root,"owner",body(next,"eval")).statusCode());
     assertEquals(204,del(root.substring(0,root.length()-"/video".length()),"owner").statusCode());
     assertEquals(404,post(evaluationSteps,"owner",stepBody).statusCode());
     assertTrue(purged.contains(next));assertTrue(purged.contains(training));
     UUID afterDelete=UUID.randomUUID();uploads.put(afterDelete,"owner");assertEquals(410,put(root,"owner",body(afterDelete,"eval")).statusCode());
     // HTTP 리워드 관문은 평가 매핑과 영상 SHA가 같은 경우만 통과한다.
     db.update("UPDATE reward.campaign SET ends_at=now()-interval '1 hour' WHERE id='missing'");
     UUID request=UUID.randomUUID(),legacyRequest=UUID.randomUUID();facts.put(request,"b".repeat(64));facts.put(legacyRequest,"a".repeat(64));
     db.update("UPDATE app_service.record SET request_id=? WHERE id=?",request,race);
     db.update("UPDATE app_service.record SET request_id=? WHERE id=?",legacyRequest,legacy);
     db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",race);
     // S15P31E109-846: since 818 a recruitment reward needs the person's segment·label rating of the record's latest reading. race gets one
     // here (the same fixture as RewardIdempotencyIntegrationTest), so the refusals below keep their own reasons and the last submit passes.
     RewardIdempotencyIntegrationTest.quality(db,user,race,"race");
     String submit=root.substring(0,root.indexOf("/records/"))+"/rewards/submissions";
     String raceBody="{\"client_id\":\"race\",\"campaign_id\":\"eval\"}",legacyBody="{\"client_id\":\"legacy\",\"campaign_id\":\"eval\"}";
     assertEquals(409,post(submit,"owner",legacyBody).statusCode());
     var raceRefused=post(submit,"owner",raceBody);assertEquals(409,raceRefused.statusCode());
     assertFalse(raceRefused.body().contains("quality_rating_required"),raceRefused.body());   // refused for the video SHA, not the rating
     assertEquals(404,post(submit,"other-owner",raceBody).statusCode());
     assertEquals(409,post(submit,"owner",raceBody.replace("eval","changed")).statusCode());
     assertEquals(410,post(submit,"owner",raceBody.replace("race","rec")).statusCode());
     assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission",Integer.class));
     facts.put(request,"a".repeat(64));var submitted=post(submit,"owner",raceBody);assertEquals(200,submitted.statusCode(),submitted.body());
     assertEquals("in_review",db.queryForObject("SELECT state FROM reward.submission WHERE record_id=?",String.class,race));
     assertEquals(100L,db.queryForObject("SELECT base_points FROM reward.campaign WHERE id='eval'",Long.class));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.ledger",Integer.class));
     UUID accountRecord=UUID.randomUUID(),accountUpload=UUID.randomUUID();uploads.put(accountUpload,"owner");
     db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'account-rec','요리',current_date,120)",accountRecord,user);
     String accountVideo=root.replace("/records/rec/video","/records/account-rec/video");
     assertEquals(200,put(accountVideo,"owner",body(accountUpload,"eval")).statusCode());
     assertEquals(204,del(root.substring(0,root.indexOf("/records/"))+"/me","owner").statusCode());
     assertTrue(purged.contains(accountUpload),"계정 삭제가 등록된 평가 영상을 정리해야 한다");
    }
   } finally { fake.stop(0); }
  }
 }
 static HttpResponse<String> get(String url,String owner) throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).GET().build(),HttpResponse.BodyHandlers.ofString());}
 static HttpResponse<String> post(String url,String owner,String body) throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());}
 static HttpResponse<String> del(String url,String owner) throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).DELETE().build(),HttpResponse.BodyHandlers.ofString());}
 static String body(UUID upload,String campaign){return "{\"upload_id\":\""+upload+"\",\"purpose\":\"evaluation\",\"campaign_id\":\""+campaign+"\"}";}
 static HttpResponse<String> put(String url,String owner,String body) throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json").PUT(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());}
}
