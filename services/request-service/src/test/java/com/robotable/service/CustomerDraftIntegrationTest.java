package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import org.flywaydb.core.Flyway;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import tools.jackson.databind.JsonNode;

/** Actual PG/HTTP/upload/probe/decode, synthetic label fixture only. No model or live supervisor job. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS) @TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class CustomerDraftIntegrationTest {
    final ServiceIntegrationTest h=new ServiceIntegrationTest();final MediaIntegrationTest media=new MediaIntegrationTest();
    JsonNode input;UUID alice,bob,campaign,draft,grant,publication;long sourceRevision=1;String nativeHash="a".repeat(64);byte[] rgb,originalResult;
    @BeforeAll void start() throws Exception {
        h.start();media.h=h;Path video=h.root.resolve("fixture-source.mp4");
        var make=new ProcessBuilder("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=10","-t","2","-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart","-y",video.toString()).redirectError(ProcessBuilder.Redirect.DISCARD).start();assertTrue(make.waitFor(15,TimeUnit.SECONDS));assertEquals(0,make.exitValue());media.video=Files.readAllBytes(video);
        var decode=new ProcessBuilder("ffmpeg","-v","error","-threads","1","-i",video.toString(),"-vf","scale=64:64","-frames:v","120","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1").redirectError(ProcessBuilder.Redirect.DISCARD).start();rgb=decode.getInputStream().readNBytes(2097153);assertTrue(decode.waitFor(10,TimeUnit.SECONDS));assertEquals(0,decode.exitValue());assertEquals(20*12288,rgb.length);
        input=media.finalized();alice=succeeded("alice",input);var upload=media.upload("bob",media.video,"video/mp4");assertEquals(201,upload.code());var finalized=h.http("bob","POST","/api/v1/inputs/"+upload.body().get("upload_id").asText()+"/finalize",Map.of("expected_sha256",ArtifactStore.sha(media.video),"expected_size_bytes",media.video.length));assertEquals(200,finalized.code());bob=succeeded("bob",finalized.body());
        originalResult=h.http("alice","GET","/api/v1/requests/"+alice+"/result",null).bytes();
        var observation=new ResearchIntegrationTest().input();var register=h.http("researcher","POST","/api/v1/research/observations",observation,"Idempotency-Key","fixture-research");assertEquals(200,register.code());campaign=UUID.fromString(register.body().get("campaign_id").asText());draft=saveDraft(draftBody("fixture-v1",nativeHash,false,2),"draft-fixture-v1");
    }
    @AfterAll void close() throws Exception {h.stop();}
    UUID succeeded(String who,JsonNode source) throws Exception {
        var create=h.http(who,"POST","/api/v1/requests",Map.of("input_ref",source.get("input_ref").asText()),"Idempotency-Key",UUID.randomUUID().toString());assertEquals(201,create.code());UUID request=UUID.fromString(create.body().get("request_id").asText());var attempt=h.claim(request);
        // Actual RGB bytes above, not a fabricated decode measurement. No semantic label inference.
        var decoded=new LinkedHashMap<String,Object>();decoded.put("frames_decoded",20);decoded.put("output_bytes",rgb.length);decoded.put("output_sha256",ArtifactStore.sha(rgb));decoded.put("first_pts_s",null);decoded.put("last_pts_s",null);
        var manifest=Map.of("schema_version","robotable.media-analysis.v1","kind","media-analysis-only","source",Map.of("input_ref",source.get("input_ref").asText(),"sha256",ArtifactStore.sha(media.video),"size_bytes",media.video.length),"media",Map.of("duration_s",2.0,"frame_rate",10.0,"width_px",160,"height_px",90,"video_codec","h264"),"decode",decoded,"metrics",Map.of("probe_wall_s",0.0,"decode_wall_s",0.0,"process_wall_s",0.0),"limits",Map.of("max_wall_s",30,"max_decode_frames",120,"max_decode_span_s",5,"threads",1),"model_calls",0);
        UUID artifact=h.stage(attempt,h.json.writeValueAsBytes(manifest));assertEquals(200,h.complete(attempt,artifact).code());return request;
    }
    Map<String,Object> draftBody(String key,String nativeSha,boolean partial,int seconds){
        var samples=new ArrayList<Map<String,Object>>();for(int i=0;i<(partial?1:seconds);i++){var f=new LinkedHashMap<String,Object>();f.put("sample_index",i);f.put("frame_sha256",ArtifactStore.sha(Arrays.copyOfRange(rgb,Math.min(i,1)*10*12288,(Math.min(i,1)*10+1)*12288)));f.put("target_time_s",(double)i);f.put("original_pts_time_s",(double)i);f.put("label","synthetic-test-label-"+i);f.put("description","Synthetic structural label fixture; no AI/model/quality claim.");samples.add(f);}
        var d=new LinkedHashMap<String,Object>();d.put("campaign_id",campaign);d.put("schema_version","robotable.contextual-ai-draft.v1");d.put("draft_key",key);d.put("source_sha256",ArtifactStore.sha(media.video));d.put("duration_s",(double)seconds);d.put("sampling_fps",1.0);d.put("draft_state",partial?"partial":"complete");d.put("human_reviewed",false);d.put("independent_quality_evaluation",false);d.put("provider_actual_model",null);d.put("provenance",Map.of("kind",CustomerDraftDto.NATIVE,"sha256",nativeSha));d.put("frames",samples);return d;
    }
    UUID saveDraft(Map<String,Object> body,String key) throws Exception {var r=h.http("researcher","POST","/api/v1/research/drafts",body,"Idempotency-Key",key);assertEquals(200,r.code(),String.valueOf(r.body()));return UUID.fromString(r.body().get("draft_id").asText());}
    String getPath(){return "/api/v1/requests/"+alice+"/contextual-draft";}
    Map<String,Object> grantBody(){return Map.of("expected_input_ref",input.get("input_ref").asText(),"expected_source_sha256",ArtifactStore.sha(media.video));}
    Map<String,Object> publishBody(long expected){return new LinkedHashMap<>(Map.of("authorization_id",grant,"request_id",alice,"expected_source_input_ref",input.get("input_ref").asText(),"expected_source_sha256",ArtifactStore.sha(media.video),"expected_source_artifact_sha256",nativeHash,"expected_source_revision",sourceRevision,"expected_publication_revision",expected));}
    ServiceIntegrationTest.Reply publish(UUID id,String key,Map<String,Object> body) throws Exception{return h.http("researcher","POST","/api/v1/research/drafts/"+id+"/publications",body,"Idempotency-Key",key);}
    @Test @Order(1) void ownerOnlyUnpublishedViewAndNoImplicitGrant() throws Exception {
        var view=h.http("alice","GET",getPath(),null);assertEquals(200,view.code());assertEquals("not_bound",view.body().get("reason").asText());assertTrue(view.body().get("draft").isNull());assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization",Integer.class));assertEquals(404,h.http("bob","GET",getPath(),null).code());
        for(String who:List.of("worker","ops","researcher"))assertEquals(403,h.http(who,"GET",getPath(),null).code());assertEquals(401,h.http(null,"GET",getPath(),null).code());
        assertTrue(h.http("alice","GET","/api/v1/capabilities",null).body().get("contextual_draft_publication_enabled").asBoolean());
    }
    @Test @Order(2) void explicitOwnerGrantAndSameHashOtherOwnerDoNotConferAuthority() throws Exception {
        String path="/api/v1/requests/"+alice+"/contextual-draft-authorizations";assertEquals(404,h.http("bob","POST",path,grantBody(),"Idempotency-Key","other-owner").code());
        for(String who:List.of("worker","ops","researcher"))assertEquals(403,h.http(who,"POST",path,grantBody(),"Idempotency-Key","wrong-role").code());
        var r=h.http("alice","POST",path,grantBody(),"Idempotency-Key","grant-1");assertEquals(200,r.code());grant=UUID.fromString(r.body().get("authorization_id").asText());var replay=h.http("alice","POST",path,grantBody(),"Idempotency-Key","grant-1");assertTrue(replay.body().get("replayed").asBoolean());assertEquals(r.body().get("authorization_id"),replay.body().get("authorization_id"));
        var conflict=new LinkedHashMap<>(grantBody());conflict.put("expected_source_sha256","e".repeat(64));assertEquals(409,h.http("alice","POST",path,conflict,"Idempotency-Key","grant-1").code());
        var forged=publishBody(0);forged.put("request_id",bob);assertEquals(409,publish(draft,"wrong-owner-target",forged).code());
        assertEquals("awaiting_publication",h.http("alice","GET",getPath(),null).body().get("reason").asText());
    }
    @Test @Order(3) void exactCanonicalPublicationReplayAndMediaResultUnchanged() throws Exception {
        var r=publish(draft,"publish-1",publishBody(0));assertEquals(200,r.code(),String.valueOf(r.body()));publication=UUID.fromString(r.body().get("publication_id").asText());var replay=publish(draft,"publish-1",publishBody(0));assertTrue(replay.body().get("replayed").asBoolean());assertEquals(r.body().get("publication_id"),replay.body().get("publication_id"));
        var get=h.http("alice","GET",getPath(),null);assertEquals(200,get.code());assertEquals(ArtifactStore.sha(get.bytes()),r.body().get("projection_sha256").asText());assertEquals(get.bytes().length,r.body().get("projection_bytes").asInt());
        var d=get.body().get("draft");assertFalse(d.get("trust").get("human_reviewed").asBoolean());assertTrue(d.get("trust").get("provider_usage").isNull());assertEquals(2,d.get("samples").size());assertEquals("synthetic-test-label-0",d.get("samples").get(0).get("label").asText());assertEquals(CustomerDraftDto.NATIVE,d.get("provenance").get("source_schema").asText());
        assertFalse(new String(get.bytes(),java.nio.charset.StandardCharsets.UTF_8).contains("image_read_receipt"));assertEquals(404,h.http("bob","GET",getPath(),null).code());assertEquals(h.json.readTree(originalResult),h.http("alice","GET","/api/v1/requests/"+alice+"/result",null).body());
        Files.write(h.root.resolve("customer-publication-synthetic-fixture.json"),get.bytes());
    }
    @Test @Order(4) void expirySourceRevisionPartialUnknownPrivacyAndRolesFailClosed() throws Exception {
        var wrong=publishBody(1);wrong.put("expected_source_revision",99);assertEquals(409,publish(draft,"wrong-source-revision",wrong).code());wrong=publishBody(1);wrong.put("expected_source_artifact_sha256","f".repeat(64));assertEquals(409,publish(draft,"wrong-native-hash",wrong).code());
        wrong=publishBody(1);wrong.put("owner_id","alice");assertEquals(400,publish(draft,"raw-owner-forbidden",wrong).code());
        assertEquals(403,h.http("alice","POST","/api/v1/research/drafts/"+draft+"/publications",publishBody(1),"Idempotency-Key","wrong-publisher-role").code());assertEquals(404,h.http("researcher-b","POST","/api/v1/research/drafts/"+draft+"/publications",publishBody(1),"Idempotency-Key","other-researcher").code());
        UUID partial=saveDraft(draftBody("partial","b".repeat(64),true,2),"partial");var p=publishBody(1);p.put("expected_source_revision",2);p.put("expected_source_artifact_sha256","b".repeat(64));assertEquals(409,publish(partial,"partial-not-visible",p).code());
        var event=draftBody("event","c".repeat(64),false,2);event.put("provenance",Map.of("kind","agy-event-first-v2","sha256","c".repeat(64)));UUID eventId=saveDraft(event,"event");p=publishBody(1);p.put("expected_source_revision",3);p.put("expected_source_artifact_sha256","c".repeat(64));assertEquals(409,publish(eventId,"event-not-aliased",p).code());
        UUID longDraft=saveDraft(draftBody("metadata107","d".repeat(64),false,107),"metadata107");p=publishBody(1);p.put("expected_source_revision",4);p.put("expected_source_artifact_sha256","d".repeat(64));assertEquals(409,publish(longDraft,"no-107-bypass",p).code());
        h.db.update("UPDATE robotable_service.draft_authorization SET expires_at=clock_timestamp()-interval '1 second' WHERE id=?",grant);assertEquals(410,publish(draft,"expired-grant",publishBody(1)).code());assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Integer.class));
        var privacy=draftBody("private","e".repeat(64),false,2);((Map<String,Object>)((List<?>)privacy.get("frames")).get(0)).put("local_path","C:/private/raw.json");assertEquals(400,h.http("researcher","POST","/api/v1/research/drafts",privacy,"Idempotency-Key","private-draft").code());
        var renew=h.http("alice","POST","/api/v1/requests/"+alice+"/contextual-draft-authorizations",grantBody(),"Idempotency-Key","grant-2");assertEquals(200,renew.code());grant=UUID.fromString(renew.body().get("authorization_id").asText());
    }
    @Test @Order(5) void concurrentPublicationCASKeepsOneRevisionAndSourceLineage() throws Exception {
        nativeHash="e".repeat(64);draft=saveDraft(draftBody("fixture-v2",nativeHash,false,2),"draft-fixture-v2");sourceRevision=5;
        var pool=Executors.newFixedThreadPool(4);try{var futures=new ArrayList<Future<Integer>>();for(int i=0;i<4;i++){String key="concurrent-"+i;futures.add(pool.submit(()->publish(draft,key,publishBody(1)).code()));}var codes=new ArrayList<Integer>();for(var f:futures)codes.add(f.get());assertEquals(1,codes.stream().filter(c->c==200).count());assertEquals(3,codes.stream().filter(c->c==409).count());}finally{pool.shutdownNow();}
        var get=h.http("alice","GET",getPath(),null);assertEquals(2,get.body().get("revision").asInt());assertEquals(5,get.body().get("draft").get("provenance").get("source_revision").asInt());assertEquals(2,h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Integer.class));publication=UUID.fromString(get.body().get("publication_id").asText());
    }
    @Test @Order(6) void corruptedCanonicalAndUnknownNestedPrivateFieldAreNeverReturned() throws Exception {
        String original=h.db.queryForObject("SELECT payload_json FROM robotable_service.draft_publication WHERE id=?",String.class,publication);String digest=ArtifactStore.sha(original.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        var node=(tools.jackson.databind.node.ObjectNode)h.json.readTree(original);((tools.jackson.databind.node.ObjectNode)node.get("draft").get("source")).put("local_path","C:/private/raw-worker.json");String poison=h.json.writeValueAsString(node);byte[] bytes=poison.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_bytes=?,projection_sha256=? WHERE id=?",poison,bytes.length,ArtifactStore.sha(bytes),publication);
        var r=h.http("alice","GET",getPath(),null);assertEquals(200,r.code());assertEquals("unavailable",r.body().get("availability").asText());assertTrue(r.body().get("draft").isNull());assertFalse(new String(r.bytes(),java.nio.charset.StandardCharsets.UTF_8).contains("private"));
        var missing=(tools.jackson.databind.node.ObjectNode)h.json.readTree(original);((tools.jackson.databind.node.ObjectNode)missing.get("draft").get("trust")).remove("human_reviewed");String omitted=h.json.writeValueAsString(missing);byte[] absent=omitted.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_bytes=?,projection_sha256=? WHERE id=?",omitted,absent.length,ArtifactStore.sha(absent),publication);assertEquals("unavailable",h.http("alice","GET",getPath(),null).body().get("availability").asText());
        h.db.update("UPDATE robotable_service.draft_publication SET payload_json=?,projection_bytes=?,projection_sha256=? WHERE id=?",original,original.getBytes(java.nio.charset.StandardCharsets.UTF_8).length,digest,publication);assertEquals("published",h.http("alice","GET",getPath(),null).body().get("availability").asText());
    }
    @Test @Order(7) void additiveV3UpgradeAndSameDatabaseRecoveryPreservePublication() throws Exception {
        new JdbcTemplate(h.pg.getPostgresDatabase()).execute("CREATE DATABASE draft_upgrade");var ds=new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+h.pg.getPort()+"/draft_upgrade","postgres","");Flyway.configure().dataSource(ds).target("3").locations("classpath:db/migration").cleanDisabled(true).load().migrate();var q=new JdbcTemplate(ds);UUID old=UUID.randomUUID();q.update("INSERT INTO robotable_service.request(id,owner_id,idempotency_key,input_ref,state) VALUES (?,'legacy','legacy','fixture:sample-v1','queued')",old);var migration=Flyway.configure().dataSource(ds).locations("classpath:db/migration").cleanDisabled(true).load();migration.migrate();assertEquals(1,q.queryForObject("SELECT count(*) FROM robotable_service.request WHERE id=?",Integer.class,old));assertTrue(migration.validateWithResult().validationSuccessful);
        var before=h.http("alice","GET",getPath(),null);h.app.close();h.boot();assertArrayEquals(before.bytes(),h.http("alice","GET",getPath(),null).bytes());assertEquals(2,h.db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Integer.class));assertEquals(h.json.readTree(originalResult),h.http("alice","GET","/api/v1/requests/"+alice+"/result",null).body());
    }
}
