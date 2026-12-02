package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Base64;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class ParticipationLinkGuardTest {
    @Test void explicitChoicePrecedesUploadWithoutCountingACompletedVideo() throws Exception {
        UUID upload=UUID.randomUUID(),oldUpload=UUID.randomUUID(); String sha="a".repeat(64);
        var sourceState=new AtomicReference<>("receiving"); var sourceOwner=new AtomicReference<>("fixture-other");
        var source=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        source.createContext("/internal/v1/delivery/uploads/",exchange -> {
            boolean found=exchange.getRequestURI().getPath().endsWith("/"+upload);
            byte[] body=found?("{\"owner_id\":\""+sourceOwner.get()+"\",\"state\":\""+sourceState.get()+"\",\"size_bytes\":42,\"sha256\":\""+sha+"\"}").getBytes(StandardCharsets.UTF_8):new byte[0];
            exchange.sendResponseHeaders(found?200:404,body.length);try(var out=exchange.getResponseBody()){out.write(body);}
        });
        source.start();
        var keyFile=Files.createTempFile("participation-link-", ".key");
        byte[] key=new byte[32];new java.security.SecureRandom().nextBytes(key);Files.writeString(keyFile,Base64.getEncoder().encodeToString(key));
        try (var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE participation_link_fixture");
            try (var app=new SpringApplicationBuilder(Application.class).run(
                    "--server.address=127.0.0.1","--server.port=0",
                    "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/participation_link_fixture",
                    "--spring.datasource.username=postgres","--spring.datasource.password=",
                    "--app.auth.mode=dev-header",
                    "--app.participation.enabled=true","--app.participation.campaign-id=ssafy-20261113-online",
                    "--app.participation.contact-key-file="+keyFile,
                    "--app.request-service-url=http://127.0.0.1:"+source.getAddress().getPort(),"--app.request-service-key=fixture-key")) {
                var db=app.getBean(JdbcTemplate.class);UUID user=UUID.randomUUID(),registration=UUID.randomUUID(),record=UUID.randomUUID();
                db.update("INSERT INTO app_service.participation_document(campaign_id,version,items,active) VALUES ('ssafy-20261113-online','v1',ARRAY['합성 항목'],true)");
                db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis,evaluation_expires_at) VALUES ('ssafy-20261113-online','v1',1,100,now()-interval '1 day',now()+interval '1 day','recruitment_only',now()+interval '2 days')");
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'fixture-owner','합성 사용자')",user);
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'ssafy-20261113-online',1)",registration,user);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'fixture-record','합성 요리',current_date,30)",record,user);
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/participation/me";
                var http=HttpClient.newHttpClient();var request=HttpRequest.newBuilder(URI.create(base+"/records")).header("X-Owner-Id","fixture-owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{\"record_id\":\""+record+"\"}")).build();
                assertEquals(201,http.send(request,HttpResponse.BodyHandlers.ofString()).statusCode(),"a chosen record reserves one planned slot before upload");
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_record WHERE registration_id=?",Integer.class,registration));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.record_video WHERE record_id=?",Integer.class,record));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE record_id=?",Integer.class,record));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM reward.submission WHERE record_id=?",Integer.class,record));
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id,superseded_at,purged_at,purge_reason) VALUES (?,?,42,?,'evaluation','ssafy-20261113-online',clock_timestamp(),clock_timestamp(),'superseded')",oldUpload,record,sha);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,purpose,campaign_id) VALUES (?,?,42,?,'evaluation','ssafy-20261113-online')",upload,record,sha);
                assertTrue(http.send(HttpRequest.newBuilder(URI.create(base)).header("X-Owner-Id","fixture-owner").GET().build(),HttpResponse.BodyHandlers.ofString()).body().contains(record.toString()),"the upload started before finalization must remain selectable");
                assertEquals(200,http.send(request,HttpResponse.BodyHandlers.ofString()).statusCode(),"the explicit choice is repeatable during upload");
                sourceState.set("finalized");
                assertEquals(200,http.send(request,HttpResponse.BodyHandlers.ofString()).statusCode(),"choice status does not certify another owner's source");
                sourceOwner.set("fixture-owner");
                assertEquals(200,http.send(request,HttpResponse.BodyHandlers.ofString()).statusCode());
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_record WHERE registration_id=?",Integer.class,registration));
                assertNull(db.queryForObject("SELECT finalized_at FROM app_service.record_video WHERE upload_id=?",java.sql.Timestamp.class,upload));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=?",Integer.class,oldUpload),"a superseded original must not be archived or block linking");
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=?",Integer.class,upload),"the chosen current original must enter the archive queue");
            }
        } finally { source.stop(0); Files.deleteIfExists(keyFile); }
    }
}
