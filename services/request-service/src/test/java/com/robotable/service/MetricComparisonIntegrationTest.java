package com.robotable.service;

import java.util.*;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import org.flywaydb.core.Flyway;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/** Exact six producer pairs; real isolated PostgreSQL/HTTP. No model, worker, label or running DB changes. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS) @TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class MetricComparisonIntegrationTest {
    final ServiceIntegrationTest h=new ServiceIntegrationTest();String campaign;
    @BeforeAll void start() throws Exception{h.start();}
    @AfterAll void stop() throws Exception{h.stop();}
    Map<String,Object> payload() throws Exception {try(var in=getClass().getResourceAsStream("/metric-quality-producer-v2.json")){return h.json.readValue(in,Map.class);}}
    Map<String,Object> obs(Map<String,Object> p){return (Map<String,Object>)p.get("observation");}
    List<Map<String,Object>> pairs(Map<String,Object> p){return (List<Map<String,Object>>)obs(p).get("metric_comparisons");}
    int post(Map<String,Object> p,String key) throws Exception{return h.http("researcher","POST","/api/v1/research/observations",p,"Idempotency-Key",key).code();}
    record LegacyObservation(String schema_version,String scope,java.time.Instant observed_at,java.time.Instant source_updated_at,ResearchDto.Current current,List<ResearchDto.Group> groups){}
    record LegacyIngest(String campaign_key,LegacyObservation observation){}
    @Test @Order(1) void legacyCanonicalHashV5UpgradeAndHistoricalReplay() throws Exception {
        var p=payload();obs(p).remove("metric_comparisons");var input=ResearchDto.parse(h.json.writeValueAsBytes(p),ResearchDto.Ingest.class);var o=input.observation();
        String legacy=ResearchDto.json(new LegacyIngest(input.campaign_key(),new LegacyObservation(o.schema_version(),o.scope(),o.observed_at(),o.source_updated_at(),o.current(),o.groups())));
        assertEquals(legacy,ResearchDto.json(input));assertFalse(legacy.contains("metric_comparisons"));
        var r=h.http("researcher","POST","/api/v1/research/observations",p,"Idempotency-Key","legacy");assertEquals(200,r.code(),String.valueOf(r.body()));campaign=r.body().get("campaign_id").asText();
        assertEquals(ResearchRegistry.sha(legacy),h.db.queryForObject("SELECT payload_sha256 FROM robotable_service.research_observation WHERE id=?",String.class,UUID.fromString(r.body().get("observation_id").asText())));
        obs(p).put("metric_comparisons",null);r=h.http("researcher","POST","/api/v1/research/observations",p,"Idempotency-Key","legacy");assertEquals(200,r.code());assertTrue(r.body().get("replayed").asBoolean());
        h.db.execute("CREATE DATABASE task233_upgrade");var ds=new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+h.pg.getPort()+"/task233_upgrade","postgres","");
        Flyway.configure().dataSource(ds).target("5").cleanDisabled(true).load().migrate();var db=new JdbcTemplate(ds);UUID id=UUID.randomUUID();db.update("INSERT INTO robotable_service.request(id,owner_id,idempotency_key,input_ref,state) VALUES (?,?,?,'fixture:sample-v1','queued')",id,"old-owner","old-key");
        var registry=new ResearchRegistry(ds,new org.springframework.jdbc.datasource.DataSourceTransactionManager(ds));var historical=registry.ingest("researcher","v5-history",input);UUID historicalId=(UUID)historical.get("observation_id");
        String historicalPayload=db.queryForObject("SELECT payload_json FROM robotable_service.research_observation WHERE id=?",String.class,historicalId);
        var f=Flyway.configure().dataSource(ds).cleanDisabled(true).load();f.migrate();f.migrate();assertTrue(f.validateWithResult().validationSuccessful);assertEquals(id,db.queryForObject("SELECT id FROM robotable_service.request WHERE id=?",UUID.class,id));assertEquals(0,db.queryForObject("SELECT count(*) FROM robotable_service.research_metric_comparison",Integer.class));
        assertEquals(historicalPayload,db.queryForObject("SELECT payload_json FROM robotable_service.research_observation WHERE id=?",String.class,historicalId));assertEquals(4,db.queryForObject("SELECT count(*) FROM robotable_service.research_status_event",Integer.class));assertEquals(true,registry.ingest("researcher","v5-history",input).get("replayed"));
    }
    @Test @Order(2) void exactSixPairsTreatmentsProviderUnknownAndIndependentProjectionRecovery() throws Exception {
        var p=payload();assertEquals(200,post(p,"six"));var r=h.http("ops","GET","/ops/v1/research?campaign_id="+campaign,null);assertEquals(200,r.code());var comparisons=r.body().get("metric_comparisons");assertEquals(6,comparisons.size());
        for(var pair:comparisons){assertTrue(pair.get("eligible").asBoolean());assertEquals(0,pair.get("blocked_reasons").size());assertEquals(pair.get("right_value").asDouble()-pair.get("left_value").asDouble(),pair.get("right_minus_left").asDouble(),1e-15);assertTrue(pair.get("reproduction").get("provider_actual_identity").isNull());}
        assertFalse(r.body().get("groups").get(0).get("comparison_eligible").asBoolean());assertEquals(4,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_run",Integer.class));assertEquals(6,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_metric_comparison",Integer.class));
        assertEquals(200,post(p,"six"));assertEquals(6,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_metric_comparison",Integer.class));
        var before=r.body().get("observation_id");h.app.close();h.boot();r=h.http("researcher","GET","/api/v1/research/campaigns/"+campaign,null);assertEquals(before,r.body().get("observation_id"));assertEquals(comparisons,r.body().get("metric_comparisons"));
        assertEquals(404,h.http("researcher-b","GET","/api/v1/research/campaigns/"+campaign,null).code());assertEquals(403,h.http("alice","GET","/ops/v1/research",null).code());assertEquals(403,h.http("worker","POST","/api/v1/research/observations",p,"Idempotency-Key","wrong-role").code());
    }
    @Test @Order(3) void unknownInvariantFailClosedButTreatmentChangesDoNotCloseQuality() throws Exception {
        var p=payload();var pair=pairs(p).get(0);((Map<String,Object>)pair.get("left_invariants")).put("inputsethash",null);assertEquals(422,post(p,"invalid-claim"));
        pair.put("eligible",false);assertEquals(200,post(p,"unknown-invariant"));var r=h.http("ops","GET","/ops/v1/research?campaign_id="+campaign,null).body().get("metric_comparisons").get(0);assertFalse(r.get("eligible").asBoolean());assertTrue(r.get("right_minus_left").isNull());assertEquals("unknown_or_mismatched_inputsethash",r.get("blocked_reasons").get(0).asText());
        p=payload();((Map<String,Object>)pairs(p).get(0).get("left_treatment")).put("model",null);assertEquals(200,post(p,"treatment-null-model"));
    }
    @Test @Order(4) void strictNestedFieldsExistingKeysValuesDuplicatesAndAtomicRejection() throws Exception {
        long before=h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation",Long.class);
        var p=payload();((Map<String,Object>)pairs(p).get(0).get("left_invariants")).put("local_path","C:\\private\\receipt.json");assertEquals(400,post(p,"unknown-private"));
        p=payload();pairs(p).get(0).put("right_minus_left",1);assertEquals(400,post(p,"output-only"));
        p=payload();pairs(p).get(0).put("left_value",0.123);assertEquals(422,post(p,"wrong-value"));
        p=payload();((Map<String,Object>)pairs(p).get(0).get("left")).put("group_id","other-owner-group");assertEquals(422,post(p,"missing-group"));
        p=payload();pairs(p).add(pairs(p).get(0));assertEquals(422,post(p,"duplicate"));
        p=payload();p.put("campaign_key","brand-new-with-comparisons");assertEquals(422,post(p,"must-preexist"));assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_campaign WHERE campaign_key='brand-new-with-comparisons'",Integer.class));
        p=payload();assertEquals(422,h.http("researcher-b","POST","/api/v1/research/observations",p,"Idempotency-Key","cross-owner").code());
        p=payload();pairs(p).get(0).put("metric","latency");assertEquals(422,post(p,"not-quality"));
        p=payload();var run=(Map<String,Object>)((List<Map<String,Object>>)((List<Map<String,Object>>)obs(p).get("groups")).get(0).get("runs")).get(0);((Map<String,Object>)run.get("quality")).put("source","sha256:"+"f".repeat(64));
        for(var comparison:pairs(p))comparison.put("eligible",false);assertEquals(422,post(p,"source-rewrite"));
        p=payload();pairs(p).get(0).put("left_value",Double.NaN);assertTrue(List.of(400,422).contains(post(p,"nonfinite")));
        assertEquals(before,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation",Long.class));assertEquals(4,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_run",Integer.class));
    }
}
