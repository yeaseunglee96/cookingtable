package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ReviewFrameEvidenceIntegrationTest {
    @TempDir Path root;
    @Test void onlyCurrentConsentedMatchingBytesProduceFrameRatio() throws Exception {
        String ffmpeg=System.getenv("REVIEW_TEST_FFMPEG");
        Assumptions.assumeTrue(ffmpeg!=null && Files.isRegularFile(Path.of(ffmpeg)));
        Path batchFolder=Files.createDirectory(root.resolve("batch"));
        UUID user=UUID.randomUUID(),record=UUID.randomUUID(),read=UUID.randomUUID(),review=UUID.randomUUID(),upload=UUID.randomUUID(),batch=UUID.randomUUID();
        Path video=batchFolder.resolve(record+".mp4");
        Process proc=new ProcessBuilder(ffmpeg,"-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc=size=64x64:rate=5:duration=2","-c:v","libx264","-pix_fmt","yuv420p","-y",video.toString()).redirectErrorStream(true).start();
        assertTrue(proc.waitFor(30,java.util.concurrent.TimeUnit.SECONDS));assertEquals(0,proc.exitValue());
        String sha=ReviewFrameProbe.shaFile(video);long bytes=Files.size(video);
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE frame_test");
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/frame_test",
                "--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=operator",
                "--app.review.frame-probe.enabled=true","--app.review.frame-probe.ffmpeg="+ffmpeg,"--app.video.export-root="+root)) {
                var db=app.getBean(JdbcTemplate.class);var j=JsonMapper.builder().build();var h=HttpClient.newHttpClient();
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/admin/reviews/"+review+"/frame-evidence";
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","시험자");
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-11',2)",record,user,"rec1","요리");
                db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",record);
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,2,1,3,'ok',now())",read,user,"rec1","fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",read,"[{\"label\":\"test\",\"start_s\":0,\"end_s\":2}]","b".repeat(64),"v1","rec1");
                db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s) VALUES (?,?,?,?,'unknown',2)",review,user,"review-0001",read);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at) VALUES (?,?,?,?,now())",upload,record,bytes,sha);
                db.update("INSERT INTO app_service.export_batch(id,kind,purpose,destination,exported_by,state) VALUES (?,'candidate_video','test',?,'fixture','complete')",batch,batchFolder.toString());
                db.update("INSERT INTO app_service.export_item(batch_id,record_id,item_ref,consent_seq) VALUES (?,?,?,1)",batch,record,record+".mp4");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'problem-0001','dissatisfied',?::jsonb)",UUID.randomUUID(),review,"{\"problem_seconds\":[{\"start_s\":0.2,\"end_s\":1.2}]}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'problem-0002','dissatisfied',?::jsonb)",UUID.randomUUID(),review,"{\"problem_seconds\":[{\"start_s\":0.8,\"end_s\":1.6}]}");
                String claimUrl="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/reviews/"+review+"/video-identity";
                assertEquals(201,post(h,j,claimUrl,"owner",Map.of("video_sha256",sha,"video_size_bytes",bytes)).statusCode());
                assertEquals(200,post(h,j,claimUrl,"owner",Map.of("video_sha256",sha,"video_size_bytes",bytes)).statusCode());
                assertEquals(409,post(h,j,claimUrl,"owner",Map.of("video_sha256","0".repeat(64),"video_size_bytes",bytes)).statusCode());
                var body=Map.of("batch_id",batch.toString(),"record_client_id","rec1");
                var first=post(h,j,base,"operator",body);assertEquals(200,first.statusCode(),first.body());
                var data=j.readTree(first.body());assertEquals(10,data.path("frame_count").asInt());assertEquals(7,data.path("problem_frame_count").asInt());
                assertEquals("client_asserted_sha256_not_server_observed_model_input",data.path("review_video_binding").asString()); assertTrue(data.path("verified_same_video_quality_ratio").isNull());
                assertEquals(200,post(h,j,base,"operator",body).statusCode());
                assertEquals(403,post(h,j,base,"owner",body).statusCode());
                db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,2,false)",record);
                assertEquals(422,post(h,j,base,"operator",body).statusCode());
            }
        }
    }
    static HttpResponse<String> post(HttpClient h,JsonMapper j,String url,String owner,Object body) throws Exception {
        return h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
}
