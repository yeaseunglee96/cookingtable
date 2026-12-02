package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Real HTTP human-error cases not covered by the ordinary retry flow. */
class ReviewHumanErrorIntegrationTest {
    @Test void badIntervalsWrongSessionOutOfOrderAndDeletedAccountReplay() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
            var app=ReviewRecoveryIntegrationTest.start("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres")) {
            var db=app.getBean(JdbcTemplate.class);var json=JsonMapper.builder().build();var http=HttpClient.newHttpClient();
            String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
            UUID owner=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'human-owner','실수시험')",owner);
            var steps=List.of(Map.<String,Object>of("label","원본","start_s",0,"end_s",10));var ids=new ArrayList<String>();
            for(int i=0;i<2;i++) {
                UUID read=UUID.randomUUID();db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,owner,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,json.writeValueAsString(steps),ReadTrailApi.stepsSha(steps),"v1");
                var response=post(http,json,base+"/reads/"+read+"/reviews",Map.of("client_review_id","human-review-"+i,"read_id",read.toString(),"video_duration_s",10));
                assertEquals(201,response.statusCode(),response.body());ids.add(json.readTree(response.body()).path("review_id").asString());
            }
            String path=base+"/reviews/"+ids.get(0)+"/events";
            for(var range:List.of(Map.of("start_s",3,"end_s",3),Map.of("start_s",4,"end_s",2),Map.of("start_s",9,"end_s",11)))
                assertEquals(422,post(http,json,path,Map.of("client_event_id","bad-seconds-"+range.get("start_s")+"-"+range.get("end_s"),"kind","dissatisfied","problem_seconds",List.of(range))).statusCode());
            for(var range:List.of(Map.of("start_frame",4,"end_frame",4),Map.of("start_frame",5,"end_frame",2),Map.of("start_frame",9,"end_frame",11)))
                assertEquals(422,post(http,json,path,Map.of("client_event_id","bad-frames-"+range.get("start_frame")+"-"+range.get("end_frame"),"kind","dissatisfied","problem_frames",List.of(range),"reported_frame_count",10)).statusCode());
            assertEquals(422,post(http,json,path,Map.of("client_event_id","empty-range-1","kind","dissatisfied","problem_seconds",List.of())).statusCode());
            assertEquals(422,post(http,json,path,Map.of("client_event_id","early-result-1","kind","relabel_result","reference_event_id",UUID.randomUUID().toString(),"result_read_id",UUID.randomUUID().toString())).statusCode());
            assertEquals(422,post(http,json,path,Map.of("client_event_id","early-follow-1","kind","followup_satisfaction","reference_event_id",UUID.randomUUID().toString(),"satisfaction","satisfied")).statusCode());
            var revision=post(http,json,base+"/reviews/"+ids.get(1)+"/revisions",Map.of("client_revision_id","other-revision-1","steps",List.of(Map.of("label","수정","start_s",0,"end_s",10))));
            assertEquals(201,revision.statusCode(),revision.body());String foreignRevision=json.readTree(revision.body()).path("review_revision_id").asString();
            assertEquals(422,post(http,json,path,Map.of("client_event_id","cross-revision-1","kind","corrected","review_revision_id",foreignRevision)).statusCode());
            var accept=Map.of("client_event_id","accepted-0001","kind","accepted_unchanged","accepted_steps",steps);
            assertEquals(201,post(http,json,path,accept).statusCode());assertEquals(200,post(http,json,path,accept).statusCode());
            assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
            var deletion=http.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","human-owner").DELETE().build(),HttpResponse.BodyHandlers.ofString());assertEquals(204,deletion.statusCode());
            assertEquals(401,post(http,json,path,accept).statusCode());
            assertEquals(201,post(http,json,base+"/users",Map.of("nickname","재가입시험")).statusCode());
            assertEquals(404,post(http,json,path,accept).statusCode());assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
        }
    }
    static HttpResponse<String> post(HttpClient h,JsonMapper j,String url,Object body) throws Exception {
        return h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id","human-owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
}
