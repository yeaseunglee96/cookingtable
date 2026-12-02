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

class ReviewMetricsIntegrationTest {
    @Test void funnelCountsSessionsButQualityStaysInOneReadCohort() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_metrics_test");
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_metrics_test",
                "--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin")) {
                var db=app.getBean(JdbcTemplate.class);var j=JsonMapper.builder().build();var h=HttpClient.newHttpClient();
                UUID user=UUID.randomUUID(),a=UUID.randomUUID(),b=UUID.randomUUID(),sa=UUID.randomUUID(),sb=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","시험자");
                for(UUID read:List.of(a,b)) {
                    db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                    db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                }
                db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s,created_at) VALUES (?,?,'session-a',?,'unknown',10,now()-interval '2 minutes'),(?,?,'session-b',?,'unknown',10,now()-interval '2 minutes')",sa,user,a,sb,user,b);
                UUID problem=UUID.randomUUID(),request=UUID.randomUUID(),result1=UUID.randomUUID(),result2=UUID.randomUUID();
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'problem-1','dissatisfied','{}'::jsonb,now()-interval '1 minute'),(?,?,'problem-2','dissatisfied','{}'::jsonb,now()-interval '1 minute')",problem,sa,UUID.randomUUID(),sa);
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'request-1','relabel_requested',?::jsonb,now()-interval '1 minute')",request,sa,"{\"reference_event_id\":\""+problem+"\"}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'result-1','relabel_result',?::jsonb,now()-interval '1 minute'),(?,?,'result-2','relabel_result',?::jsonb,now()-interval '1 minute')",result1,sa,"{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+b+"\",\"video_match\":\"unverified\"}",result2,sa,"{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+b+"\",\"video_match\":\"unverified\"}");
                db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'satisfied-1','followup_satisfaction',?::jsonb,now()-interval '1 minute'),(?,?,'dissatisfied-1','followup_satisfaction',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),sa,"{\"reference_event_id\":\""+result1+"\",\"satisfaction\":\"satisfied\"}",UUID.randomUUID(),sa,"{\"reference_event_id\":\""+result2+"\",\"satisfaction\":\"dissatisfied\"}");
                String from=URLEncoder.encode(OffsetDateTime.now().minusDays(1).toString(),StandardCharsets.UTF_8),until=URLEncoder.encode(OffsetDateTime.now().toString(),StandardCharsets.UTF_8);
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/admin/reviews/summary?from="+from+"&until="+until;
                var all=j.readTree(get(h,base));assertEquals(2,all.path("eligible_sessions").asInt());assertEquals(1,all.path("eligible_owners").asInt());
                assertEquals(1,all.path("answered_sessions").asInt());assertTrue(all.path("dissatisfied_sessions").isNull());
                var one=j.readTree(get(h,base+"&read_id="+a));assertEquals(1,one.path("eligible_sessions").asInt());
                assertEquals(1,one.path("dissatisfied_sessions").asInt());assertEquals(2,one.path("dissatisfaction_event_total").asInt());
                assertEquals(1,one.path("followup_explicit_satisfied_events").asInt(),one.toString());assertEquals(1,one.path("followup_explicit_dissatisfied_events").asInt(),one.toString());
                assertTrue(one.path("relabel_same_video_verified_sessions").isNull());assertEquals(a.toString(),one.path("quality_cohort").path("read_id").asString());
            }
        }
    }
    static String get(HttpClient h,String url) throws Exception {var r=h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id","admin").GET().build(),HttpResponse.BodyHandlers.ofString());assertEquals(200,r.statusCode(),r.body());return r.body();}
}
