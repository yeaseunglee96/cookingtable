package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** 유료 판독 없이 실제 PostgreSQL·HTTP로 두 평가 원본과 결과 연결을 검증한다. */
class RatingAxesIntegrationTest {
    final JsonMapper json=JsonMapper.builder().build();
    final HttpClient http=HttpClient.newHttpClient();
    static final List<Map<String,Object>> STEPS=List.of(Map.of("label","썰기","start_s",0,"end_s",10));
    String base;
    HttpResponse<String> call(String owner,String method,String path,Object body) throws Exception {
        return http.send(HttpRequest.newBuilder(URI.create(base+path)).header("X-Owner-Id",owner).header("Content-Type","application/json")
            .method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
    Map<String,Object> input(String id,UUID read) {
        return new HashMap<>(Map.of("client_rating_id",id,"rating_schema","segment_label_v1","segment_score",2,"label_score",5,
            "scale",5,"rated_at","2026-11-13T08:00:00+09:00","read_id",read.toString(),"rated_revision",1));
    }
    UUID reading(JdbcTemplate db,UUID user,String clientId) throws Exception {
        UUID read=UUID.randomUUID();
        db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at,build_id) VALUES (?,?,?,?,?,'medium','fixture-v1',?,10,1,3,'ok',now(),?)",
            read,user,clientId,"requested-fixture","actual-fixture","a".repeat(64),"b".repeat(16));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,'fixture-post-v1',?)",read,json.writeValueAsString(STEPS),ReadTrailApi.stepsSha(STEPS),clientId);
        return read;
    }
    @Test void twoScoresKeepTheirReadingAndRejectConflictingRetries() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE axes_test");
            try(var app=ReviewRecoveryIntegrationTest.start("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/axes_test")) {
                var db=app.getBean(JdbcTemplate.class);base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                assertEquals(201,call("owner","POST","/users",Map.of("nickname","별점시험")).statusCode());
                assertEquals(201,call("other","POST","/users",Map.of("nickname","다른사용자")).statusCode());
                assertEquals(200,call("owner","PUT","/records/r1",Map.of("dish","요리","recorded_on","2026-11-13","duration_s",10)).statusCode());
                UUID user=db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='owner'",UUID.class);
                UUID other=db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='other'",UUID.class);
                UUID read=reading(db,user,"r1"), different=reading(db,user,"r1"), foreign=reading(db,other,"r1");
                assertEquals(201,call("owner","POST","/records/r1/steps",Map.of("base_revision",0,"analyzer","ignored","steps",STEPS,"read_id",read.toString(),"confirm_mode","all")).statusCode());
                var body=input("dual-rating-0001",read);
                var first=call("owner","POST","/records/r1/ratings",body);assertEquals(201,first.statusCode(),first.body());
                var again=call("owner","POST","/records/r1/ratings",body);assertEquals(200,again.statusCode(),again.body());
                assertEquals(json.readTree(first.body()).path("rating_id"),json.readTree(again.body()).path("rating_id"));
                var saved=db.queryForMap("SELECT score,scale,segment_score,label_score,rating_schema,model,prompt_version,pipeline_version,read_id FROM app_service.result_rating WHERE client_rating_id='dual-rating-0001'");
                assertNull(saved.get("score"));assertEquals(2,((Number)saved.get("segment_score")).intValue());assertEquals(5,((Number)saved.get("label_score")).intValue());
                assertEquals("actual-fixture",saved.get("model"));assertEquals(read,saved.get("read_id"));
                assertEquals(200,call("owner","PUT","/records/r2",Map.of("dish","다른요리","recorded_on","2026-11-13","duration_s",10)).statusCode());
                var legacy=Map.of("client_rating_id","legacy-cross-001","score",2,"scale",2,"rated_at","2026-11-13T08:00:00+09:00","draft_steps",STEPS);
                assertEquals(201,call("owner","POST","/records/r1/ratings",legacy).statusCode());
                assertEquals(409,call("owner","POST","/records/r2/ratings",legacy).statusCode());
                var changed=new HashMap<>(body);changed.put("label_score",1);assertEquals(409,call("owner","POST","/records/r1/ratings",changed).statusCode());
                for(String axis:List.of("segment_score","label_score")) {
                    var missing=new HashMap<>(input("missing-"+axis,read));missing.remove(axis);assertEquals(422,call("owner","POST","/records/r1/ratings",missing).statusCode());
                    var outside=new HashMap<>(input("outside-"+axis,read));outside.put(axis,6);assertEquals(400,call("owner","POST","/records/r1/ratings",outside).statusCode());
                }
                var noRead=input("dual-no-read1",read);noRead.remove("read_id");assertEquals(422,call("owner","POST","/records/r1/ratings",noRead).statusCode());
                assertEquals(422,call("owner","POST","/records/r1/ratings",input("dual-other-read",different)).statusCode());
                assertEquals(422,call("owner","POST","/records/r1/ratings",input("dual-foreign-read",foreign)).statusCode());
                assertEquals(404,call("other","GET","/records/r1/ratings",null).statusCode());
                assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.result_rating",Integer.class));
                var mine=json.readTree(call("owner","GET","/records/r1/ratings",null).body()).get(0);
                assertEquals(2,mine.path("segment_score").asInt());assertEquals(5,mine.path("label_score").asInt());assertEquals("segment_label_v1",mine.path("rating_schema").asString());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.rating_export",Integer.class));
                assertEquals(200,call("owner","PUT","/records/r1/consent",Map.of("train",true)).statusCode());
                assertEquals(5,db.queryForObject("SELECT label_score FROM app_service.rating_export WHERE rating_schema='segment_label_v1'",Integer.class));
                assertEquals(200,call("owner","PUT","/records/r1/consent",Map.of("train",false)).statusCode());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.rating_export",Integer.class));
                // 기존 단일평가도 같은 경로에 원본 그대로 저장된다.
                assertEquals(201,call("owner","POST","/records/r1/ratings",Map.of("client_rating_id","legacy-rating-001","score",2,"scale",2,"rated_at","2026-11-13T08:01:00+09:00","read_id",read.toString())).statusCode());
                assertEquals("legacy_single_v1",db.queryForObject("SELECT rating_schema FROM app_service.result_rating WHERE client_rating_id='legacy-rating-001'",String.class));
                var summary=app.getBean(FeedbackExport.class).build(java.time.Instant.now());
                assertNotNull(summary); // 두축 score=NULL 행 때문에 기존 요약이 실패하지 않는다.
            }
        }
    }
    @Test void v34LegacyRowsSurviveTheUpgrade() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE axes_upgrade");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/axes_upgrade";
            Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("34").load().migrate();
            var db=new JdbcTemplate(new org.springframework.jdbc.datasource.DriverManagerDataSource(url,"postgres",""));
            UUID user=UUID.randomUUID(),rec=UUID.randomUUID(),rating=UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?, 'upgrade-owner', '이전평가')",user);
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'old-record','요리',current_date,10)",rec,user);
            db.update("INSERT INTO app_service.result_rating(id,user_id,record_id,client_rating_id,score,scale,rated_at,draft_steps,train_consent_at_rating) VALUES (?,?,?,'old-rating-001',2,2,now(),?::jsonb,false)",rating,user,rec,json.writeValueAsString(STEPS));
            Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate();
            var row=db.queryForMap("SELECT score,scale,rating_schema,segment_score,label_score FROM app_service.result_rating WHERE id=?",rating);
            assertEquals(2,((Number)row.get("score")).intValue());assertEquals(2,((Number)row.get("scale")).intValue());
            assertEquals("legacy_single_v1",row.get("rating_schema"));assertNull(row.get("segment_score"));assertNull(row.get("label_score"));
            assertThrows(Exception.class,()->db.update("UPDATE app_service.result_rating SET score=1 WHERE id=?",rating));
        }
    }
}
