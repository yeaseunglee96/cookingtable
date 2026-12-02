package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ReviewUpgradeIntegrationTest {
    @Test void existingV20DatabaseMigratesWithoutDiscardingRows() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_upgrade");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_upgrade";
            Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("20").load().migrate();
            var ds=new org.springframework.jdbc.datasource.DriverManagerDataSource(url,"postgres","");var sql=new JdbcTemplate(ds);UUID user=UUID.randomUUID();
            sql.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"fixture-v20","기존시험");
            try(var app=ReviewRecoveryIntegrationTest.start(url)) {
                assertEquals(1,sql.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id=?",Integer.class,user));
                // S15P31E109-756 (QA): this pinned the last version to "42" and failed once V43~V44 were added. What it checks is that a
                // V20 database reaches the review migrations (V27~V36) and that nothing is left over, whatever comes after them.
                assertEquals(10,sql.queryForObject("SELECT count(*) FROM app_service.flyway_schema_history WHERE success AND version IN ('27','28','29','30','31','32','33','34','35','36')",Integer.class));
                assertEquals(0,Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").load().info().pending().length);
                assertEquals(1,sql.queryForObject("SELECT count(*) FROM information_schema.tables WHERE table_schema='app_service' AND table_name='review_video_claim'",Integer.class));
                assertEquals(1,sql.queryForObject("SELECT count(*) FROM information_schema.tables WHERE table_schema='app_service' AND table_name='usage_consent_event'",Integer.class));
                assertEquals(1,sql.queryForObject("SELECT count(*) FROM information_schema.tables WHERE table_schema='app_service' AND table_name='record_cover'",Integer.class));
            }
        }
    }
}
