package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.sql.*;
import java.util.*;
import java.util.concurrent.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ReviewRevisionRaceIntegrationTest {
    @Test void concurrentDeletionWaitsAndCannotOrphanCommittedReview() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_race");String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_race";
            try(var app=ReviewRecoveryIntegrationTest.start(url)) {
                var db=app.getBean(JdbcTemplate.class);UUID user=UUID.randomUUID(),rec=UUID.randomUUID(),read=UUID.randomUUID(),session=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","경합시험");
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,?,?,'2026-11-11',10)",rec,user,"rec1","요리");
                ReviewEventIntegrityIntegrationTest.seedRead(db,read,user,"rec1");
                db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id) VALUES (?,1,'test',?::jsonb,0,?)",rec,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]",read);
                db.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source) VALUES (?,?,?,'race-session',?,'unknown')",session,user,rec,read);
                ExecutorService pool=Executors.newSingleThreadExecutor();
                try(Connection one=DriverManager.getConnection(url,"postgres","");Connection two=DriverManager.getConnection(url,"postgres","")) {
                    one.setAutoCommit(false);two.setAutoCommit(false);
                    try(PreparedStatement ins=one.prepareStatement("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,?,'accepted_unchanged','{\"revision\":1}'::jsonb)")) {ins.setObject(1,UUID.randomUUID());ins.setObject(2,session);ins.setString(3,"race-event");ins.executeUpdate();}
                    CountDownLatch started=new CountDownLatch(1);
                    var deletion=pool.submit(()->{started.countDown();try(var statement=two.prepareStatement("DELETE FROM app_service.step_revision WHERE record_id=? AND revision=1")){statement.setObject(1,rec);statement.executeUpdate();two.commit();return false;}catch(SQLException expected){return true;}});
                    assertTrue(started.await(2,TimeUnit.SECONDS));assertThrows(TimeoutException.class,()->deletion.get(200,TimeUnit.MILLISECONDS));
                    one.commit();assertTrue(deletion.get(5,TimeUnit.SECONDS),"delete must fail after the referencing event commits");two.rollback();
                } finally {pool.shutdownNow();}
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.step_revision WHERE record_id=?",Integer.class,rec));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.review_event WHERE session_id=?",Integer.class,session));
            }
        }
    }
}
