package com.robotable.app;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.UUID;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

/** 실제 앱 어댑터와 임시 서버를 연결하는 로컬 전용 합성 시험. */
public class LocalRewardBindingRun {
 public static void main(String[] args) throws Exception {
  var fake=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  fake.createContext("/api/v1/requests/",ex->{try(ex){UUID id=UUID.fromString(ex.getRequestURI().getPath().substring("/api/v1/requests/".length()));String sha=id.toString().replace("-","").repeat(2);byte[] b=("{\"state\":\"succeeded\",\"result\":{\"analysis\":{\"source\":{\"sha256\":\""+sha+"\"},\"media\":{\"duration_s\":20}}}}").getBytes(StandardCharsets.UTF_8);ex.sendResponseHeaders(200,b.length);ex.getResponseBody().write(b);}});fake.start();
  try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
   new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE reward_adapter_fixture");
   try(var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/reward_adapter_fixture","--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=dev-header","--app.reward.enabled=true","--app.request-service-url=http://127.0.0.1:"+fake.getAddress().getPort(),"--app.video.sweep-initial-delay-ms=3600000","--READ_ENABLED=false","--ANTHROPIC_API_KEY=","--GOOGLE_TTS_API_KEY=")) {
    var db=app.getBean(JdbcTemplate.class);UUID user=UUID.fromString("00000000-0000-4000-8000-000000000591");
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'fixture-owner','합성시험')",user);
    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('fixture','v1',100,10000,now()-interval '1 day',now()+interval '1 day','recruitment_only',now()+interval '2 days')");
    for(int i=1;i<=3;i++) {
     UUID record=UUID.fromString("00000000-0000-4000-8000-00000000060"+i), request=UUID.fromString("00000000-0000-4000-8000-00000000061"+i);
     db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s,request_id) VALUES (?,?,?,'합성',current_date,120,?)",record,user,"fixture-"+i,request);
     db.update("INSERT INTO app_service.evaluation_record(record_id,campaign_id) VALUES (?,'fixture')",record);
     db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id,finalized_at) VALUES (?,?,100,?,'evaluation','fixture',now())",UUID.randomUUID(),record,request.toString().replace("-","").repeat(2));
     db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,1,'fixture','[{},{},{}]'::jsonb,0,'step')",record);
     if(i==3) db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,confirm_mode) VALUES (?,2,'fixture','[{},{},{}]'::jsonb,0,'step')",record);
    }
    var process=new ProcessBuilder("node","node_modules/tsx/dist/cli.mjs","tests/rewardBindingHttp.test.ts",app.getEnvironment().getProperty("local.server.port"),user.toString()).directory(Path.of("../../apps/cooking_app").toAbsolutePath().normalize().toFile()).inheritIO().start();
    if(!process.waitFor(90,java.util.concurrent.TimeUnit.SECONDS)){process.destroyForcibly();throw new IllegalStateException("앱 어댑터 시험 제한 시간 초과");}
    if(process.exitValue()!=0)throw new IllegalStateException("앱 어댑터 시험 실패");
    int count=db.queryForObject("SELECT count(*) FROM reward.submission",Integer.class);if(count!=1)throw new IllegalStateException("제출 행 수가 일치하지 않습니다: "+count);
    System.out.println("REWARD_ADAPTER_FIXTURE_OK submissions=1");
   }
  } finally {fake.stop(0);}
 }
}
