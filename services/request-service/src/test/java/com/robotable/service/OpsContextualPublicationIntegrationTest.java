package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import tools.jackson.databind.JsonNode;

/** Actual isolated PG/HTTP with existing synthetic-label/media fixture; no live instance or AI calls. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS) @TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class OpsContextualPublicationIntegrationTest {
    final CustomerDraftIntegrationTest c=new CustomerDraftIntegrationTest();
    final Set<String> keys=Set.of("schema_version","availability","publication_id","publication_revision","published_at","source_draft_revision","source_artifact_sha256","source_input_sha256","sample_count","projection_sha256","projection_size_bytes","source_kind","human_reviewed");
    byte[] published;long mediaRevision;
    @BeforeAll void start() throws Exception {c.start();}
    @AfterAll void close() throws Exception {c.close();}
    JsonNode runtime() throws Exception {var r=c.h.http("ops","GET","/ops/v1/runtime",null);assertEquals(200,r.code(),String.valueOf(r.body()));return r.body();}
    JsonNode row(JsonNode runtime) {for(JsonNode r:runtime.get("requests"))if(c.alice.toString().equals(r.get("request_id").asText()))return r;throw new AssertionError("missing request");}
    void closed(JsonNode value){assertEquals(keys,value.propertyNames());assertEquals("robotable.ops-contextual-publication.v1",value.get("schema_version").asText());}
    void empty(JsonNode value,String state){closed(value);assertEquals(state,value.get("availability").asText());for(String key:keys)if(!List.of("schema_version","availability").contains(key))assertTrue(value.get(key).isNull(),key);}
    @Test @Order(1) void onlyOpsReadsMetadataAndNoPublicationNeverExposesConsent() throws Exception {
        for(String who:List.of("alice","bob","researcher","worker"))assertEquals(403,c.h.http(who,"GET","/ops/v1/runtime",null).code());assertEquals(401,c.h.http(null,"GET","/ops/v1/runtime",null).code());
        empty(row(runtime()).get("contextual_publication"),"not_published");
        var grant=c.h.http("alice","POST","/api/v1/requests/"+c.alice+"/contextual-draft-authorizations",c.grantBody(),"Idempotency-Key","ops-test-consent");assertEquals(200,grant.code());c.grant=UUID.fromString(grant.body().get("authorization_id").asText());
        empty(row(runtime()).get("contextual_publication"),"not_published");assertEquals("awaiting_publication",c.h.http("alice","GET",c.getPath(),null).body().get("reason").asText());
        assertEquals(404,c.h.http("bob","GET",c.getPath(),null).code());
    }
    @Test @Order(2) void safePublicationRevisionChangesWithoutChangingMediaCountsOrRevision() throws Exception {
        var before=runtime();mediaRevision=row(before).get("revision").asLong();var counts=before.get("state_counts");var complete=before.get("throughput").get("completed_request_count");
        assertEquals(200,c.publish(c.draft,"ops-first-publication",c.publishBody(0)).code());
        var r=runtime();var metadata=row(r).get("contextual_publication");closed(metadata);assertEquals("published",metadata.get("availability").asText());assertEquals(1,metadata.get("publication_revision").asLong());assertEquals(1,metadata.get("source_draft_revision").asLong());assertEquals(2,metadata.get("sample_count").asInt());assertEquals(c.nativeHash,metadata.get("source_artifact_sha256").asText());assertEquals(ArtifactStore.sha(c.media.video),metadata.get("source_input_sha256").asText());assertFalse(metadata.get("human_reviewed").asBoolean());assertEquals("existing_research_draft",metadata.get("source_kind").asText());
        var owner=c.h.http("alice","GET",c.getPath(),null);assertEquals(ArtifactStore.sha(owner.bytes()),metadata.get("projection_sha256").asText());assertEquals(owner.bytes().length,metadata.get("projection_size_bytes").asInt());assertEquals(owner.body().get("published_at"),metadata.get("published_at"));
        String raw=r.toString();for(String forbidden:List.of("synthetic-test-label","description","authorization_id","owner_id","image_read_receipt","password","raw_receipt","local_path"))assertFalse(raw.contains(forbidden),forbidden);
        assertEquals(mediaRevision,row(r).get("revision").asLong());assertEquals(counts,r.get("state_counts"));assertEquals(complete,r.get("throughput").get("completed_request_count"));
        assertEquals(200,c.publish(c.draft,"ops-second-publication",c.publishBody(1)).code());r=runtime();assertEquals(2,row(r).get("contextual_publication").get("publication_revision").asLong());assertEquals(mediaRevision,row(r).get("revision").asLong());published=c.h.http("alice","GET",c.getPath(),null).bytes();
    }
    @Test @Order(3) void corruptCanonicalDocumentFailsClosedAndSameDatabaseRecoveryKeepsGoodMetadata() throws Exception {
        UUID publication=UUID.fromString(c.h.json.readTree(published).get("publication_id").asText());
        String good=new String(published,StandardCharsets.UTF_8);String bad=good.substring(0,good.length()-1)+",\"raw_receipt\":{\"local_path\":\"C:/private/source.json\"}}";
        c.h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_sha256=?,projection_bytes=? WHERE id=?",bad,ArtifactStore.sha(bad.getBytes(StandardCharsets.UTF_8)),bad.getBytes(StandardCharsets.UTF_8).length,publication);
        empty(row(runtime()).get("contextual_publication"),"unavailable");assertFalse(runtime().toString().contains("C:/private"));
        String missing=good.replace("\"human_reviewed\":false,","");assertNotEquals(good,missing);
        c.h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_sha256=?,projection_bytes=? WHERE id=?",missing,ArtifactStore.sha(missing.getBytes(StandardCharsets.UTF_8)),missing.getBytes(StandardCharsets.UTF_8).length,publication);empty(row(runtime()).get("contextual_publication"),"unavailable");
        c.h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_sha256=?,projection_bytes=? WHERE id=?",good,ArtifactStore.sha(published),published.length,publication);c.h.app.close();c.h.boot();
        var metadata=row(runtime()).get("contextual_publication");assertEquals("published",metadata.get("availability").asText());assertEquals(ArtifactStore.sha(published),metadata.get("projection_sha256").asText());assertEquals(2,metadata.get("publication_revision").asLong());assertEquals(mediaRevision,row(runtime()).get("revision").asLong());assertArrayEquals(c.originalResult,c.h.http("alice","GET","/api/v1/requests/"+c.alice+"/result",null).bytes());
    }
}
