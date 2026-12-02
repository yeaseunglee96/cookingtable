package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.time.OffsetDateTime;
import java.util.*;
import java.net.*;
import java.net.http.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class ReviewCohortIntegrationTest {
    @Test void groupsVersionsAndKeepsUnknownIdentityOutsideClaimedDeduplication() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres",
                "--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin")) {
                var db=app.getBean(JdbcTemplate.class); UUID u=UUID.randomUUID(), other=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?, 'cohort-owner','fixture')",u);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?, 'cohort-other','fixture-other')",other);
                UUID source=null, relabelRead=null;
                for(int i=0;i<7;i++) {
                    UUID read=UUID.randomUUID(), session=UUID.randomUUID();
                    UUID owner=i==6?other:u;
                    if(i==0) source=session;
                    if(i==5) relabelRead=read;
                    String model=i==3?"other-model":"model", build=i==4?null:"c".repeat(16);
                    db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at,adapter,frame_width_px,build_id) VALUES (?,?,?,?,?,?,?,?,?,3,'ok',now(),'none',448,?)",read,owner,"requested",model,"medium","v1","a".repeat(64),10,1,build);
                    db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                    if(i<2 || i==6) db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_sha256,video_size_bytes,video_duration_s,created_at) VALUES (?,?,?,?, 'client_reported',?,10,10,now()-interval '2 minutes')",session,owner,"cohort-"+i,read,"d".repeat(64));
                    else db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s,created_at) VALUES (?,?,?,?,'unknown',10,now()-interval '2 minutes')",session,owner,"cohort-"+i,read);
                }
                UUID problem=UUID.randomUUID(), request=UUID.randomUUID();
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'problem-1','dissatisfied',?::jsonb,now()-interval '1 minute'),(?,?,'problem-2','dissatisfied',?::jsonb,now()-interval '1 minute')",problem,source,"{\"problem_seconds\":[{\"start_s\":1,\"end_s\":3}]}",UUID.randomUUID(),source,"{\"problem_seconds\":[{\"start_s\":2,\"end_s\":4}]}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'request-1','relabel_requested',?::jsonb,now()-interval '1 minute')",request,source,"{\"reference_event_id\":\""+problem+"\"}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'result-1','relabel_result',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),source,"{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+relabelRead+"\",\"video_match\":\"unverified\"}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'accepted-1','accepted_unchanged',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),source,"{\"accepted_steps\":[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]}");
                UUID rec=UUID.randomUUID(),upload=UUID.randomUUID(),batch=UUID.randomUUID();
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'frame-record','fixture','2026-11-11',10)",rec,u);
                db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",rec);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at) VALUES (?,?,1,?,now())",upload,rec,"d".repeat(64));
                db.update("INSERT INTO app_service.export_batch(id,kind,purpose,destination,exported_by,state) VALUES (?,'candidate_video','test','fixture','fixture','complete')",batch);
                db.update("INSERT INTO app_service.review_frame_evidence(id,review_id,record_id,upload_id,batch_id,video_sha256,size_bytes,pts_sha256,time_base_num,time_base_den,original_pts,frame_count,created_at) VALUES (?,?,?,?,?,?,1,?,1,1,'[0,1,2,3,4]'::jsonb,5,now()-interval '1 minute')",UUID.randomUUID(),source,rec,upload,batch,"d".repeat(64),"e".repeat(64));
                var result=app.getBean(ReviewCohortApi.class).cohorts(OffsetDateTime.now().minusDays(1),OffsetDateTime.now());
                assertEquals(1L,result.get("unknown_pipeline_sessions"));
                assertEquals(1L,result.get("unknown_pipeline_owners"));
                assertEquals(1L,result.get("relabel_result_excluded_sessions"));
                assertEquals(1L,result.get("relabel_result_excluded_owners"));
                var groups=(List<Map<String,Object>>)result.get("cohorts"); assertEquals(2,groups.size());
                var main=groups.stream().filter(x->x.get("model").equals("model")).findFirst().orElseThrow();
                assertEquals(4L,main.get("sessions")); assertEquals(2L,main.get("owners")); assertEquals(1L,main.get("video_identity_unknown_sessions"));
                assertEquals(1L,main.get("answered_sessions")); assertEquals(1L,main.get("ever_dissatisfied_sessions"));
                assertEquals(1L,main.get("accepted_unchanged_sessions")); assertEquals(true,main.get("quality_counts_may_overlap"));
                assertEquals(1L,main.get("claimed_video_duplicate_sessions")); assertEquals(2L,main.get("claimed_video_deduplicated_sessions")); assertEquals(2L,main.get("claimed_video_deduplicated_owners"));
                assertEquals(1L,main.get("dissatisfaction_interval_frame_measured_sessions")); assertEquals(5L,main.get("decoded_frames"));
                assertEquals(3L,main.get("problem_decoded_frames")); assertEquals("0.600000000000",main.get("measured_dissatisfaction_interval_frame_ratio").toString());
                assertNull(main.get("verified_same_video_quality_ratio"));
                var http=HttpClient.newHttpClient();
                var url="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/admin/reviews/model-cohorts?from="+URLEncoder.encode(OffsetDateTime.now().minusDays(1).toString(),java.nio.charset.StandardCharsets.UTF_8)+"&until="+URLEncoder.encode(OffsetDateTime.now().toString(),java.nio.charset.StandardCharsets.UTF_8);
                var response=http.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id","admin").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,response.statusCode()); assertTrue(response.headers().firstValue("Cache-Control").orElse("").contains("no-store"));
                assertNotEquals(200,http.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id","cohort-owner").GET().build(),HttpResponse.BodyHandlers.ofString()).statusCode());
            }
        }
    }
}
