package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ReviewBackupRestoreIntegrationTest {
    @TempDir Path dir;
    @Test void fixtureDumpRestoresReviewAndRetryToSeparateDatabase() throws Exception {
        String bin=System.getenv("REVIEW_TEST_PG_BIN");
        Assumptions.assumeTrue(bin!=null && Files.isRegularFile(Path.of(bin,"pg_dump.exe")) && Files.isRegularFile(Path.of(bin,"pg_restore.exe")));
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            var system=new JdbcTemplate(pg.getPostgresDatabase());system.execute("CREATE DATABASE review_backup");
            String prefix="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/";UUID user=UUID.randomUUID(),read=UUID.randomUUID();String reviewId,eventBody;
            var h=HttpClient.newHttpClient();var j=JsonMapper.builder().build();
            try(var app=ReviewRecoveryIntegrationTest.start(prefix+"review_backup")) {
                var db=app.getBean(JdbcTemplate.class);db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","백업시험");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var started=post(h,base+"/reads/"+read+"/reviews",j.writeValueAsString(Map.of("client_review_id","backup-0001","read_id",read.toString(),"video_duration_s",10)));
                assertEquals(201,started.statusCode(),started.body());reviewId=j.readTree(started.body()).path("review_id").asString();
                eventBody=j.writeValueAsString(Map.of("client_event_id","backup-event-1","kind","accepted_unchanged","accepted_steps",List.of(Map.of("label","x","start_s",0,"end_s",10))));
                assertEquals(201,post(h,base+"/reviews/"+reviewId+"/events",eventBody).statusCode());
            }
            Path dump=dir.resolve("fixture.dump");run(Path.of(bin,"pg_dump.exe").toString(),"-h","127.0.0.1","-p",Integer.toString(pg.getPort()),"-U","postgres","-Fc","--no-owner","-f",dump.toString(),"review_backup");
            system.execute("CREATE DATABASE review_restored");
            run(Path.of(bin,"pg_restore.exe").toString(),"-h","127.0.0.1","-p",Integer.toString(pg.getPort()),"-U","postgres","--no-owner","--no-privileges","-d","review_restored",dump.toString());
            try(var restored=ReviewRecoveryIntegrationTest.start(prefix+"review_restored")) {
                String base="http://127.0.0.1:"+restored.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var got=h.send(HttpRequest.newBuilder(URI.create(base+"/reviews/"+reviewId)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,got.statusCode());assertEquals(1,j.readTree(got.body()).path("events").size());
                assertEquals(200,post(h,base+"/reviews/"+reviewId+"/events",eventBody).statusCode());
                assertEquals(1,restored.getBean(JdbcTemplate.class).queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
            }
        }
    }
    static HttpResponse<String> post(HttpClient h,String url,String body) throws Exception {return h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id","owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());}
    static void run(String... args) throws Exception {
        Process p=new ProcessBuilder(args).redirectErrorStream(true).start();byte[] output=p.getInputStream().readAllBytes();
        assertTrue(p.waitFor(60,java.util.concurrent.TimeUnit.SECONDS));assertEquals(0,p.exitValue(),new String(output,java.nio.charset.StandardCharsets.UTF_8));
    }
}
