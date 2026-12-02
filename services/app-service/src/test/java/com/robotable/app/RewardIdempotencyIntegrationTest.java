package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import com.fasterxml.jackson.databind.ObjectMapper;

class RewardIdempotencyIntegrationTest {
 @Test void 보상기능비활성은키검증보다먼저적용된다() {
  var api=new RewardApi(null,null,new Reward(false,"none",5000,""),null);
  var failure=assertThrows(Reward.Refusal.class,()->api.submit(null,new RewardApi.SubmitIn("record",null,UUID.randomUUID()),null));
  assertEquals(org.springframework.http.HttpStatus.SERVICE_UNAVAILABLE,failure.status);assertEquals("rewards_closed",failure.code);
 }
 @Test void 고정제출키는탈락과동시재시도를안전하게보존한다() throws Exception {
  var durations=new ConcurrentHashMap<UUID,Integer>(); var down=ConcurrentHashMap.<UUID>newKeySet(); var factsCalls=new AtomicInteger(); var directHook=new java.util.concurrent.atomic.AtomicReference<Runnable>();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   var fake=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
   fake.createContext("/api/v1/requests/",ex->{try(ex){factsCalls.incrementAndGet();UUID id=UUID.fromString(ex.getRequestURI().getPath().substring("/api/v1/requests/".length()));if(down.contains(id)){ex.sendResponseHeaders(503,-1);return;}Runnable hook=directHook.getAndSet(null);if(hook!=null)hook.run();Integer seconds=durations.get(id);if(seconds==null){ex.sendResponseHeaders(404,-1);return;}String sha=id.toString().replace("-","").repeat(2);byte[] b=("{\"state\":\"succeeded\",\"result\":{\"analysis\":{\"source\":{\"sha256\":\""+sha+"\"},\"media\":{\"duration_s\":"+seconds+"}}}}").getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});fake.start();
   try {
    new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE reward_idempotency_test");
    try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/reward_idempotency_test","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.request-service-url=http://127.0.0.1:"+fake.getAddress().getPort(),"--app.video.sweep-initial-delay-ms=3600000")) {
     var db=app.getBean(JdbcTemplate.class);var json=new ObjectMapper();String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
     UUID alice=UUID.randomUUID(),bob=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'alice','가나다'),(?,'bob','나나다')",alice,bob);
     db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,hold_days,starts_at,ends_at) VALUES ('camp','v1',100,10000,0,now()-interval '1 day',now()+interval '1 day')");
     UUID shortRec=record(db,durations,alice,"short",20),liveRec=record(db,durations,alice,"live",120),otherRec=record(db,durations,alice,"other",20),bobRec=record(db,durations,bob,"bobrec",20),r1=record(db,durations,alice,"race1",20),r2=record(db,durations,alice,"race2",20),retryRec=record(db,durations,alice,"retry",20);
     var capabilities=HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(root+"/rewards/me")).header("X-Owner-Id","alice").GET().build(),HttpResponse.BodyHandlers.ofString());
     assertEquals(200,capabilities.statusCode());assertEquals("v2",json.readTree(capabilities.body()).path("submission_idempotency").asText());
     UUID shortKey=UUID.randomUUID();assertEquals(400,post(root,"alice","{\"client_id\":\"short\",\"submission_id\":\""+shortKey+"\"}").statusCode());
     var first=post(root,"alice",body("short","camp",shortKey));assertEquals(200,first.statusCode(),first.body());assertEquals("screened_out",json.readTree(first.body()).path("state").asText());
     int seen=factsCalls.get();assertEquals(200,post(root,"alice",body("short","camp",shortKey)).statusCode());assertEquals(seen,factsCalls.get());assertEquals(1,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,shortRec));
     assertEquals(409,post(root,"alice",body("other","camp",shortKey)).statusCode());assertEquals(409,post(root,"bob",body("bobrec","camp",shortKey)).statusCode());assertEquals(409,post(root,"alice",body("short","other-campaign",shortKey)).statusCode());
     UUID liveKey=UUID.randomUUID();var pool=Executors.newFixedThreadPool(2);try{var gate=new CountDownLatch(1);var a=pool.submit(()->{gate.await();return post(root,"alice",body("live","camp",liveKey));});var b=pool.submit(()->{gate.await();return post(root,"alice",body("live","camp",liveKey));});gate.countDown();assertEquals(200,a.get(30,TimeUnit.SECONDS).statusCode());assertEquals(200,b.get(30,TimeUnit.SECONDS).statusCode());}finally{pool.shutdownNow();}
     assertEquals(1,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,liveRec));assertEquals(6,db.queryForObject("SELECT count(*) FROM reward.check_result WHERE submission_id=?",Integer.class,liveKey));
     assertEquals(409,post(root,"alice",body("live","camp",UUID.randomUUID())).statusCode());assertEquals(200,post(root,"alice","{\"client_id\":\"live\",\"campaign_id\":\"camp\"}").statusCode());
     assertEquals(100L,db.queryForObject("SELECT reward.approve(?,'admin:fixture')",Long.class,liveKey));long ledger=db.queryForObject("SELECT count(*) FROM reward.ledger",Long.class);var replay=post(root,"alice",body("live","camp",liveKey));assertEquals("approved",json.readTree(replay.body()).path("state").asText());assertEquals(100L,json.readTree(replay.body()).path("points").asLong());assertEquals(ledger,db.queryForObject("SELECT count(*) FROM reward.ledger",Long.class));
     UUID cross=UUID.randomUUID();var p2=Executors.newFixedThreadPool(2);try{var gate=new CountDownLatch(1);var a=p2.submit(()->{gate.await();return post(root,"alice",body("race1","camp",cross));});var b=p2.submit(()->{gate.await();return post(root,"alice",body("race2","camp",cross));});gate.countDown();int x=a.get(30,TimeUnit.SECONDS).statusCode(),y=b.get(30,TimeUnit.SECONDS).statusCode();assertEquals(Set.of(200,409),Set.of(x,y));}finally{p2.shutdownNow();}
     // API 바깥의 직접 SQL 제출이 영상 조회 중 같은 UUID를 선점해도 타인의 결과를 반환하지 않는다.
     UUID directKey=UUID.randomUUID(),bobRequest=db.queryForObject("SELECT request_id FROM app_service.record WHERE id=?",UUID.class,bobRec);
     String bobSha=bobRequest.toString().replace("-","").repeat(2);
     directHook.set(()->db.queryForObject("SELECT reward.submit(?,'camp',?,?,?::char(64),20)",String.class,directKey,bobRec,bobRequest,bobSha));
     var directConflict=post(root,"alice",body("other","camp",directKey));assertEquals(409,directConflict.statusCode());assertFalse(directConflict.body().contains(bob.toString()));
     assertEquals(bob,db.queryForObject("SELECT user_id FROM reward.submission WHERE id=?",UUID.class,directKey));
     UUID retryKey=UUID.randomUUID(),retryRequest=db.queryForObject("SELECT request_id FROM app_service.record WHERE id=?",UUID.class,retryRec);down.add(retryRequest);assertEquals(502,post(root,"alice",body("retry","camp",retryKey)).statusCode());assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE id=?",Integer.class,retryKey));down.remove(retryRequest);assertEquals(200,post(root,"alice",body("retry","camp",retryKey)).statusCode());
     // 제출 행을 삽입한 뒤 관문 저장이 실패하면 트랜잭션 전체가 롤백된다.
     UUID rollbackRecord=record(db,durations,alice,"rollback",20),rollbackKey=UUID.randomUUID();
     db.execute("CREATE FUNCTION app_service.fixture_fail_check() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'fixture rollback'; END $$");
     db.execute("CREATE TRIGGER fixture_fail_check BEFORE INSERT ON reward.check_result FOR EACH ROW WHEN (NEW.submission_id = '"+rollbackKey+"'::uuid) EXECUTE FUNCTION app_service.fixture_fail_check()");
     assertEquals(500,post(root,"alice",body("rollback","camp",rollbackKey)).statusCode());
     assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE id=?",Integer.class,rollbackKey));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.check_result WHERE submission_id=?",Integer.class,rollbackKey));
     db.execute("DROP TRIGGER fixture_fail_check ON reward.check_result");db.execute("DROP FUNCTION app_service.fixture_fail_check()");
     assertEquals(200,post(root,"alice",body("rollback","camp",rollbackKey)).statusCode());
     // 모집 평가 경로에서 최초 제출의 판독과 단계 버전은 이후 변경에도 보존된다.
     db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('eval','v1',100,10000,now()-interval '1 day',now()+interval '1 day','recruitment_only',now()+interval '2 days')");
     UUID evalRecord=record(db,durations,alice,"evalrec",120),evalKey=UUID.randomUUID();
     db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,2,false)",evalRecord);
     UUID originalRequest=db.queryForObject("SELECT request_id FROM app_service.record WHERE id=?",UUID.class,evalRecord);
     String evalSha=originalRequest.toString().replace("-","").repeat(2);
     db.update("INSERT INTO app_service.evaluation_record(record_id,campaign_id) VALUES (?,'eval')",evalRecord);
     db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id,finalized_at) VALUES (?,?,100,?,'evaluation','eval',now())",UUID.randomUUID(),evalRecord,evalSha);
     var unrated=post(root,"alice",body("evalrec","eval",evalKey));
     assertEquals(409,unrated.statusCode(),unrated.body());assertTrue(unrated.body().contains("quality_rating_required"));
     assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE id=?",Integer.class,evalKey));
     UUID read=quality(db,alice,evalRecord,"evalrec");
     // A different reading's answer cannot satisfy this reading, and no score means no reward.
     db.update("UPDATE app_service.step_revision SET read_id=NULL WHERE record_id=?",evalRecord);
     assertEquals(409,post(root,"alice",body("evalrec","eval",evalKey)).statusCode());
     db.update("UPDATE app_service.step_revision SET read_id=? WHERE record_id=?",read,evalRecord);
     var evalFirst=post(root,"alice",body("evalrec","eval",evalKey));assertEquals(200,evalFirst.statusCode(),evalFirst.body());
     assertEquals(originalRequest,db.queryForObject("SELECT request_id FROM reward.submission WHERE id=?",UUID.class,evalKey));
     assertEquals(1,db.queryForObject("SELECT step_revision FROM reward.submission WHERE id=?",Integer.class,evalKey));
     UUID newRequest=UUID.randomUUID();db.update("UPDATE app_service.record SET request_id=? WHERE id=?",newRequest,evalRecord);
     db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,2,'fixture','[{},{},{}]'::jsonb,0,'step')",evalRecord);
     int evalSeen=factsCalls.get();assertEquals(200,post(root,"alice",body("evalrec","eval",evalKey)).statusCode());assertEquals(evalSeen,factsCalls.get());
     assertEquals(originalRequest,db.queryForObject("SELECT request_id FROM reward.submission WHERE id=?",UUID.class,evalKey));assertEquals(1,db.queryForObject("SELECT step_revision FROM reward.submission WHERE id=?",Integer.class,evalKey));
     db.update("UPDATE reward.campaign SET ends_at=now()-interval '1 hour' WHERE id='camp'");seen=factsCalls.get();assertEquals(200,post(root,"alice",body("short","camp",shortKey)).statusCode());assertEquals(seen,factsCalls.get());assertEquals(409,post(root,"alice",body("other","camp",UUID.randomUUID())).statusCode());
     assertEquals(204,delete(root,"alice","short").statusCode());assertEquals(410,post(root,"alice",body("short","camp",shortKey)).statusCode());
    }
   } finally {fake.stop(0);}
  }
 }
 static UUID quality(JdbcTemplate db,UUID user,UUID record,String client){
  UUID read=UUID.randomUUID();
  db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,'fixture','medium','v1',?,20,1,3,'ok',now())",read,user,client,"a".repeat(64));
  db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,'[{},{},{}]'::jsonb,?,'v1',?)",read,"b".repeat(64),client);
  db.update("UPDATE app_service.step_revision SET read_id=? WHERE record_id=?",read,record);
  db.update("INSERT INTO app_service.result_rating(id,user_id,record_id,client_rating_id,scale,score,segment_score,label_score,rating_schema,rated_at,draft_steps,train_consent_at_rating,read_id) VALUES (?,?,?, ?,5,NULL,1,1,'segment_label_v1',now(),'[{},{},{}]'::jsonb,false,?)",UUID.randomUUID(),user,record,UUID.randomUUID().toString(),read);
  return read;
 }
 static UUID record(JdbcTemplate db,Map<UUID,Integer> durations,UUID user,String client,int seconds){UUID r=UUID.randomUUID(),request=UUID.randomUUID();durations.put(request,seconds);db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s,request_id) VALUES (?,?,?,'요리',current_date,120,?)",r,user,client,request);db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",r);db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",r);return r;}
 static String body(String client,String campaign,UUID key){return "{\"client_id\":\""+client+"\",\"campaign_id\":\""+campaign+"\",\"submission_id\":\""+key+"\"}";}
 static HttpResponse<String> post(String root,String owner,String body)throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(root+"/rewards/submissions")).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());}
 static HttpResponse<String> delete(String root,String owner,String client)throws Exception{return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(root+"/records/"+client)).header("X-Owner-Id",owner).DELETE().build(),HttpResponse.BodyHandlers.ofString());}
}
