package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.flywaydb.core.Flyway;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/** Actual role HTTP + isolated PostgreSQL + ffmpeg; research metadata never runs a model. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS) @TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class ResearchIntegrationTest {
    final ServiceIntegrationTest h=new ServiceIntegrationTest();UUID campaign,draftId;String campaignKey="research-"+UUID.randomUUID();
    @BeforeAll void start() throws Exception {h.start();}
    @AfterAll void close() throws Exception {h.stop();}
    Map<String,Object> input(){
        var current=Map.of("task_key","S15P31E109-193","question","Does stable context preserve brief events?","why","Computational windows may introduce seams.","stage","audit","status","active","hypothesis","Stability may lose short events.","latest_result","Reported draft; quality unknown.","next_attempt","Audit uncertainty without sealed data.");
        var cost=new LinkedHashMap<String,Object>();cost.put("new_model_calls",0);cost.put("amount",null);cost.put("semantics","cumulative-session");cost.put("raw_historical_usage_available",true);cost.put("raw_usage_normalized",false);cost.put("raw_counters",List.of(Map.of("name","cli_session_tokens","value",100,"unit","tokens","scope","cumulative-session")));
        var run=new LinkedHashMap<String,Object>();run.put("run_id","audit-1");run.put("state","completed");run.put("updated_at","2026-10-26T16:00:00Z");run.put("method","read-only provenance audit");run.put("quality",null);run.put("latency",Map.of("value",0.12,"unit","seconds","scope","JSON hash/read/aggregate, not inference"));run.put("cost",cost);run.put("label_trust","unreviewed AI");run.put("resources",null);run.put("source_refs",List.of(Map.of("kind","audit-result","sha256","a".repeat(64))));run.put("versions",Map.of("code_sha","b".repeat(40)));run.put("config",Map.of("sampling_fps",1.0,"top_k",13));
        var observation=new LinkedHashMap<String,Object>();observation.put("schema_version","1.0");observation.put("scope","research-observation");observation.put("observed_at","2026-10-26T16:00:01Z");observation.put("source_updated_at","2026-10-26T16:00:00Z");observation.put("current",current);observation.put("groups",List.of(Map.of("comparison_group_id","unreviewed-development-v1","conditions",Map.of("sources",1,"clips",1,"label_trust","unreviewed-ai-draft","split","already-exposed-development","sampling_fps",1.0),"runs",List.of(run))));
        return new LinkedHashMap<>(Map.of("campaign_key",campaignKey,"observation",observation));
    }
    @Test @Order(1) void actualObservationIdempotencyNormalizationAndUnknownSemantics() throws Exception {
        var payload=input();ResearchDto.JSON.readValue(h.json.writeValueAsBytes(payload),ResearchDto.Ingest.class);
        var r=h.http("researcher","POST","/api/v1/research/observations",payload,"Idempotency-Key","snapshot-1");assertEquals(200,r.code(),String.valueOf(r.body()));campaign=UUID.fromString(r.body().get("campaign_id").asText());
        var replay=h.http("researcher","POST","/api/v1/research/observations",payload,"Idempotency-Key","snapshot-1");assertEquals(200,replay.code());assertTrue(replay.body().get("replayed").asBoolean());
        for(String table:List.of("campaign","observation","hypothesis","method","comparison_group","run","version","metric","usage","status_event","evidence"))assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_"+table,Integer.class),table);
        var o=h.http("ops","GET","/ops/v1/research",null);assertEquals(200,o.code());assertTrue(o.body().get("groups").get(0).get("runs").get(0).get("quality").isNull());assertTrue(o.body().get("groups").get(0).get("runs").get(0).get("cost").get("amount").isNull());assertFalse(o.body().get("groups").get(0).get("comparison_eligible").asBoolean());assertEquals(100,o.body().get("groups").get(0).get("runs").get(0).get("cost").get("raw_counters").get(0).get("value").asLong());
        assertEquals("cumulative-session",h.db.queryForObject("SELECT semantics FROM robotable_service.research_usage",String.class));
        String run=h.http("researcher","GET","/api/v1/research/campaigns/"+campaign+"/runs",null).body().get(0).get("id").asText();assertEquals(1,h.http("researcher","GET","/api/v1/research/runs/"+run+"/events",null).body().size());
        var changed=input();((Map<String,Object>)changed.get("observation")).put("source_updated_at","2026-10-26T16:01:00Z");assertEquals(409,h.http("researcher","POST","/api/v1/research/observations",changed,"Idempotency-Key","snapshot-1").code());assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation",Integer.class));
    }
    Map<String,Object> draft(){
        var frame=new LinkedHashMap<String,Object>();frame.put("sample_index",0);frame.put("frame_sha256","c".repeat(64));frame.put("target_time_s",0.0);frame.put("original_pts",null);frame.put("original_pts_time_s",null);frame.put("label","prepare");frame.put("description","AI draft, uncertainty retained.");
        var d=new LinkedHashMap<String,Object>();d.put("campaign_id",campaign);d.put("schema_version","robotable.contextual-ai-draft.v1");d.put("draft_key","context107-partial");d.put("source_sha256","d".repeat(64));d.put("duration_s",107.0);d.put("sampling_fps",1.0);d.put("draft_state","partial");d.put("human_reviewed",false);d.put("independent_quality_evaluation",false);d.put("requested_model","gemini-3.8-flash");d.put("requested_thinking","medium");d.put("provider_actual_model",null);d.put("frames",List.of(frame));return d;
    }
    @Test @Order(2) void separateOwnerDraftRevisionAndNoMediaLimitBypass() throws Exception {
        var d=draft();var r=h.http("researcher","POST","/api/v1/research/drafts",d,"Idempotency-Key","draft-1");assertEquals(200,r.code(),String.valueOf(r.body()));draftId=UUID.fromString(r.body().get("draft_id").asText());assertEquals(1,r.body().get("revision").asInt());
        var replay=h.http("researcher","POST","/api/v1/research/drafts",d,"Idempotency-Key","draft-1");assertTrue(replay.body().get("replayed").asBoolean());assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_draft",Integer.class));
        var get=h.http("researcher","GET","/api/v1/research/drafts/"+draftId,null);assertEquals(200,get.code());assertFalse(get.body().get("draft").get("human_reviewed").asBoolean());assertTrue(get.body().get("draft").get("provider_actual_model").isNull());
        assertEquals(404,h.http("researcher-b","GET","/api/v1/research/drafts/"+draftId,null).code());assertEquals(404,h.http("researcher-b","GET","/api/v1/research/campaigns/"+campaign,null).code());
        assertEquals(400,h.http("alice","POST","/api/v1/requests",Map.of("input_ref","research:"+draftId),"Idempotency-Key","cannot-process-research-ref").code());
        d.put("human_reviewed",true);assertEquals(422,h.http("researcher","POST","/api/v1/research/drafts",d,"Idempotency-Key","draft-bad").code());
        d=draft();d.put("draft_state","complete");assertEquals(422,h.http("researcher","POST","/api/v1/research/drafts",d,"Idempotency-Key","draft-fake-complete").code());
        var feedback=Map.of("area","ops","observation","Test feedback only; no user study claim.","rating",3,"context_blind",true,"reviewer_type","agent","evidence",Map.of("kind","review","sha256","e".repeat(64)));
        assertEquals(200,h.http("researcher","POST","/api/v1/research/campaigns/"+campaign+"/feedback",feedback,"Idempotency-Key","feedback-1").code());assertEquals(200,h.http("researcher","POST","/api/v1/research/campaigns/"+campaign+"/feedback",feedback,"Idempotency-Key","feedback-1").code());assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_feedback",Integer.class));
    }
    ServiceIntegrationTest.Reply raw(String who,byte[] bytes) throws Exception {
        var r=h.client.send(HttpRequest.newBuilder(URI.create(h.base+"/api/v1/research/observations")).header("Authorization","Basic "+Base64.getEncoder().encodeToString((who+":fixture-"+who).getBytes(StandardCharsets.UTF_8))).header("Content-Type","application/json").header("Idempotency-Key","raw-boundary").POST(HttpRequest.BodyPublishers.ofByteArray(bytes)).build(),HttpResponse.BodyHandlers.ofByteArray());return new ServiceIntegrationTest.Reply(r.statusCode(),null,r.body());
    }
    @Test @Order(3) void strictUnknownPrivateSizeRoleAndComparisonConflictBoundaries() throws Exception {
        for(String who:List.of("alice","bob","worker","researcher"))assertEquals(403,h.http(who,"GET","/ops/v1/research",null).code());assertEquals(401,h.http(null,"GET","/ops/v1/research",null).code());
        for(String who:List.of("alice","bob","worker","ops"))assertEquals(403,h.http(who,"POST","/api/v1/research/observations",input(),"Idempotency-Key","wrong-role").code());
        assertEquals(403,h.http("researcher","POST","/internal/v1/requests/"+UUID.randomUUID()+"/claim",null).code());assertEquals(200,h.http("alice","GET","/api/v1/capabilities",null).code());
        var p=input();p.put("raw_receipt",Map.of("local_path","C:\\private\\worker.json"));assertEquals(400,h.http("researcher","POST","/api/v1/research/observations",p,"Idempotency-Key","unknown-private").code());
        p=input();
        var current=new LinkedHashMap<>((Map<String,Object>)((Map<String,Object>)p.get("observation")).get("current"));current.put("latest_result","C:\\private\\worker.json");((Map<String,Object>)p.get("observation")).put("current",current);assertEquals(422,h.http("researcher","POST","/api/v1/research/observations",p,"Idempotency-Key","private-value").code());
        assertEquals(400,raw("researcher","{\"campaign_key\":\"x\",\"campaign_key\":\"shadow\"}".getBytes(StandardCharsets.UTF_8)).code());assertEquals(413,raw("researcher",new byte[262145]).code());
        var conflict=input();var obs=(Map<String,Object>)conflict.get("observation");var groups=(List<Map<String,Object>>)obs.get("groups");var group=new LinkedHashMap<>(groups.get(0));group.put("conditions",Map.of("sampling_fps",2));obs.put("groups",List.of(group));assertEquals(409,h.http("researcher","POST","/api/v1/research/observations",conflict,"Idempotency-Key","new-key-conditions").code());assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_observation",Integer.class));
        assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_hypothesis",Integer.class));
    }
    @Test @Order(4) void producerV2TypedComparisonAndMalformedFeedback() throws Exception {
        var payload=input();var observation=(Map<String,Object>)payload.get("observation");
        var group=new LinkedHashMap<>(((List<Map<String,Object>>)observation.get("groups")).get(0));
        group.put("comparison_group_id","fixed-human-dev-v2");group.put("comparison_eligible",false);
        group.put("conditions",Map.of("dataset_version","source-sha-set:"+"f".repeat(64),"label_version","unreviewed-draft","exposure","Already exposed development","split","development","sampling","1fps original PTS","model","provider unknown","thinking_level","unknown","metric_version","frozen-1to1","code_version","protocol:"+"b".repeat(64),"timing_scope","quality only"));
        var run=new LinkedHashMap<>(((List<Map<String,Object>>)group.get("runs")).get(0));run.put("run_id","hsv3-fixed-v1/mobile");run.put("quality",Map.of("value",0.428571,"unit","fraction","scope","boundary F1 +/-3s","denominator","32 exposed reference boundaries","source","sha256:"+"a".repeat(64)));group.put("runs",List.of(run));observation.put("groups",List.of(group));
        assertEquals(200,h.http("researcher","POST","/api/v1/research/observations",payload,"Idempotency-Key","producer-v2").code());
        var result=h.http("ops","GET","/ops/v1/research",null);assertFalse(result.body().get("groups").get(0).get("comparison_eligible").asBoolean());assertEquals("32 exposed reference boundaries",result.body().get("groups").get(0).get("runs").get(0).get("quality").get("denominator").asText());
        assertEquals(422,h.http("researcher","POST","/api/v1/research/campaigns/"+campaign+"/feedback",Map.of("area","ops","observation","Missing reviewer"),"Idempotency-Key","missing-reviewer").code());
    }
    @Test @Order(5) void actual107SecondSyntheticMediaStillFails60SecondFinalizeLimit() throws Exception {
        Path file=h.root.resolve("synthetic107.mp4");var p=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=64x36:rate=1","-t","107","-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart","-y",file.toString()).redirectError(ProcessBuilder.Redirect.DISCARD).start();assertTrue(p.waitFor(15,TimeUnit.SECONDS));assertEquals(0,p.exitValue());
        byte[] data=Files.readAllBytes(file);String boundary="research-"+UUID.randomUUID();var bytes=new ByteArrayOutputStream();bytes.write(("--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"synthetic.mp4\"\r\nContent-Type: video/mp4\r\n\r\n").getBytes(StandardCharsets.UTF_8));bytes.write(data);bytes.write(("\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8));
        var response=h.client.send(HttpRequest.newBuilder(URI.create(h.base+"/api/v1/inputs")).header("Authorization","Basic "+Base64.getEncoder().encodeToString("alice:fixture-alice".getBytes(StandardCharsets.UTF_8))).header("Content-Type","multipart/form-data; boundary="+boundary).POST(HttpRequest.BodyPublishers.ofByteArray(bytes.toByteArray())).build(),HttpResponse.BodyHandlers.ofByteArray());assertEquals(201,response.statusCode());var upload=h.json.readTree(response.body());
        var finalize=h.http("alice","POST","/api/v1/inputs/"+upload.get("upload_id").asText()+"/finalize",Map.of("expected_sha256",upload.get("sha256").asText(),"expected_size_bytes",data.length));assertEquals(422,finalize.code());assertEquals("media_limit_exceeded",finalize.body().get("error").get("code").asText());
    }
    @Test @Order(6) void additiveV2UpgradeAndResearchRecoveryPreserveRowsAndHistory() throws Exception {
        new JdbcTemplate(h.pg.getPostgresDatabase()).execute("CREATE DATABASE task209_research_upgrade");var ds=new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+h.pg.getPort()+"/task209_research_upgrade","postgres","");Flyway.configure().dataSource(ds).target("2").locations("classpath:db/migration").cleanDisabled(true).load().migrate();var other=new JdbcTemplate(ds);UUID legacy=UUID.randomUUID();other.update("INSERT INTO robotable_service.request(id,owner_id,idempotency_key,input_ref,state) VALUES (?,?,?,'fixture:sample-v1','queued')",legacy,"legacy-owner","legacy-key");var migrate=Flyway.configure().dataSource(ds).locations("classpath:db/migration").cleanDisabled(true).load();migrate.migrate();assertEquals(1,other.queryForObject("SELECT count(*) FROM robotable_service.request WHERE id=?",Integer.class,legacy));assertTrue(migrate.validateWithResult().validationSuccessful);
        var before=h.http("researcher","GET","/api/v1/research/campaigns/"+campaign,null).body();h.app.close();h.boot();var after=h.http("researcher","GET","/api/v1/research/campaigns/"+campaign,null).body();assertEquals(before.get("observation_id"),after.get("observation_id"));assertEquals(200,h.http("researcher","GET","/api/v1/research/drafts/"+draftId,null).code());assertEquals(2,h.db.queryForObject("SELECT count(*) FROM robotable_service.research_status_event",Integer.class));
    }
}
