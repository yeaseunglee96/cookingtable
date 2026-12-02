package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ReviewMigrationConflictTest {
    @Test void duplicateInitialSessionsStopUpgradeWithoutDeletingHistory() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE duplicate_upgrade");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/duplicate_upgrade";
            Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("29").load().migrate();
            var ds=new org.springframework.jdbc.datasource.DriverManagerDataSource(url,"postgres","");var db=new JdbcTemplate(ds);UUID user=UUID.randomUUID(),read=UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"fixture","중복시험");
            db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
            db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
            db.update("INSERT INTO app_service.review_session(id,user_id,client_review_id,read_id,video_identity_source) VALUES (?,?,'duplicate-1',?,'unknown'),(?,?,'duplicate-2',?,'unknown')",UUID.randomUUID(),user,read,UUID.randomUUID(),user,read);
            assertThrows(Exception.class,()->Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().migrate());
            assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.review_session",Integer.class));
            assertEquals(0,db.queryForObject("SELECT count(*) FROM pg_indexes WHERE schemaname='app_service' AND indexname='review_one_initial_per_user_read'",Integer.class));
        }
    }
}
