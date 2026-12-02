package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class ReviewRecoveryIntegrationTest {
    @Test void concurrentRetryAndRestartKeepOneReview() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_recovery");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_recovery";
            UUID user=UUID.randomUUID(), read=UUID.randomUUID();var json=JsonMapper.builder().build();var http=HttpClient.newHttpClient(); String id;
            try(var app=start(url)) {
                var db=app.getBean(JdbcTemplate.class);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","복구시험");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var body=Map.of("client_review_id","retry-00001","read_id",read.toString(),"video_duration_s",10);
                var req=HttpRequest.newBuilder(URI.create(base+"/reads/"+read+"/reviews")).header("X-Owner-Id","owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build();
                var a=http.sendAsync(req,HttpResponse.BodyHandlers.ofString());var b=http.sendAsync(req,HttpResponse.BodyHandlers.ofString());
                var first=a.get();var second=b.get();assertEquals(Set.of(200,201),Set.of(first.statusCode(),second.statusCode()));
                id=json.readTree(first.body()).path("review_id").asString(); assertEquals(id,json.readTree(second.body()).path("review_id").asString());
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.review_session",Integer.class));
                // Simulate a lost response: a successful event is discarded by the client and resent unchanged.
                String eventBody=json.writeValueAsString(Map.of("client_event_id","event-00001","kind","accepted_unchanged","accepted_steps",List.of(Map.of("label","x","start_s",0,"end_s",10))));
                var event=HttpRequest.newBuilder(URI.create(base+"/reviews/"+id+"/events")).header("X-Owner-Id","owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(eventBody)).build();
                assertEquals(201,http.send(event,HttpResponse.BodyHandlers.discarding()).statusCode());
                assertEquals(200,http.send(event,HttpResponse.BodyHandlers.discarding()).statusCode());
            }
            try(var restarted=start(url)) {
                String base="http://127.0.0.1:"+restarted.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var result=http.send(HttpRequest.newBuilder(URI.create(base+"/reviews/"+id)).header("X-Owner-Id","owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(200,result.statusCode());assertEquals(1,json.readTree(result.body()).path("events").size());
                assertEquals(1,restarted.getBean(JdbcTemplate.class).queryForObject("SELECT count(*) FROM app_service.review_session",Integer.class));
            }
        }
    }
    static ConfigurableApplicationContext start(String url) {return new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url="+url,"--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header");}
}
