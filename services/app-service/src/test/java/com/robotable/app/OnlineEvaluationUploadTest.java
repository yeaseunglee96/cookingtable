package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.UUID;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class OnlineEvaluationUploadTest {
    @TempDir Path temp;

    @Test void bookedOnlineRecordRegistersRealUploadWithoutRewardCampaign() throws Exception {
        UUID upload=UUID.randomUUID();String sha="a".repeat(64);
        HttpServer request=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        request.createContext("/internal/v1/delivery/uploads/",exchange->{
            try(exchange) {
                if(!exchange.getRequestURI().getPath().endsWith(upload.toString())) { exchange.sendResponseHeaders(404,-1);return; }
                byte[] body=("{\"owner_id\":\"online-owner\",\"state\":\"finalized\",\"size_bytes\":1024,\"sha256\":\""+sha+"\"}").getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200,body.length);exchange.getResponseBody().write(body);
            }
        });request.start();
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE online_upload_fixture");
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0",
                "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/online_upload_fixture",
                "--spring.datasource.username=postgres","--spring.datasource.password=", "--app.auth.mode=dev-header",
                "--app.participation.enabled=true","--app.participation.campaign-id=ssafy-20261113-online",
                "--app.request-service-url=http://127.0.0.1:"+request.getAddress().getPort(),"--app.request-service-key=fixture-key",
                "--app.participation.media-root="+temp.resolve("archive"),"--app.participation.media-initial-delay-ms=3600000",
                "--app.video.sweep-initial-delay-ms=3600000")) {
                JdbcTemplate db=app.getBean(JdbcTemplate.class);
                UUID user=UUID.randomUUID(),record=UUID.randomUUID(),registration=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'online-owner','온라인합성')",user);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'another-owner','다른합성')",UUID.randomUUID());
                db.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('ssafy-20261113-online','v1',ARRAY['합성 동의'],true)");
                db.update("INSERT INTO app_service.participation_capacity(campaign_id,reserved_count) VALUES ('ssafy-20261113-online',1)");
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'ssafy-20261113-online',1)",registration,user);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'online-record','합성 요리',current_date,30)",record,user);
                String origin="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port");
                String base=origin+"/api/app/v1/records/online-record/video";
                var http=HttpClient.newHttpClient();String payload="{\"upload_id\":\""+upload+"\",\"purpose\":\"evaluation\",\"campaign_id\":\"ssafy-20261113-online\"}";
                java.util.function.Supplier<HttpResponse<String>> send=()->{try{return http.send(HttpRequest.newBuilder(URI.create(base)).header("X-Owner-Id","online-owner").header("Content-Type","application/json").PUT(HttpRequest.BodyPublishers.ofString(payload)).build(),HttpResponse.BodyHandlers.ofString());}catch(Exception e){throw new RuntimeException(e);}};
                var other=http.send(HttpRequest.newBuilder(URI.create(base)).header("X-Owner-Id","another-owner").header("Content-Type","application/json").PUT(HttpRequest.BodyPublishers.ofString(payload)).build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(404,other.statusCode());
                assertEquals(409,send.get().statusCode());
                db.update("INSERT INTO app_service.participation_pledge(id,registration_id,document_version,document_sha256,items,checked,client_event_id) VALUES (?,?, 'v1', ?,ARRAY['합성 동의'],ARRAY[true],?)",UUID.randomUUID(),registration,"0".repeat(64),UUID.randomUUID());
                assertEquals(409,send.get().statusCode());
                var linkRequest=HttpRequest.newBuilder(URI.create(origin+"/api/app/v1/participation/me/records")).header("X-Owner-Id","online-owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"record_id\":\""+record+"\"}")).build();
                assertEquals(201,http.send(linkRequest,HttpResponse.BodyHandlers.ofString()).statusCode());
                assertEquals(200,http.send(linkRequest,HttpResponse.BodyHandlers.ofString()).statusCode());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=?",Integer.class,record));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE record_id=?",Integer.class,record));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,record));
                assertEquals(200,send.get().statusCode());assertEquals(200,send.get().statusCode());
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE upload_id=? AND campaign_id='ssafy-20261113-online' AND purpose='evaluation'",Integer.class,upload));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=? AND state='pending'",Integer.class,upload));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.campaign WHERE id='ssafy-20261113-online'",Integer.class));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,record));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.bonus WHERE record_id=?",Integer.class,record));
            }
        } finally {request.stop(0);}
    }
}
