package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import com.fasterxml.jackson.databind.ObjectMapper;

class RewardSubmissionBindingIntegrationTest {
 @Test void 원본변경과경합에서도고정된제출만생성한다() throws Exception {
  var hook=new AtomicReference<Runnable>();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   var fake=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
   fake.createContext("/api/v1/requests/",ex->{try(ex){UUID id=UUID.fromString(ex.getRequestURI().getPath().substring("/api/v1/requests/".length()));Runnable h=hook.getAndSet(null);if(h!=null)h.run();String sha=id.toString().replace("-","").repeat(2);byte[] b=("{\"state\":\"succeeded\",\"result\":{\"analysis\":{\"source\":{\"sha256\":\""+sha+"\"},\"media\":{\"duration_s\":20}}}}").getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});fake.start();
   try {
    new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE reward_binding_test");
    try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/reward_binding_test","--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.request-service-url=http://127.0.0.1:"+fake.getAddress().getPort(),"--app.video.sweep-initial-delay-ms=3600000")) {
     var db=app.getBean(JdbcTemplate.class);var json=new ObjectMapper();String root="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
     UUID user=UUID.randomUUID(),other=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'alice','가나다'),(?,'bob','나나다')",user,other);
     db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at) VALUES ('camp','v1',100,10000,now()-interval '1 day',now()+interval '1 day')");
     var durations=new ConcurrentHashMap<UUID,Integer>();UUID record=RewardIdempotencyIntegrationTest.record(db,durations,user,"binding",20),request=db.queryForObject("SELECT request_id FROM app_service.record WHERE id=?",UUID.class,record),key=UUID.randomUUID();
     var client=HttpClient.newHttpClient();var me=client.send(HttpRequest.newBuilder(URI.create(root+"/rewards/me")).header("X-Owner-Id","alice").GET().build(),HttpResponse.BodyHandlers.ofString());assertEquals("v2",json.readTree(me.body()).path("submission_idempotency").asText());
     assertEquals(400,post(root,"alice","{\"client_id\":\"binding\",\"submission_contract\":\"v2\"}").statusCode());
     assertEquals(400,post(root,"alice","{\"client_id\":\"binding\",\"submission_contract\":\"v3\"}").statusCode());
     assertEquals(400,post(root,"alice","{\"client_id\":\"binding\",\"expected_step_revision\":1}").statusCode());
     assertEquals(400,post(root,"alice",body(key,request,"\"wrong\"")).statusCode());
     assertEquals(400,post(root,"alice",body(key,request,"\"1\"")).statusCode());assertEquals(400,post(root,"alice",body(key,request,"1.0")).statusCode());
     UUID newer=UUID.randomUUID();db.update("UPDATE app_service.record SET request_id=? WHERE id=?",newer,record);
     assertChanged(root,key,request,1);assertEquals(0,count(db,key));db.update("UPDATE app_service.record SET request_id=? WHERE id=?",request,record);
     db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,2,'fixture','[{},{},{}]'::jsonb,0,'step')",record);
     assertChanged(root,key,request,1);assertEquals(0,count(db,key));
     hook.set(()->db.update("UPDATE app_service.record SET request_id=? WHERE id=?",newer,record));
     assertChanged(root,key,request,2);assertEquals(0,count(db,key));db.update("UPDATE app_service.record SET request_id=? WHERE id=?",request,record);
     // 영상 사실 조회 중 다른 기기가 단계를 저장하면 기록 잠금 뒤 비교에서 거절한다.
     hook.set(()->db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,3,'fixture','[{},{},{}]'::jsonb,0,'step')",record));
     assertChanged(root,key,request,2);assertEquals(0,count(db,key));
     var submitted=post(root,"alice",body(key,request,"3"));assertEquals(200,submitted.statusCode(),submitted.body());assertEquals(1,count(db,key));
     db.update("UPDATE app_service.record SET request_id=? WHERE id=?",newer,record);
     assertEquals(200,post(root,"alice",body(key,request,"3")).statusCode());assertChanged(root,key,newer,3);
     assertEquals(request,db.queryForObject("SELECT request_id FROM reward.submission WHERE id=?",UUID.class,key));assertEquals(3,db.queryForObject("SELECT step_revision FROM reward.submission WHERE id=?",Integer.class,key));
     UUID foreign=RewardIdempotencyIntegrationTest.record(db,durations,other,"binding",20);var denied=post(root,"bob",body(key,request,"3"));assertEquals(409,denied.statusCode());assertTrue(denied.body().contains("submission_conflict"));
     UUID raceRecord=RewardIdempotencyIntegrationTest.record(db,durations,user,"race",20),raceRequest=db.queryForObject("SELECT request_id FROM app_service.record WHERE id=?",UUID.class,raceRecord),raceKey=UUID.randomUUID();
     String raceBody=body(raceKey,raceRequest,"1").replace("\"binding\"","\"race\"");var pool=Executors.newFixedThreadPool(2);
     try{var gate=new CountDownLatch(1);var a=pool.submit(()->{gate.await();return post(root,"alice",raceBody);});var b=pool.submit(()->{gate.await();return post(root,"alice",raceBody);});gate.countDown();assertEquals(200,a.get(30,TimeUnit.SECONDS).statusCode());assertEquals(200,b.get(30,TimeUnit.SECONDS).statusCode());assertEquals(1,count(db,raceKey));}finally{pool.shutdownNow();}
     db.update("UPDATE reward.campaign SET ends_at=now()-interval '1 hour' WHERE id='camp'");assertEquals(200,post(root,"alice",body(key,request,"3")).statusCode());
     assertEquals(204,RewardIdempotencyIntegrationTest.delete(root,"alice","binding").statusCode());assertEquals(410,post(root,"alice",body(key,request,"3")).statusCode());
    }
   } finally {fake.stop(0);}
  }
 }
 static String body(UUID key,UUID request,String revision){return "{\"client_id\":\"binding\",\"campaign_id\":\"camp\",\"submission_id\":\""+key+"\",\"submission_contract\":\"v2\",\"expected_request_id\":\""+request+"\",\"expected_step_revision\":"+revision+"}";}
 static HttpResponse<String> post(String root,String owner,String value)throws Exception{return RewardIdempotencyIntegrationTest.post(root,owner,value);}
 static void assertChanged(String root,UUID key,UUID request,int revision)throws Exception{var r=post(root,"alice",body(key,request,Integer.toString(revision)));assertEquals(409,r.statusCode(),r.body());assertTrue(r.body().contains("input_changed"));}
 static int count(JdbcTemplate db,UUID key){return db.queryForObject("SELECT count(*) FROM reward.submission WHERE id=?",Integer.class,key);}
}
