package com.robotable.service;

import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.boot.builder.SpringApplicationBuilder;
import java.nio.file.Files;

/** Explicit manual fixture harness: new private cluster + new database, no existing DB connection. */
public class LocalFixture {
    public static void main(String[] args) throws Exception {
        var root=Files.createTempDirectory("robotable-task209-manual-");
        var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1")
            .setServerConfig("fsync","on").setServerConfig("synchronous_commit","on").start();
        new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE task209_fixture");
        var app=new SpringApplicationBuilder(Application.class).profiles("local-fixture").run(
            "--server.port="+System.getProperty("fixture.port","8000"),
            "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/task209_fixture",
            "--spring.datasource.username=postgres","--spring.datasource.password=","--service.artifact-root="+root);
        Runtime.getRuntime().addShutdownHook(new Thread(()->{app.close();try{pg.close();}catch(Exception ignored){}}));
        System.out.println("LOCAL FIXTURE ONLY; worker disconnected; upload disabled; alice/bob/worker/ops fixture passwords documented in README.");
        // Keep embedded DB lifecycle attached to this explicit foreground harness.
        new java.util.concurrent.CountDownLatch(1).await();
    }
}
