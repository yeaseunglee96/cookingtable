package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class UsageConsentIntegrationTest {
    @Test void choicesAreIndependentIdempotentAndWithdrawalIsNeverBlockedByStaleText() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE usage_consent_test");
            try(var app=ReviewRecoveryIntegrationTest.start("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/usage_consent_test")) {
                var db=app.getBean(JdbcTemplate.class);var json=JsonMapper.builder().build();var h=HttpClient.newHttpClient();
                String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                UUID user=UUID.randomUUID(),other=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?),(?,?,?)",user,"owner","동의시험",other,"other","다른시험");
                var before=get(h,base+"/me/usage-consents","owner");assertEquals(200,before.statusCode());
                var data=json.readTree(before.body());assertEquals("unanswered",data.path("purposes").get(0).path("state").asString());
                assertEquals("unanswered",data.path("purposes").get(1).path("state").asString());assertTrue(before.headers().firstValue("Cache-Control").orElse("").contains("no-store"));
                String path=base+"/me/usage-consents/testimonial_use";
                var stale=Map.of("client_event_id","consent-0001","state","granted","policy_version","old");
                assertEquals(409,post(h,json,path,"owner",stale).statusCode());
                var granted=Map.of("client_event_id","consent-0001","state","granted","policy_version",UsageConsentApi.VERSION);
                var req=request(json,path,"owner",granted);var first=h.sendAsync(req,HttpResponse.BodyHandlers.ofString());var second=h.sendAsync(req,HttpResponse.BodyHandlers.ofString());
                assertEquals(Set.of(200,201),Set.of(first.get().statusCode(),second.get().statusCode()));
                assertEquals(409,post(h,json,path,"owner",Map.of("client_event_id","consent-0001","state","withdrawn")).statusCode());
                assertEquals(201,post(h,json,path,"owner",Map.of("client_event_id","consent-0002","state","withdrawn","policy_version","old")).statusCode());
                assertEquals(200,post(h,json,path,"owner",Map.of("client_event_id","consent-0002","state","withdrawn","policy_version","old")).statusCode());
                var now=json.readTree(get(h,base+"/me/usage-consents","owner").body());assertEquals("withdrawn",now.path("purposes").get(0).path("state").asString());
                assertEquals("unanswered",now.path("purposes").get(1).path("state").asString());
                assertEquals("unanswered",json.readTree(get(h,base+"/me/usage-consents","other").body()).path("purposes").get(0).path("state").asString());
                UUID historicallyWithdrawn=UUID.randomUUID();db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",historicallyWithdrawn,"old-withdrawn","과거철회시험");
                db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text,presented_policy_version) VALUES (?,?,'testimonial_use',1,'withdrawn','old-withdraw-event','old-policy','old text','old-policy')",UUID.randomUUID(),historicallyWithdrawn);
                assertEquals("withdrawn",json.readTree(get(h,base+"/me/usage-consents","old-withdrawn").body()).path("purposes").get(0).path("state").asString());
                for(String purpose:List.of("testimonial_use","video_use"))
                    db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text,presented_policy_version) VALUES (?,?,?,1,'granted',?,'old-policy','old text','old-policy')",UUID.randomUUID(),other,purpose,"old-"+purpose);
                var old=json.readTree(get(h,base+"/me/usage-consents","other").body());
                for(var item:old.path("purposes")) {assertEquals("reconfirmation_required",item.path("state").asString());assertEquals("old-policy",item.path("last_event").path("policy_version").asString());}
                assertEquals(200,post(h,json,base+"/me/usage-consents/testimonial_use","other",Map.of("client_event_id","old-testimonial_use","state","granted","policy_version","old-policy")).statusCode());
                assertEquals("reconfirmation_required",json.readTree(get(h,base+"/me/usage-consents","other").body()).path("purposes").get(0).path("state").asString());
                assertEquals(201,post(h,json,base+"/me/usage-consents/testimonial_use","other",Map.of("client_event_id","renewal-0001","state","granted","policy_version",UsageConsentApi.VERSION)).statusCode());
                assertEquals(201,post(h,json,base+"/me/usage-consents/video_use","other",Map.of("client_event_id","withdraw-old1","state","withdrawn","policy_version","old-policy")).statusCode());
                var renewed=json.readTree(get(h,base+"/me/usage-consents","other").body());assertEquals("granted",renewed.path("purposes").get(0).path("state").asString());assertEquals("withdrawn",renewed.path("purposes").get(1).path("state").asString());
                assertEquals(4,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event WHERE user_id=?",Integer.class,other));
                assertEquals(2,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event WHERE user_id=?",Integer.class,user));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.score_event",Integer.class));
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.consent_event",Integer.class));
                assertThrows(Exception.class,()->db.update("UPDATE app_service.usage_consent_event SET decision='granted'"));
                var deleted=h.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","owner").DELETE().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(204,deleted.statusCode());assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event WHERE user_id=?",Integer.class,user));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id=?",Integer.class,other));
                assertEquals(201,post(h,json,base+"/me/usage-consents/video_use","other",Map.of("client_event_id","other-consent1","state","granted","policy_version",UsageConsentApi.VERSION)).statusCode());
                db.update("INSERT INTO reward.ledger(user_id,bucket,delta,kind,dedupe_key,created_by) VALUES (?,'available',1,'adjust','fixture-adjust','admin:fixture')",other);
                var retained=h.send(HttpRequest.newBuilder(URI.create(base+"/me")).header("X-Owner-Id","other").DELETE().build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(204,retained.statusCode());
                assertEquals(0,db.queryForObject("SELECT count(*) FROM app_service.usage_consent_event WHERE user_id=?",Integer.class,other));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM app_service.app_user WHERE id=? AND owner_id LIKE 'deleted:%'",Integer.class,other));
                assertEquals(1,db.queryForObject("SELECT count(*) FROM reward.ledger WHERE user_id=?",Integer.class,other));
            }
        }
    }
    static HttpRequest request(JsonMapper j,String url,String owner,Object body){return HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(body))).build();}
    static HttpResponse<String> post(HttpClient h,JsonMapper j,String url,String owner,Object body) throws Exception{return h.send(request(j,url,owner,body),HttpResponse.BodyHandlers.ofString());}
    static HttpResponse<String> get(HttpClient h,String url,String owner) throws Exception{return h.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).GET().build(),HttpResponse.BodyHandlers.ofString());}
}
