package com.robotable.app;

import java.util.UUID;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

/** Disposable loopback fixture; no real account, OAuth, pledge, or production database. */
public class LocalParticipationRun {
  public static void main(String[] args) throws Exception {
    var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
    new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE participation_ui_fixture");
    Runtime.getRuntime().addShutdownHook(new Thread(()->{try{pg.close();}catch(Exception ignored){}}));
    var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1", "--server.port=19312", "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/participation_ui_fixture", "--spring.datasource.username=postgres", "--spring.datasource.password=", "--app.auth.mode=dev-header", "--app.participation.enabled=true", "--app.participation.campaign-id=fixture-campaign", "--app.cors-origins=http://127.0.0.1:19311");
    var db=app.getBean(JdbcTemplate.class);
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",UUID.randomUUID(),"participation-fixture","합성 계정");
    db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",UUID.randomUUID(),"participation-fixture-b","합성 계정 B");
    db.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('fixture-campaign','fixture-v1',?::text[],true)",(Object)new String[]{"합성 시험: 영상 안내 확인", "합성 시험: 보관 안내 확인", "합성 시험: 제출 조건 확인"});
    System.out.println("PARTICIPATION_FIXTURE_READY api=19312 postgres="+pg.getPort());
  }
}
