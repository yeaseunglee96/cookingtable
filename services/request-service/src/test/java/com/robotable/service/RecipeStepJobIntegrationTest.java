package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.util.*;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;

/** Synthetic worker + saved-result verifier; no real model, upload relay, or production auth. */
class RecipeStepJobIntegrationTest {
    @Test void separateRecipeJobPublishesOnlyAppVerifiedSteps() throws Exception {
        var response=new java.util.concurrent.atomic.AtomicReference<Map<String,Object>>();
        HttpServer verifier=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        verifier.createContext("/internal/v1/analysis/verify",exchange -> {
            byte[] bytes=MediaInputs.JSON.writeValueAsBytes(response.get());
            exchange.getResponseHeaders().set("Content-Type","application/json");exchange.sendResponseHeaders(200,bytes.length);
            exchange.getResponseBody().write(bytes);exchange.close();
        });verifier.start();
        var h=new ServiceIntegrationTest();
        h.extra.add("--service.recipe-steps-enabled=true");
        h.extra.add("--service.recipe-verifier-url=http://127.0.0.1:"+verifier.getAddress().getPort()+"/internal/v1/analysis/verify");
        h.extra.add("--service.recipe-process-url=http://127.0.0.1:"+verifier.getAddress().getPort()+"/internal/v1/analysis/process");
        h.extra.add("--service.internal-key=synthetic-only");
        try {
            h.start();
            UUID upload=UUID.randomUUID(),read=UUID.randomUUID(),record=UUID.randomUUID();String sourceSha="a".repeat(64);
            h.db.update("INSERT INTO robotable_service.media_input(id,owner_id,sha256,size_bytes,state,expires_at,finalized_at,media_json,storage_kind) VALUES (?,?,?,100,'finalized',clock_timestamp()+interval '10 minutes',clock_timestamp(),?,'parts')",
                upload,"alice",sourceSha,"{\"duration_s\":20,\"frame_rate\":1,\"width_px\":160,\"height_px\":90,\"video_codec\":\"h264\"}");
            String input="media:"+upload,key=UUID.randomUUID().toString();
            var created=h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input,"result_kind","recipe-steps-v1","record_client_id","client-1"),"Idempotency-Key",key);
            assertEquals(201,created.code(),String.valueOf(created.body()));UUID job=UUID.fromString(created.body().path("request_id").asText());
            assertEquals(job.toString(),h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input,"result_kind","recipe-steps-v1","record_client_id","client-1"),"Idempotency-Key",key).body().path("request_id").asText());
            assertEquals(409,h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input,"result_kind","recipe-steps-v1","record_client_id","client-2"),"Idempotency-Key",key).code());
            assertEquals(409,h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input),"Idempotency-Key",key).code());
            assertEquals(404,h.http("bob","GET","/api/v1/requests/"+job,null).code());
            // The old bounded-media polling endpoint must never take a recipe job.
            assertTrue(h.http("worker","POST","/internal/v1/requests/next",Map.of("worker_instance_id",UUID.randomUUID())).body().path("claim").isNull());
            var claim=h.claim(job);assertEquals("recipe-steps-v1",claim.path("adapter_mode").asText());
            var steps=List.of(Map.of("label","볶기","start_s",0,"end_s",10));
            byte[] artifact=h.json.writeValueAsBytes(Map.of("schema_version","robotable.recipe-steps.v1","kind","recipe-steps-v1",
                "source_request_id",job.toString(),"input_ref",input,"source_sha256",sourceSha,"record_id",record.toString(),
                "read_id",read.toString(),"analyzer","read:synthetic","steps",steps));
            var saved=new LinkedHashMap<String,Object>();saved.put("verified",true);saved.put("request_id",job.toString());saved.put("owner_id","alice");
            saved.put("input_ref",input);saved.put("source_sha256",sourceSha);saved.put("record_id",record.toString());
            saved.put("read_id",read.toString());saved.put("analyzer","read:synthetic");saved.put("steps",steps);saved.put("artifact_sha256",ArtifactStore.sha(artifact));
            response.set(saved);
            var wrong=new LinkedHashMap<>(saved);wrong.put("read_id",UUID.randomUUID().toString());response.set(wrong);
            assertEquals(422,h.http("worker","POST",h.path(claim,"artifacts"),artifact,"X-Content-SHA256",ArtifactStore.sha(artifact)).code());
            assertEquals(409,h.http("alice","GET","/api/v1/requests/"+job+"/result",null).code());
            response.set(saved);UUID artifactId=h.stage(claim,artifact);
            assertEquals(200,h.complete(claim,artifactId).code());
            var result=h.http("alice","GET","/api/v1/requests/"+job+"/result",null);
            assertEquals(200,result.code());assertEquals(read.toString(),result.body().path("analysis").path("read_id").asText());
            assertEquals("recipe-steps-v1",h.http("alice","GET","/api/v1/requests/"+job,null).body().path("processing_kind").asText());
            assertEquals(404,h.http("bob","GET","/api/v1/requests/"+job+"/result",null).code());
            var uncertain=h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input,"result_kind","recipe-steps-v1","record_client_id","client-2"),"Idempotency-Key",UUID.randomUUID().toString());
            assertEquals(201,uncertain.code());UUID uncertainJob=UUID.fromString(uncertain.body().path("request_id").asText());
            var uncertainClaim=h.claim(uncertainJob);
            assertEquals(200,h.http("worker","POST",h.path(uncertainClaim,"fail")+"&code=recipe_process_uncertain",null).code());
            var uncertainStatus=h.http("alice","GET","/api/v1/requests/"+uncertainJob,null).body();
            assertEquals("recipe_process_uncertain",uncertainStatus.path("error").path("code").asText());
            assertFalse(uncertainStatus.path("error").path("retryable").asBoolean(true));
            assertEquals(0,uncertainStatus.path("allowed_actions").size());
        } finally {if(h.app!=null||h.pg!=null)h.stop();verifier.stop(0);}
    }
}
