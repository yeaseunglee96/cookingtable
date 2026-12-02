package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ReviewExportIntegrationTest {
    @Test void adminDiscoversReadingAndExportsPseudonymousBoundedHistory() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_export_test");
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_export_test",
                "--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin")) {
                var db=app.getBean(JdbcTemplate.class);var h=HttpClient.newHttpClient();var j=JsonMapper.builder().build();
                UUID user=UUID.randomUUID(),read=UUID.randomUUID(),review=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"private-owner","비공개이름");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"썰기\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s,created_at) VALUES (?,?,'export-0001',?,'unknown',10,now()-interval '2 minutes')",review,user,read);
                UUID problemId=UUID.randomUUID(); db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'event-0001','dissatisfied',?::jsonb,now()-interval '1 minute')",problemId,review,"{\"comment\":\"private free text\",\"reasons\":[\"label_wrong\"],\"problem_seconds\":[{\"start_s\":1,\"end_s\":2}]}");
                UUID linkedRead=UUID.randomUUID(),foreign=UUID.randomUUID(),foreignRead=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",foreign,"foreign-owner","다른주인");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now()),(?,?,?,?,?,?,10,1,3,'ok',now())",linkedRead,user,"fixture","medium","v2","c".repeat(64),foreignRead,foreign,"fixture","medium","v2","d".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?),(?,?::jsonb,?,?)",linkedRead,"[{\"label\":\"고친단계\",\"start_s\":0,\"end_s\":10}]","e".repeat(64),"v2",foreignRead,"[{\"label\":\"foreign private label\",\"start_s\":0,\"end_s\":10}]","f".repeat(64),"v2");
                UUID requestId=UUID.randomUUID();
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'request-0001','relabel_requested',?::jsonb,now()-interval '1 minute')",requestId,review,"{\"reference_event_id\":\""+problemId+"\"}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'result-0001','relabel_result',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),review,"{\"reference_event_id\":\""+requestId+"\",\"result_read_id\":\""+linkedRead+"\",\"video_match\":\"unverified\"}");
                assertThrows(Exception.class,()->db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'result-0002','relabel_result',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),review,"{\"reference_event_id\":\""+requestId+"\",\"result_read_id\":\""+foreignRead+"\",\"video_match\":\"unverified\"}"));
                db.update("INSERT INTO app_service.review_video_claim(review_id,video_sha256,video_size_bytes) VALUES (?,?,1)",review,"a".repeat(64));
                UUID rec=UUID.randomUUID(),upload=UUID.randomUUID(),batch=UUID.randomUUID();
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-11',10)",rec,user,"record1","요리");
                db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",rec);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at) VALUES (?,?,1,?,now())",upload,rec,"a".repeat(64));
                db.update("INSERT INTO app_service.export_batch(id,kind,purpose,destination,exported_by,state) VALUES (?,'candidate_video','test','fixture','fixture','complete')",batch);
                db.update("INSERT INTO app_service.review_frame_evidence(id,review_id,record_id,upload_id,batch_id,video_sha256,size_bytes,pts_sha256,time_base_num,time_base_den,original_pts,frame_count,created_at) VALUES (?,?,?,?,?,?,1,?,1,1,'[0,1,2,3,4]'::jsonb,5,now()-interval '1 minute')",UUID.randomUUID(),review,rec,upload,batch,"a".repeat(64),"b".repeat(64));
                String from=URLEncoder.encode(OffsetDateTime.now().minusDays(1).toString(),StandardCharsets.UTF_8),until=URLEncoder.encode(OffsetDateTime.now().toString(),StandardCharsets.UTF_8);
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/admin/reviews/";
                var cohorts=get(h,base+"cohorts?from="+from+"&until="+until,"admin");assertEquals(200,cohorts.statusCode(),cohorts.body());
                assertEquals(read.toString(),j.readTree(cohorts.body()).path("cohorts").get(0).path("read_id").asString());
                String export=base+"export?from="+from+"&until="+until+"&read_id="+read;
                assertEquals(403,get(h,export,"private-owner").statusCode());
                var out=get(h,export,"admin");assertEquals(200,out.statusCode(),out.body());
                assertTrue(out.headers().firstValue("Cache-Control").orElse("").contains("no-store"));
                assertFalse(out.body().contains("private-owner"));assertFalse(out.body().contains("비공개이름"));assertFalse(out.body().contains(user.toString()));assertFalse(out.body().contains("private free text"));assertFalse(out.body().contains("foreign private label"));
                var body=j.readTree(out.body());assertTrue(body.path("cost").isNull());assertEquals(1,body.path("sessions").size());
                assertEquals(1,body.path("linked_result_versions").size()); assertEquals("고친단계",body.path("linked_result_versions").get(0).path("steps").get(0).path("label").asString());
                assertFalse(body.path("exported_at").isNull());assertFalse(body.path("usage_observed_at").isNull());
                assertEquals("a".repeat(64),body.path("sessions").get(0).path("video_sha256").asString());
                assertEquals("a".repeat(64),body.path("sessions").get(0).path("frame_evidence").path("source_sha256").asString());
                assertEquals(5,body.path("sessions").get(0).path("frame_evidence").path("frame_count").asInt());
                assertEquals(1,body.path("sessions").get(0).path("frame_evidence").path("problem_frame_count").asInt());
                assertTrue(body.path("sessions").get(0).path("frame_evidence").path("verified_same_video_quality_ratio").isNull());
                assertEquals("label_wrong",body.path("sessions").get(0).path("events").get(0).path("payload").path("reasons").get(0).asString());
                var again=j.readTree(get(h,export,"admin").body());assertNotEquals(body.path("sessions").get(0).path("participant_alias").asString(),again.path("sessions").get(0).path("participant_alias").asString());
            }
        }
    }
    static HttpResponse<String> get(HttpClient h,String url,String owner) throws Exception {return h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).GET().build(),HttpResponse.BodyHandlers.ofString());}
}
