package com.robotable.app;

import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

/** Disposable local UI consent fixture, not a public server or real account. */
public class LocalUsageConsentRun {
    public static void main(String[] args) throws Exception {
        var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE consent_ui_fixture");
        Runtime.getRuntime().addShutdownHook(new Thread(()->{try{pg.close();}catch(Exception ignored){}}));
        var ctx=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=18978",
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/consent_ui_fixture",
            "--spring.datasource.username=postgres","--spring.datasource.password=","--app.auth.mode=dev-header",
            "--app.cors-origins=http://127.0.0.1:18974,http://localhost:18974");
        var db=ctx.getBean(JdbcTemplate.class);
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",UUID.fromString("00000000-0000-4000-8000-000000000574"),"review-fixture","검수시험",UUID.fromString("00000000-0000-4000-8000-000000000575"),"review-other","다른시험자");
        UUID oldGrant=UUID.fromString("00000000-0000-4000-8000-000000000576"),oldWithdraw=UUID.fromString("00000000-0000-4000-8000-000000000577");
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",oldGrant,"consent-old-grant","옛동의시험",oldWithdraw,"consent-old-withdraw","옛철회시험");
        db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text,presented_policy_version) VALUES (?,?,'testimonial_use',1,'granted','fixture-old-grant','old-policy','fixture old text','old-policy'),(?,?,'testimonial_use',1,'withdrawn','fixture-old-withdraw','old-policy','fixture old text','old-policy')",UUID.randomUUID(),oldGrant,UUID.randomUUID(),oldWithdraw);
        System.out.println("CONSENT_FIXTURE_READY port=18978 postgres_port="+pg.getPort());
    }
}
