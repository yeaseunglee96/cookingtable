package com.robotable.service;

import java.util.*;
import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;

/** Actual isolated PG/HTTP; no media, AI calls or edits to the running fixture instance. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ResearchEligibilityIntegrationTest {
    final ServiceIntegrationTest h=new ServiceIntegrationTest();
    @BeforeAll void start() throws Exception {h.start();}
    @AfterAll void close() throws Exception {h.stop();}
    Map<String,Object> group(String key,boolean eligible,String split) {
        var versions=Map.of("dataset_sha256","a".repeat(64),"label_sha256","b".repeat(64),"code_sha","c".repeat(40),"evaluation_code_sha","d".repeat(40),"config_sha256","e".repeat(64),"model_kind","none");
        var conditions=Map.of("source_sha256s",List.of("f".repeat(64)),"label_trust","test-human-fixture","split",split,"sampling_fps",1.0,"metric_scope","isolated registry test only","population_id","fixture-population","versions",versions);
        return Map.of("comparison_group_id",key,"conditions",conditions,"comparison_eligible",eligible,"runs",List.of(Map.of("run_id",key+"-run","state","completed","method","no-model registry test")));
    }
    Map<String,Object> input(String key,List<Map<String,Object>> groups) {
        var current=Map.of("task_key","S15P31E109-226","question","Does latest eligibility reach both read projections?","why","Producer false must remain authoritative.","stage","isolated-test","status","active","hypothesis","A stale group convenience row disagrees with the latest observation.","latest_result","Synthetic registry flags only; not scientific evidence.","next_attempt","Read both role-scoped projections.");
        return Map.of("campaign_key",key,"observation",Map.of("schema_version","1.0","scope","research-observation","current",current,"groups",groups));
    }
    String ingest(Object body,String key) throws Exception {
        var r=h.http("researcher","POST","/api/v1/research/observations",body,"Idempotency-Key",key);assertEquals(200,r.code(),String.valueOf(r.body()));return r.body().get("campaign_id").asText();
    }
    void assertReads(String id,boolean expected) throws Exception {
        var runs=h.http("researcher","GET","/api/v1/research/campaigns/"+id+"/runs",null);assertEquals(200,runs.code());assertEquals(expected,runs.body().get(0).get("comparison_eligible").asBoolean(),"owner runs must match latest accepted producer decision");
        var ops=h.http("ops","GET","/ops/v1/research?campaign_id="+id,null);assertEquals(200,ops.code());assertEquals(expected,ops.body().get("groups").get(0).get("comparison_eligible").asBoolean());
    }
    @Test void acceptedFalsePersistsAcrossOldReplayAndSameDatabaseRecovery() throws Exception {
        String key="downgrade-"+UUID.randomUUID();var initial=input(key,List.of(group("same-conditions",true,"development")));String id=ingest(initial,"initial");assertReads(id,true);
        ingest(input(key,List.of(group("same-conditions",false,"development"))),"downgrade");assertReads(id,false);
        var replay=h.http("researcher","POST","/api/v1/research/observations",initial,"Idempotency-Key","initial");assertEquals(200,replay.code());assertTrue(replay.body().get("replayed").asBoolean());assertReads(id,false);
        assertEquals(2,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation WHERE campaign_id=?",Integer.class,UUID.fromString(id)));
        var before=h.http("ops","GET","/ops/v1/research?campaign_id="+id,null).body().get("observation_id");h.app.close();h.boot();assertReads(id,false);assertEquals(before,h.http("ops","GET","/ops/v1/research?campaign_id="+id,null).body().get("observation_id"));
        assertEquals(404,h.http("researcher-b","GET","/api/v1/research/campaigns/"+id+"/runs",null).code());assertEquals(403,h.http("alice","GET","/api/v1/research/campaigns/"+id+"/runs",null).code());
    }
    @Test void laterGroupConflictRollsBackEarlierEligibilityChange() throws Exception {
        String key="rollback-"+UUID.randomUUID();String id=ingest(input(key,List.of(group("a-first",true,"development"),group("b-conflict",true,"development"))),"initial");assertReads(id,true);
        var rejected=input(key,List.of(group("a-first",false,"development"),group("b-conflict",false,"different-split")));
        assertEquals(409,h.http("researcher","POST","/api/v1/research/observations",rejected,"Idempotency-Key","conflict").code());assertReads(id,true);
        assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation WHERE campaign_id=?",Integer.class,UUID.fromString(id)));
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_comparison_group WHERE campaign_id=? AND comparison_eligible=false",Integer.class,UUID.fromString(id)));
    }
}
