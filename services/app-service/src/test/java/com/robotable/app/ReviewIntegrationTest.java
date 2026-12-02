package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.*;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Real HTTP and isolated PostgreSQL; no production data or model calls. */
class ReviewIntegrationTest {
    @Test void ownerIdempotencyAndHonestCompletion() throws Exception {
        try (var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_test");
            try (ConfigurableApplicationContext app=new SpringApplicationBuilder(Application.class).run("--server.port=0",
                 "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_test",
                 "--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header","--app.dev-admin-owners=owner")) {
                var db=app.getBean(JdbcTemplate.class); var json=JsonMapper.builder().build(); var http=HttpClient.newHttpClient();
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                UUID user=UUID.randomUUID(), other=UUID.randomUUID(), rec=UUID.randomUUID(), read=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",user,"owner","검수자",other,"other","다른사람");
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-11',10)",rec,user,"record1","요리");
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"record1","test","medium","v1","a".repeat(64));
                var steps=List.of(Map.<String,Object>of("label","썰기","start_s",0,"end_s",10));
                String encoded=json.writeValueAsString(steps);
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",read,encoded,ReadTrailApi.stepsSha(steps),"v1","record1");
                db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id) VALUES (?,1,'test',?::jsonb,0,?),(?,2,'test',?::jsonb,1,?)",rec,encoded,read,rec,"[{\"label\":\"볶기\",\"start_s\":0,\"end_s\":10}]",read);
                String draftPath="/reads/"+read+"/draft";
                assertEquals(200,post(http,json,base,"owner",draftPath,Map.of("steps",steps,"postprocess_version","v1","record_id","record1")).statusCode());
                assertEquals(409,post(http,json,base,"owner",draftPath,Map.of("steps",steps,"postprocess_version","v2","record_id","record1")).statusCode());
                assertEquals(422,post(http,json,base,"owner",draftPath,Map.of("steps",steps,"postprocess_version","v1","record_id","wrong-record")).statusCode());
                UUID collision=UUID.randomUUID();
                var a=List.of(Map.<String,Object>of("label","a\t0\t1\nb","start_s",1,"end_s",2));
                var b=List.of(Map.<String,Object>of("label","a","start_s",0,"end_s",1),Map.<String,Object>of("label","b","start_s",1,"end_s",2));
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",collision,user,"test","medium","v1","d".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",collision,json.writeValueAsString(a),ReadTrailApi.stepsSha(a),"v1");
                assertEquals(409,post(http,json,base,"owner","/reads/"+collision+"/draft",Map.of("steps",b,"postprocess_version","v1")).statusCode());
                var start=Map.of("client_review_id","review-0001","read_id",read.toString(),"client_observed_at","2026-11-11T19:00:00+09:00");
                var first=post(http,json,base,"owner","/records/record1/reviews",start); assertEquals(201,first.statusCode(),first.body());
                String review=json.readTree(first.body()).path("review_id").asString();
                assertEquals(200,post(http,json,base,"owner","/records/record1/reviews",start).statusCode());
                assertEquals(409,post(http,json,base,"owner","/records/record1/reviews",Map.of("client_review_id","review-0001","read_id",read.toString(),"client_observed_at","2026-11-11T19:01:00+09:00")).statusCode());
                var get=http.send(HttpRequest.newBuilder(URI.create(base+"/records/record1/reviews/"+review)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,get.statusCode()); assertFalse(json.readTree(get.body()).path("client_observed_at").isNull());
                assertEquals(404,post(http,json,base,"other","/records/record1/reviews",start).statusCode());
                String path="/records/record1/reviews/"+review+"/events";
                var ranges=Map.of("client_event_id","problem-0001","kind","dissatisfied",
                    "problem_seconds",List.of(Map.of("start_s",1,"end_s",4),Map.of("start_s",3,"end_s",6)),
                    "problem_frames",List.of(Map.of("start_frame",2,"end_frame",8),Map.of("start_frame",5,"end_frame",10)),"reported_frame_count",20);
                var problem=post(http,json,base,"owner",path,ranges); assertEquals(201,problem.statusCode(),problem.body());
                assertEquals(5,json.readTree(problem.body()).path("problem_seconds_union").asInt());
                assertEquals(8,json.readTree(problem.body()).path("reported_problem_frames_union").asInt());
                assertTrue(json.readTree(problem.body()).path("frame_ratio").isNull());
                assertEquals(422,post(http,json,base,"owner",path,Map.of("client_event_id","problem-0002","kind","dissatisfied","problem_seconds",List.of(Map.of("start_s",9,"end_s",11)))).statusCode());
                var wrong=Map.of("client_event_id","event-0001","kind","accepted_unchanged","revision",2);
                assertEquals(422,post(http,json,base,"owner",path,wrong).statusCode());
                var accept=Map.of("client_event_id","event-0001","kind","accepted_unchanged","revision",1);
                assertEquals(201,post(http,json,base,"owner",path,accept).statusCode());
                assertEquals(200,post(http,json,base,"owner",path,accept).statusCode());
                assertEquals(409,post(http,json,base,"owner",path,Map.of("client_event_id","event-0001","kind","corrected","revision",2)).statusCode());
                assertEquals(409,post(http,json,base,"owner",path,Map.of("client_event_id","event-0002","kind","corrected","revision",2)).statusCode());
                assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
                assertThrows(Exception.class,()->db.update("UPDATE app_service.review_event SET kind='abandoned'"));
                String problemId=json.readTree(problem.body()).path("event_id").asString();
                var request=post(http,json,base,"owner",path,Map.of("client_event_id","relabel-0001","kind","relabel_requested","reference_event_id",problemId));
                assertEquals(201,request.statusCode(),request.body());
                String requestId=json.readTree(request.body()).path("event_id").asString();
                assertEquals(422,post(http,json,base,"owner",path,Map.of("client_event_id","relresult-0001","kind","relabel_result","reference_event_id",requestId,"result_read_id",read.toString())).statusCode());
                UUID read2=UUID.randomUUID();
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now())",read2,user,"record1","test","medium","v1","b".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",read2,encoded,ReadTrailApi.stepsSha(steps),"v1","record1");
                UUID wrongRead=UUID.randomUUID();
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now())",wrongRead,user,"different-record","test","medium","v1","e".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",wrongRead,encoded,ReadTrailApi.stepsSha(steps),"v1","different-record");
                assertEquals(422,post(http,json,base,"owner",path,Map.of("client_event_id","wrong-result-1","kind","relabel_result","reference_event_id",requestId,"result_read_id",wrongRead.toString())).statusCode());
                var result=post(http,json,base,"owner",path,Map.of("client_event_id","relresult-0001","kind","relabel_result","reference_event_id",requestId,"result_read_id",read2.toString()));
                assertEquals(201,result.statusCode(),result.body());
                String resultId=json.readTree(result.body()).path("event_id").asString();
                var retryProblem=Map.of("client_event_id","retry-problem-1","kind","dissatisfied","reference_event_id",resultId,"comment","다시 수정해 주세요");
                var retry=post(http,json,base,"owner",path,retryProblem); assertEquals(201,retry.statusCode(),retry.body());
                assertEquals(200,post(http,json,base,"owner",path,retryProblem).statusCode());
                assertEquals(409,post(http,json,base,"owner",path,Map.of("client_event_id","retry-problem-1","kind","dissatisfied","reference_event_id",resultId,"comment","다른 내용")).statusCode());
                assertEquals(422,post(http,json,base,"owner",path,Map.of("client_event_id","retry-wrong-1","kind","dissatisfied","reference_event_id",requestId,"comment","다시" )).statusCode());
                var retryRequest=post(http,json,base,"owner",path,Map.of("client_event_id","retry-request-1","kind","relabel_requested","reference_event_id",json.readTree(retry.body()).path("event_id").asString()));
                assertEquals(201,retryRequest.statusCode(),retryRequest.body());
                assertEquals(422,post(http,json,base,"owner",path,Map.of("client_event_id","retry-result-reused","kind","relabel_result","reference_event_id",json.readTree(retryRequest.body()).path("event_id").asString(),"result_read_id",read2.toString())).statusCode());
                UUID retryRead=UUID.randomUUID();
                db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now())",retryRead,user,"record1","test","medium","v1","f".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",retryRead,encoded,ReadTrailApi.stepsSha(steps),"v1","record1");
                var retryResult=post(http,json,base,"owner",path,Map.of("client_event_id","retry-result-1","kind","relabel_result","reference_event_id",json.readTree(retryRequest.body()).path("event_id").asString(),"result_read_id",retryRead.toString()));
                assertEquals(201,retryResult.statusCode(),retryResult.body());
                assertEquals(200,post(http,json,base,"owner",path,Map.of("client_event_id","retry-result-1","kind","relabel_result","reference_event_id",json.readTree(retryRequest.body()).path("event_id").asString(),"result_read_id",retryRead.toString())).statusCode());
                var retryAgain=post(http,json,base,"owner",path,Map.of("client_event_id","retry-problem-2","kind","dissatisfied","reference_event_id",json.readTree(retryResult.body()).path("event_id").asString(),"comment","다시"));
                assertEquals(201,retryAgain.statusCode(),retryAgain.body());
                var rating=post(http,json,base,"owner","/records/record1/ratings",Map.of("client_rating_id","rating-0001","score",2,"scale",2,"rated_at","2026-11-11T19:00:00+09:00","read_id",read2.toString()));
                assertEquals(201,rating.statusCode(),rating.body());
                String ratingId=json.readTree(rating.body()).path("rating_id").asString();
                var follow=post(http,json,base,"owner",path,Map.of("client_event_id","follow-0001","kind","followup_satisfaction","reference_event_id",resultId,"rating_id",ratingId));
                assertEquals(201,follow.statusCode(),follow.body());
                assertEquals(200,post(http,json,base,"owner",path,Map.of("client_event_id","follow-0001","kind","followup_satisfaction","reference_event_id",resultId,"rating_id",ratingId)).statusCode());
                // Exposure and explicit acceptance work without a saved record or reward.
                UUID read3=UUID.randomUUID();
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read3,user,"test","medium","v1","c".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read3,encoded,ReadTrailApi.stepsSha(steps),"v1");
                var beforeRecords=db.queryForObject("SELECT count(*) FROM app_service.record",Integer.class);
                var beforeScores=db.queryForObject("SELECT count(*) FROM app_service.score_event",Integer.class);
                var detachedStart=Map.of("client_review_id","standalone-0001","read_id",read3.toString(),"video_duration_s",10,"client_observed_at","2026-11-11T19:00:00+09:00");
                String startPath="/reads/"+read3+"/reviews";
                var exposed=post(http,json,base,"owner",startPath,detachedStart); assertEquals(201,exposed.statusCode(),exposed.body());
                assertEquals(200,post(http,json,base,"owner",startPath,detachedStart).statusCode());
                assertEquals(404,post(http,json,base,"other",startPath,detachedStart).statusCode());
                String detached=json.readTree(exposed.body()).path("review_id").asString(), detachedPath="/reviews/"+detached+"/events";
                assertEquals(409,post(http,json,base,"owner",startPath,Map.of("client_review_id","new-root-0001","read_id",read3.toString(),"video_duration_s",10)).statusCode());
                assertEquals(422,post(http,json,base,"owner",detachedPath,Map.of("client_event_id","empty-problem-1","kind","dissatisfied","comment"," ")).statusCode());
                var dissatisfaction=post(http,json,base,"owner",detachedPath,Map.of("client_event_id","det-problem-1","kind","dissatisfied","comment","틀렸어요"));
                assertEquals(201,dissatisfaction.statusCode(),dissatisfaction.body());
                var detRequest=post(http,json,base,"owner",detachedPath,Map.of("client_event_id","det-request-1","kind","relabel_requested","reference_event_id",json.readTree(dissatisfaction.body()).path("event_id").asString()));
                assertEquals(201,detRequest.statusCode());
                var detResult=post(http,json,base,"owner",detachedPath,Map.of("client_event_id","det-result-1","kind","relabel_result","reference_event_id",json.readTree(detRequest.body()).path("event_id").asString(),"result_read_id",read2.toString()));
                assertEquals(201,detResult.statusCode(),detResult.body());
                var detFollow=post(http,json,base,"owner",detachedPath,Map.of("client_event_id","det-follow-1","kind","followup_satisfaction","reference_event_id",json.readTree(detResult.body()).path("event_id").asString(),"satisfaction","satisfied"));
                assertEquals(201,detFollow.statusCode(),detFollow.body());
                assertEquals(409,post(http,json,base,"owner",detachedPath,Map.of("client_event_id","det-follow-2","kind","followup_satisfaction","reference_event_id",json.readTree(detResult.body()).path("event_id").asString(),"satisfaction","dissatisfied")).statusCode());
                assertEquals(422,post(http,json,base,"owner",detachedPath,Map.of("client_event_id","accept-0001","kind","accepted_unchanged","accepted_steps",List.of(Map.of("label","wrong","start_s",0,"end_s",10)))).statusCode());
                assertEquals(201,post(http,json,base,"owner",detachedPath,Map.of("client_event_id","accept-0001","kind","accepted_unchanged","accepted_steps",steps)).statusCode());
                var exposed2=post(http,json,base,"owner",startPath,Map.of("client_review_id","standalone-0002","read_id",read3.toString(),"video_duration_s",10,"previous_review_id",detached));
                assertEquals(201,exposed2.statusCode(),exposed2.body());
                String detached2=json.readTree(exposed2.body()).path("review_id").asString();
                var changed=List.of(Map.of("label","볶기","start_s",0,"end_s",10));
                assertEquals(422,post(http,json,base,"owner","/reviews/"+detached2+"/revisions",Map.of("client_revision_id","beyond-0001","steps",List.of(Map.of("label","x","start_s",0,"end_s",11.25)))).statusCode());
                var version=post(http,json,base,"owner","/reviews/"+detached2+"/revisions",Map.of("client_revision_id","revision-0001","steps",changed));
                assertEquals(201,version.statusCode(),version.body());
                String revisionId=json.readTree(version.body()).path("review_revision_id").asString();
                assertEquals(201,post(http,json,base,"owner","/reviews/"+detached2+"/events",Map.of("client_event_id","correct-0001","kind","corrected","review_revision_id",revisionId)).statusCode());
                var nextSteps=List.of(Map.of("label","볶기","start_s",1,"end_s",10));
                var change=Map.of("client_change_id","change-0001","kind","boundary_move","before",changed,"after",nextSteps,"client_changed_at","2026-11-13T08:00:00+09:00");
                var audit=Map.of("client_revision_id","revision-audit-1","parent_revision_id",revisionId,"steps",nextSteps,"changes",List.of(change));
                var audited=post(http,json,base,"owner","/reviews/"+detached2+"/revisions",audit);
                assertEquals(201,audited.statusCode(),audited.body());
                assertEquals(200,post(http,json,base,"owner","/reviews/"+detached2+"/revisions",audit).statusCode());
                assertEquals(422,post(http,json,base,"owner","/reviews/"+detached2+"/revisions",Map.of("client_revision_id","invalid-chain-1","parent_revision_id",revisionId,"steps",nextSteps,"changes",List.of(Map.of("client_change_id","change-0002","kind","boundary_move","before",steps,"after",nextSteps)))).statusCode());
                assertEquals(404,post(http,json,base,"other","/reviews/"+detached2+"/revisions",audit).statusCode());
                var auditGet=http.send(HttpRequest.newBuilder(URI.create(base+"/reviews/"+detached2)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(1,json.readTree(auditGet.body()).path("revision_audit_version").asInt());
                assertEquals(1,json.readTree(auditGet.body()).path("timestamp_audit_version").asInt());
                assertEquals(2,json.readTree(auditGet.body()).path("revisions").size());
                assertTrue(json.readTree(auditGet.body()).path("revisions").toString().contains("client_changed_at"));
                var storedChange=db.queryForObject("SELECT changes->0->>'client_changed_at' FROM app_service.review_revision WHERE client_revision_id='revision-audit-1'",String.class);
                assertEquals(java.time.Instant.parse("2026-11-12T23:00:00Z"),java.time.OffsetDateTime.parse(storedChange).toInstant());
                var childStart=post(http,json,base,"owner",startPath,Map.of("client_review_id","audit-child-1","read_id",read3.toString(),"video_duration_s",10,"previous_review_id",detached2));
                assertEquals(201,childStart.statusCode(),childStart.body());
                String child=json.readTree(childStart.body()).path("review_id").asString();
                var childAudit=Map.of("client_revision_id","revision-child-1","parent_revision_id",json.readTree(audited.body()).path("review_revision_id").asString(),"steps",changed,"changes",List.of(Map.of("client_change_id","change-child-1","kind","boundary_move","before",nextSteps,"after",changed)));
                assertEquals(201,post(http,json,base,"owner","/reviews/"+child+"/revisions",childAudit).statusCode());


                assertEquals(beforeRecords,db.queryForObject("SELECT count(*) FROM app_service.record",Integer.class));
                assertEquals(beforeScores,db.queryForObject("SELECT count(*) FROM app_service.score_event",Integer.class));
                var followStart=post(http,json,base,"owner",startPath,Map.of("client_review_id","followup-review-1","read_id",read3.toString(),"video_duration_s",10,"previous_review_id",detached));
                assertEquals(201,followStart.statusCode(),followStart.body());
                assertEquals(422,post(http,json,base,"owner",startPath,Map.of("client_review_id","followup-review-2","read_id",read3.toString(),"video_duration_s",10,"previous_review_id",review)).statusCode());
                String from=java.net.URLEncoder.encode(java.time.OffsetDateTime.now().minusDays(1).toString(),java.nio.charset.StandardCharsets.UTF_8);
                String until=java.net.URLEncoder.encode(java.time.OffsetDateTime.now().toString(),java.nio.charset.StandardCharsets.UTF_8);
                String metrics=base+"/admin/reviews/summary?from="+from+"&until="+until;
                var denied=http.send(HttpRequest.newBuilder(URI.create(metrics)).header("X-Owner-Id","other").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(403,denied.statusCode());
                var summary=http.send(HttpRequest.newBuilder(URI.create(metrics)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,summary.statusCode(),summary.body());
                var totals=json.readTree(summary.body()); assertEquals(2,totals.path("eligible_sessions").asInt());
                assertEquals(1,totals.path("eligible_owners").asInt()); assertEquals(2,totals.path("answered_sessions").asInt());
                assertEquals(3,totals.path("followup_review_sessions").asInt());
                assertTrue(totals.path("accepted_unchanged_sessions").isNull()); assertTrue(totals.path("cost").isNull());
                assertThrows(Exception.class,()->db.update("DELETE FROM app_service.step_revision WHERE record_id=? AND revision=1",rec));
                var deleted=http.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","owner").DELETE().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(204,deleted.statusCode(),deleted.body());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.review_session WHERE user_id=?",Integer.class,user));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id=?",Integer.class,other));
            }
        }
    }
    static HttpResponse<String> post(HttpClient h, JsonMapper j,String base,String owner,String path,Object body) throws Exception {
        return h.send(HttpRequest.newBuilder(URI.create(base+path)).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
}
