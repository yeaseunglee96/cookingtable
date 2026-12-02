package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.*;
import java.util.*;
import java.util.concurrent.*;

/** Real isolated PostgreSQL/HTTP; synthetic labels from the existing explicit test fixture only. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS) @TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class GrantRevocationIntegrationTest {
    final CustomerDraftIntegrationTest c=new CustomerDraftIntegrationTest();
    @BeforeAll void start() throws Exception {c.start();}
    @AfterAll void close() throws Exception {c.close();}
    String grantPath(){return "/api/v1/requests/"+c.alice+"/contextual-draft-authorizations";}
    ServiceIntegrationTest.Reply revoke(String who,String key) throws Exception {return c.h.http(who,"POST",grantPath()+"/revoke",Map.of(),"Idempotency-Key",key);}
    UUID grant(String key) throws Exception {var r=c.h.http("alice","POST",grantPath(),c.grantBody(),"Idempotency-Key",key);assertEquals(200,r.code(),String.valueOf(r.body()));return UUID.fromString(r.body().get("authorization_id").asText());}
    @Test @Order(1) void ownerOnlyRevokeAllAuditAndStableReplay() throws Exception {
        for(int i=0;i<3;i++)c.grant=grant("grant-"+i);
        assertEquals(404,revoke("bob","cross-owner").code());for(String who:List.of("researcher","worker","ops"))assertEquals(403,revoke(who,"wrong-role").code());assertEquals(401,revoke(null,"unauthenticated").code());
        var r=revoke("alice","revoke-1");assertEquals(200,r.code());assertEquals(3,r.body().get("revoked_authorization_count").asInt());assertFalse(r.body().get("existing_publication_affected").asBoolean());assertEquals("future-publications-only",r.body().get("scope").asText());
        var replay=revoke("alice","revoke-1");assertTrue(replay.body().get("replayed").asBoolean());assertEquals(r.body().get("revoked_at"),replay.body().get("revoked_at"));assertEquals(1,c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization_revocation",Integer.class));
        assertEquals("not_bound",c.h.http("alice","GET",c.getPath(),null).body().get("reason").asText());assertEquals(410,c.publish(c.draft,"revoked-publish",c.publishBody(0)).code());
    }
    @Test @Order(2) void replayDoesNotRevokeLaterExplicitNewConsentAndNoopsAreAudited() throws Exception {
        c.grant=grant("explicit-new-consent");var replay=revoke("alice","revoke-1");assertTrue(replay.body().get("replayed").asBoolean());assertEquals("awaiting_publication",c.h.http("alice","GET",c.getPath(),null).body().get("reason").asText());
        assertEquals(1,revoke("alice","new-revoke-action").body().get("revoked_authorization_count").asInt());assertEquals(0,revoke("alice","noop-revoke-action").body().get("revoked_authorization_count").asInt());assertEquals(410,c.publish(c.draft,"no-late-publish",c.publishBody(0)).code());
        assertEquals(3,c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization_revocation",Integer.class));
    }
    @Test @Order(3) void simultaneousPublishAndRevokeHaveOneSerialOutcome() throws Exception {
        c.grant=grant("race-consent");var pool=Executors.newFixedThreadPool(2);var ready=new CountDownLatch(1);
        try{
            var publication=pool.submit(()->{ready.await();return c.publish(c.draft,"race-publication",c.publishBody(0)).code();});
            var revocation=pool.submit(()->{ready.await();return revoke("alice","race-revocation").code();});ready.countDown();int pub=publication.get();assertEquals(200,revocation.get());assertTrue(pub==200||pub==410);
            assertEquals(pub==200?1:0,c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Integer.class));assertEquals(410,c.publish(c.draft,"after-race",c.publishBody(pub==200?1:0)).code());
            var view=c.h.http("alice","GET",c.getPath(),null);assertEquals(pub==200?"published":"not_published",view.body().get("availability").asText());
        }finally{pool.shutdownNow();}
    }
    @Test @Order(4) void existingPublicationMediaAndRecoveryArePreservedAndUnknownFieldsFail() throws Exception {
        if(c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Integer.class)==0){c.grant=grant("published-content-consent");assertEquals(200,c.publish(c.draft,"published-before-revoke",c.publishBody(0)).code());}
        byte[] before=c.h.http("alice","GET",c.getPath(),null).bytes();var operation=revoke("alice","preserve-publication-revoke");assertEquals(200,operation.code());assertArrayEquals(before,c.h.http("alice","GET",c.getPath(),null).bytes());assertEquals(c.h.json.readTree(c.originalResult),c.h.http("alice","GET","/api/v1/requests/"+c.alice+"/result",null).body());
        assertEquals(400,c.h.http("alice","POST",grantPath()+"/revoke",Map.of("owner_id","alice"),"Idempotency-Key","unknown-field").code());
        var count=c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization_revocation",Integer.class);c.h.app.close();c.h.boot();assertArrayEquals(before,c.h.http("alice","GET",c.getPath(),null).bytes());assertEquals(count,c.h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization_revocation",Integer.class));assertTrue(revoke("alice","preserve-publication-revoke").body().get("replayed").asBoolean());
        assertTrue(c.h.http("alice","GET","/api/v1/capabilities",null).body().get("contextual_draft_authorization_revocation_enabled").asBoolean());
    }
}
