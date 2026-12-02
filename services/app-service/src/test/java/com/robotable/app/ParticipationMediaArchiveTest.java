package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;

class ParticipationMediaArchiveTest {
    @TempDir Path temp;

    static String sha(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }
    static void answer(HttpExchange e,int status,byte[] body) throws IOException {
        try(e) { e.sendResponseHeaders(status,body.length);e.getResponseBody().write(body); }
    }

    @Test void selectedCampaignKeepsVerifiedOriginalAfterAccountDeletionAndRetriesBadCopy() throws Exception {
        byte[] original=new byte[16384];new java.util.Random(43).nextBytes(original);
        UUID upload=UUID.randomUUID(), otherUpload=UUID.randomUUID();
        String hash=sha(original);
        AtomicBoolean bad=new AtomicBoolean(true),purged=new AtomicBoolean(false),otherPurged=new AtomicBoolean(false);
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/internal/v1/delivery/uploads/",e->{
            String tail=e.getRequestURI().getPath().replace("/internal/v1/delivery/uploads/","");
            UUID id=UUID.fromString(tail.replace("/content",""));
            if(e.getRequestMethod().equals("DELETE")) {
                if(id.equals(upload)) purged.set(true); else otherPurged.set(true);
                answer(e,200,"{\"purged\":true}".getBytes());return;
            }
            if(tail.endsWith("/content")) {
                if(purged.get()) {e.sendResponseHeaders(410,-1);e.close();return;}
                byte[] bytes=original.clone();if(bad.get() && id.equals(upload)) bytes[0]^=1;
                answer(e,200,bytes);return;
            }
            String body="{\"owner_id\":\"fixture\",\"state\":\"finalized\",\"size_bytes\":"+original.length+",\"sha256\":\""+hash+"\"}";
            answer(e,200,body.getBytes());
        });
        server.start();
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE archive_fixture");
            try(var app=new SpringApplicationBuilder(Application.class).run("--server.port=0",
                "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/archive_fixture",
                "--spring.datasource.username=postgres","--spring.datasource.password=",
                "--app.request-service-url=http://127.0.0.1:"+server.getAddress().getPort(),"--app.request-service-key=fixture-key",
                "--app.participation.media-root="+temp.resolve("research"),
                "--app.participation.media-initial-delay-ms=3600000","--app.video.sweep-initial-delay-ms=3600000")) {
                JdbcTemplate db=app.getBean(JdbcTemplate.class);
                ParticipationMediaArchive archive=app.getBean(ParticipationMediaArchive.class);
                VideoRetention retention=app.getBean(VideoRetention.class);
                UUID user=UUID.randomUUID(),record=UUID.randomUUID(),registration=UUID.randomUUID(),otherRecord=UUID.randomUUID(),otherRegistration=UUID.randomUUID();
                UUID lateUser=UUID.randomUUID(),lateRecord=UUID.randomUUID(),lateRegistration=UUID.randomUUID(),lateUpload=UUID.randomUUID();
                for(String campaign:new String[]{"ssafy-20261113-online","some-other-campaign"})
                    db.update("INSERT INTO reward.campaign(id,rules_version,base_points,budget,starts_at,ends_at,consent_basis) VALUES (?,'fixture-v1',1,100,clock_timestamp()-interval '1 day',clock_timestamp()+interval '1 day','recruitment_only')",campaign);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'fixture','합성참여자')",user);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'late-fixture','늦은영상')",lateUser);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'r1','합성 요리',current_date,30)",record,user);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'r2','합성 요리',current_date,30)",otherRecord,user);
                db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'r3','합성 요리',current_date,30)",lateRecord,lateUser);
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'ssafy-20261113-online',1)",registration,user);
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'some-other-campaign',1)",otherRegistration,user);
                db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,'ssafy-20261113-online',1)",lateRegistration,lateUser);
                db.update("INSERT INTO app_service.participation_record(registration_id,record_id) VALUES (?,?)",lateRegistration,lateRecord);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at,purpose,campaign_id) VALUES (?,?,?,?,clock_timestamp(),'evaluation','ssafy-20261113-online')",upload,record,original.length,hash);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at,purpose,campaign_id) VALUES (?,?,?,?,clock_timestamp(),'evaluation','some-other-campaign')",otherUpload,otherRecord,original.length,hash);
                db.update("INSERT INTO app_service.participation_record(registration_id,record_id) VALUES (?,?)",registration,record);
                db.update("INSERT INTO app_service.participation_record(registration_id,record_id) VALUES (?,?)",otherRegistration,otherRecord);
                db.update("INSERT INTO app_service.record_video(upload_id,record_id,size_bytes,sha256,finalized_at,purpose,campaign_id) VALUES (?,?,?,?,clock_timestamp(),'evaluation','ssafy-20261113-online')",lateUpload,lateRecord,original.length,hash);
                assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive",Integer.class));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=?",Integer.class,lateUpload));
                db.update("DELETE FROM app_service.participation_registration WHERE id=?",registration);
                db.update("DELETE FROM app_service.record WHERE id=?",record);
                retention.sweep();assertFalse(purged.get());
                assertEquals(1,archive.sweep());assertEquals("pending",db.queryForObject("SELECT state FROM app_service.participation_media_archive WHERE upload_id=?",String.class,upload));
                assertFalse(Files.exists(temp.resolve("research").resolve(upload+".mp4")));
                bad.set(false);assertEquals(1,archive.sweep());
                Path saved=temp.resolve("research").resolve(upload+".mp4");
                assertArrayEquals(original,Files.readAllBytes(saved));
                assertEquals(hash,sha(Files.readAllBytes(saved)));
                retention.sweep();assertTrue(purged.get());assertArrayEquals(original,Files.readAllBytes(saved));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=? AND state='pending'",Integer.class,upload));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.participation_media_archive WHERE upload_id=?",Integer.class,otherUpload));
            }
        } finally { server.stop(0); }
    }
}
