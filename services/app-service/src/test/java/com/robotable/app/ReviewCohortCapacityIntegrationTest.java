package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.*;
import java.util.concurrent.TimeUnit;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Opt-in 100-owner aggregate check; this fixture has no uploaded video or frame manifests. */
class ReviewCohortCapacityIntegrationTest {
    @Test @EnabledIfSystemProperty(named="review.cohort.load",matches="true")
    void aggregateOneHundredSyntheticOwners() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
            var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0",
                "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres","--spring.datasource.username=postgres",
                "--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=admin")) {
            var db=app.getBean(JdbcTemplate.class); String steps="[{\"label\":\"fixture\",\"start_s\":0,\"end_s\":10}]";
            for(int i=0;i<100;i++) {
                UUID user=UUID.randomUUID(),read=UUID.randomUUID(),review=UUID.randomUUID();int within=i%50;
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"cohort-load-owner-"+i,"cohort-load-nick-"+i);
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at,adapter,frame_width_px,build_id) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now(),'none',448,?)",read,user,"fixture",i<50?"model-a":"model-b","medium","v1","a".repeat(64),"b".repeat(16));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,steps,"c".repeat(64),"v1");
                db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s,created_at) VALUES (?,?,?,?,'unknown',10,now()-interval '2 minutes')",review,user,"cohort-load-"+i,read);
                if(within<5) db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'dissatisfied-1','dissatisfied','{\"comment\":\"fixture\"}'::jsonb,now()-interval '1 minute')",UUID.randomUUID(),review);
                if(within<40) db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload,received_at) VALUES (?,?,'accepted-1','accepted_unchanged',?::jsonb,now()-interval '1 minute')",UUID.randomUUID(),review,"{\"accepted_steps\":"+steps+"}");
            }
            String from=URLEncoder.encode(OffsetDateTime.now().minusDays(1).toString(),StandardCharsets.UTF_8), until=URLEncoder.encode(OffsetDateTime.now().toString(),StandardCharsets.UTF_8);
            var req=HttpRequest.newBuilder(URI.create("http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/admin/reviews/model-cohorts?from="+from+"&until="+until)).header("X-Owner-Id","admin").GET().build();
            long start=System.nanoTime();var response=HttpClient.newHttpClient().send(req,HttpResponse.BodyHandlers.ofString());long ms=TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start);
            assertEquals(200,response.statusCode(),response.body());var result=JsonMapper.builder().build().readTree(response.body());
            assertEquals(2,result.path("cohorts").size());assertEquals(0,result.path("unknown_pipeline_sessions").asInt());
            for(var group:result.path("cohorts")) {
                assertEquals(50,group.path("sessions").asInt());assertEquals(50,group.path("owners").asInt());
                assertEquals(40,group.path("answered_sessions").asInt());assertEquals(10,group.path("unanswered_sessions").asInt());
                assertEquals(40,group.path("accepted_unchanged_sessions").asInt());assertEquals(5,group.path("ever_dissatisfied_sessions").asInt());
                assertTrue(group.path("quality_counts_may_overlap").asBoolean());assertEquals(50,group.path("video_identity_unknown_sessions").asInt());
                assertEquals(0,group.path("dissatisfaction_interval_frame_measured_sessions").asInt());assertEquals(50,group.path("frame_unmeasured_sessions").asInt());
                assertTrue(group.path("measured_dissatisfaction_interval_frame_ratio").isNull());
            }
            System.out.println("COHORT_CAPACITY synthetic_owners=100 model_groups=2 sessions_per_group=50 answered=40 unanswered=10 overlapping_dissatisfied=5 frame_manifests=0 http_status=200 elapsed_ms="+ms);
        }
    }
}
