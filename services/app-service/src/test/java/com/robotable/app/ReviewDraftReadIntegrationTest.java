package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ReviewDraftReadIntegrationTest {
    @Test void onlyOwnerCanRetrieveDraft() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_draft_read");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_draft_read";
            try(var app=ReviewRecoveryIntegrationTest.start(url)) {
                var db=app.getBean(JdbcTemplate.class);var j=JsonMapper.builder().build();var h=HttpClient.newHttpClient();UUID user=UUID.randomUUID(),other=UUID.randomUUID(),read=UUID.randomUUID();
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",user,"owner","주인",other,"other","타인");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                String urlGet="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1/reads/"+read+"/draft";
                var good=h.send(HttpRequest.newBuilder(URI.create(urlGet)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,good.statusCode());assertEquals("x",j.readTree(good.body()).path("steps").get(0).path("label").asString());
                assertEquals(404,h.send(HttpRequest.newBuilder(URI.create(urlGet)).header("X-Owner-Id","other").GET().build(),HttpResponse.BodyHandlers.ofString()).statusCode());
                assertEquals(401,h.send(HttpRequest.newBuilder(URI.create(urlGet)).GET().build(),HttpResponse.BodyHandlers.ofString()).statusCode());
            }
        }
    }
}
