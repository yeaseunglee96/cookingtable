package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ReviewEventIntegrityIntegrationTest {
    @Test void databaseRejectsCrossSessionOrCrossOwnerAndDeletionCascades() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_event_integrity");String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_event_integrity";
            try(var app=ReviewRecoveryIntegrationTest.start(url)) {
                var db=app.getBean(JdbcTemplate.class);UUID owner=UUID.randomUUID(),other=UUID.randomUUID(),a=UUID.randomUUID(),b=UUID.randomUUID(),foreign=UUID.randomUUID(),session=UUID.randomUUID(),otherSession=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",owner,"owner","소유자",other,"other","다른사람");
                seedRead(db,a,owner,"r1");seedRead(db,b,owner,"r1");seedRead(db,foreign,other,"r1");
                db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source) VALUES (?,?,'session-own',?,'unknown'),(?,?,'session-other',?,'unknown')",session,owner,a,otherSession,other,foreign);
                assertThrows(Exception.class,()->db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source) VALUES (?,?,'foreign-owner',?,'unknown')",UUID.randomUUID(),owner,foreign));
                assertThrows(Exception.class,()->db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source,previous_review_id) VALUES (?,?,'early-follow',?,'unknown',?)",UUID.randomUUID(),owner,a,session));
                UUID malformed=UUID.randomUUID(); db.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps) VALUES (?,?,'malformed-1','[{}]'::jsonb)",malformed,session);
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"bad-correct","corrected","{\"review_revision_id\":\""+malformed+"\"}"));
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"bad-revision","accepted_unchanged","{\"revision\":999}"));
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"empty-accept","accepted_unchanged","{}"));
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"wrong-accept","accepted_unchanged","{\"accepted_steps\":[{\"label\":\"wrong\",\"start_s\":0,\"end_s\":10}]}"));
                UUID problem=UUID.randomUUID(),request=UUID.randomUUID(),result=UUID.randomUUID();
                insert(db,problem,session,"problem-1","dissatisfied","{}");
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),otherSession,"wrong-session","relabel_requested","{\"reference_event_id\":\""+problem+"\"}"));
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"wrong-kind","relabel_result","{\"reference_event_id\":\""+problem+"\",\"result_read_id\":\""+b+"\",\"video_match\":\"unverified\"}"));
                insert(db,request,session,"request-1","relabel_requested","{\"reference_event_id\":\""+problem+"\"}");
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"foreign-read","relabel_result","{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+foreign+"\",\"video_match\":\"unverified\"}"));
                insert(db,result,session,"result-1","relabel_result","{\"reference_event_id\":\""+request+"\",\"result_read_id\":\""+b+"\",\"video_match\":\"unverified\"}");
                UUID retryProblem=UUID.randomUUID();
                insert(db,retryProblem,session,"retry-problem","dissatisfied","{\"reference_event_id\":\""+result+"\"}");
                insert(db,UUID.randomUUID(),session,"retry-request","relabel_requested","{\"reference_event_id\":\""+retryProblem+"\"}");
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),otherSession,"retry-other","dissatisfied","{\"reference_event_id\":\""+result+"\"}"));
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"retry-kind","dissatisfied","{\"reference_event_id\":\""+request+"\"}"));
                insert(db,UUID.randomUUID(),session,"follow-1","followup_satisfaction","{\"reference_event_id\":\""+result+"\",\"satisfaction\":\"satisfied\"}");
                assertThrows(Exception.class,()->insert(db,UUID.randomUUID(),session,"follow-2","followup_satisfaction","{\"reference_event_id\":\""+result+"\",\"satisfaction\":\"dissatisfied\"}"));
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/me";
                var deleted=HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(base)).header("X-Owner-Id","owner").DELETE().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(204,deleted.statusCode(),deleted.body());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.review_event WHERE session_id=?",Integer.class,session));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id=?",Integer.class,other));
            }
        }
    }
    @Test void invalidHistoricalLinkStopsMigrationWithoutDeletingEvent() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE invalid_history");String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/invalid_history";
            org.flywaydb.core.Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("31").load().migrate();
            var db=new JdbcTemplate(new org.springframework.jdbc.datasource.DriverManagerDataSource(url,"postgres",""));UUID user=UUID.randomUUID(),read=UUID.randomUUID(),session=UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"fixture","과거시험");seedRead(db,read,user,"r1");
            db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source) VALUES (?,?,'history-1',?,'unknown')",session,user,read);
            insert(db,UUID.randomUUID(),session,"bad-request","relabel_requested","{\"reference_event_id\":\""+UUID.randomUUID()+"\"}");
            assertThrows(Exception.class,()->org.flywaydb.core.Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate());
            assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
            assertEquals(0,db.queryForObject("SELECT count(*) FROM information_schema.columns WHERE table_schema='app_service' AND table_name='review_event' AND column_name='reference_event_id'",Integer.class));
        }
    }
    @Test void validHistoricalRecordRevisionIsBackfilledWithoutChangingPayload() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE valid_history");String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/valid_history";
            org.flywaydb.core.Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("31").load().migrate();
            var db=new JdbcTemplate(new org.springframework.jdbc.datasource.DriverManagerDataSource(url,"postgres",""));UUID user=UUID.randomUUID(),rec=UUID.randomUUID(),read=UUID.randomUUID(),session=UUID.randomUUID(),event=UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"fixture","정상기록");
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-11',10)",rec,user,"r1","요리");seedRead(db,read,user,"r1");
            db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id) VALUES (?,1,'test',?::jsonb,0,?)",rec,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]",read);
            db.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source) VALUES (?,?,?,'history-ok',?,'unknown')",session,user,rec,read);
            insert(db,event,session,"history-event","accepted_unchanged","{\"revision\":1}");
            org.flywaydb.core.Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate();
            var row=db.queryForMap("SELECT payload::text AS payload,linked_record_id,linked_read_id,linked_record_revision FROM app_service.review_event WHERE id=?",event);
            assertEquals("{\"revision\": 1}",row.get("payload"));assertEquals(rec,row.get("linked_record_id"));assertEquals(read,row.get("linked_read_id"));assertEquals(1,row.get("linked_record_revision"));
            assertThrows(Exception.class,()->db.update("DELETE FROM app_service.step_revision WHERE record_id=? AND revision=1",rec));
        }
    }
    static void seedRead(JdbcTemplate db,UUID read,UUID user,String client) {
        db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,?,10,1,3,'ok',now())",read,user,client,"fixture","medium","v1","a".repeat(64));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1",client);
    }
    static void insert(JdbcTemplate db,UUID id,UUID session,String client,String kind,String payload) {db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,?,?,?::jsonb)",id,session,client,kind,payload);}
}
