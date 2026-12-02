package com.robotable.app;

import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Disposable loopback fixture. No model calls, no real users or production database. */
public class LocalReviewRun {
    public static void main(String[] args) throws Exception {
        var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_ui_fixture");
        Runtime.getRuntime().addShutdownHook(new Thread(()->{try{pg.close();}catch(Exception ignored){}}));
        var ctx=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=18975",
            "--app.participation.enabled=true","--app.participation.campaign-id=fixture-campaign",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_ui_fixture",
            "--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=dev-header",
            "--app.cors-origins=http://127.0.0.1:18974,http://localhost:18974");
        var db=ctx.getBean(JdbcTemplate.class); UUID user=UUID.fromString("00000000-0000-4000-8000-000000000574"), read=UUID.fromString("00000000-0000-4000-8000-000000000573");
        var steps=List.of(Map.<String,Object>of("label","재료 손질","start_s",0,"end_s",5),Map.<String,Object>of("label","볶기","start_s",5,"end_s",10));
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"review-fixture","검수시험");
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",UUID.fromString("00000000-0000-4000-8000-000000000575"),"review-other","다른시험자");
        for(int suffix=573;suffix<=586;suffix++) {
            if(suffix==583) continue;
            UUID fixtureRead=UUID.fromString("00000000-0000-4000-8000-000000000"+suffix);
            db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,2,3,'ok',now())",fixtureRead,user,"review-fixture-record","fixture-only","medium","fixture","a".repeat(64));
            var draft=suffix==582 ? List.of(Map.<String,Object>of("label","양파 손질","start_s",0,"end_s",4),Map.<String,Object>of("label","천천히 볶기","start_s",4,"end_s",10)) : steps;
            db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",fixtureRead,JsonMapper.builder().build().writeValueAsString(draft),ReadTrailApi.stepsSha(draft),"fixture","review-fixture-record");
        }
        UUID sample=UUID.fromString("00000000-0000-4000-8000-000000000583");
        var sampleSteps=List.of(Map.<String,Object>of("label","기름 데우기","start_s",0,"end_s",35),Map.<String,Object>of("label","양파 볶기","start_s",35,"end_s",50.2),Map.<String,Object>of("label","양파·마늘 볶기","start_s",50.2,"end_s",79.1),Map.<String,Object>of("label","그대로 익히기","start_s",79.1,"end_s",127),Map.<String,Object>of("label","소고기·채소 볶기","start_s",127,"end_s",238.954),Map.<String,Object>of("label","그대로 익히기","start_s",239,"end_s",258.3));
        db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,259,22,12,'ok',now())",sample,user,"review-sample-fixture","fixture-only","medium","fixture","a".repeat(64));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",sample,JsonMapper.builder().build().writeValueAsString(sampleSteps),ReadTrailApi.stepsSha(sampleSteps),"fixture","review-sample-fixture");
        UUID source=UUID.fromString("00000000-0000-4000-8000-000000000581"), result=UUID.fromString("00000000-0000-4000-8000-000000000582"), review=UUID.fromString("00000000-0000-4000-8000-000000000583");
        UUID problem=UUID.fromString("00000000-0000-4000-8000-000000000584"), request=UUID.fromString("00000000-0000-4000-8000-000000000585"), finished=UUID.fromString("00000000-0000-4000-8000-000000000586");
        db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,video_duration_s) VALUES (?,?,'fixture-followup',?,'unknown',10)",review,user,source);
        db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'fixture-problem','dissatisfied',?::jsonb)",problem,review,"{\"comment\":\"fixture: 단계가 달라요\"}");
        db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'fixture-request','relabel_requested',?::jsonb)",request,review,"{\"reference_event_id\":\""+problem+"\"}");
        db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,'fixture-result','relabel_result',?::jsonb)",finished,review,"{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+result+"\",\"video_match\":\"unverified\"}");
        UUID fixtureRecord=UUID.fromString("00000000-0000-4000-8000-000000000570");
        db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'review-fixture-record','합성 요리',current_date,10)",fixtureRecord,user);
        db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id,confirm_mode) VALUES (?,1,'fixture-only',?::jsonb,0,?,'all')",fixtureRecord,JsonMapper.builder().build().writeValueAsString(steps),read);
        db.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)new String[]{"합성 시험 항목 1 — 실제 모집 문서 아님","합성 시험 항목 2 — 실제 개인정보 동의 아님","합성 시험 항목 3 — 유료 호출 없음"});
        System.out.println("REVIEW_FIXTURE_READY port=18975 owner=review-fixture read=00000000-0000-4000-8000-000000000573 postgres_port="+pg.getPort());
    }
}
