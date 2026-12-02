package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;

/** A queued recipe is processed and published without a phone timer or paid model. */
class RecipeProcessJobIntegrationTest {
    @Test void automaticClaimProcessVerificationPublicationAndNotificationOutbox() throws Exception {
        String key="synthetic-internal-key";UUID upload=UUID.randomUUID(),record=UUID.randomUUID(),read=UUID.randomUUID();
        String sourceSha="a".repeat(64),input="media:"+upload;
        var saved=new AtomicReference<Map<String,Object>>();var h=new ServiceIntegrationTest();
        HttpServer app=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        app.createContext("/internal/v1/analysis/process",exchange -> {
            try {
                if(!key.equals(exchange.getRequestHeaders().getFirst("X-Internal-Key")))throw new IllegalStateException("bad key");
                JsonNode job=MediaInputs.JSON.readTree(exchange.getRequestBody().readAllBytes());
                UUID id=UUID.fromString(job.path("request_id").asText());
                var proof=HttpRequest.newBuilder(URI.create(h.base+"/internal/v1/delivery/jobs/"+id)).header("X-Internal-Key",key).GET().build();
                var checked=HttpClient.newHttpClient().send(proof,HttpResponse.BodyHandlers.ofByteArray());
                if(checked.statusCode()!=200||!MediaInputs.JSON.readTree(checked.body()).path("owner_id").asText().equals(job.path("owner_id").asText()))
                    throw new IllegalStateException("job proof failed");
                var steps=List.of(Map.of("label","볶기","start_s",0,"end_s",10));
                byte[] artifact=MediaInputs.JSON.writeValueAsBytes(Map.of("schema_version","robotable.recipe-steps.v1","kind","recipe-steps-v1",
                    "source_request_id",id,"input_ref",input,"source_sha256",sourceSha,"record_id",record,"read_id",read,
                    "analyzer","read:synthetic","steps",steps));
                String sha=ArtifactStore.sha(artifact);
                var verified=new LinkedHashMap<String,Object>();verified.put("verified",true);verified.put("request_id",id);
                verified.put("owner_id","alice");verified.put("input_ref",input);verified.put("source_sha256",sourceSha);
                verified.put("record_id",record);verified.put("read_id",read);verified.put("artifact_sha256",sha);
                verified.put("analyzer","read:synthetic");verified.put("steps",steps);saved.set(verified);
                var out=new LinkedHashMap<>(verified);out.remove("verified");out.put("artifact_base64",Base64.getEncoder().encodeToString(artifact));
                byte[] bytes=MediaInputs.JSON.writeValueAsBytes(out);exchange.getResponseHeaders().set("Content-Type","application/json");
                exchange.sendResponseHeaders(200,bytes.length);exchange.getResponseBody().write(bytes);
            } catch(Exception e) {exchange.sendResponseHeaders(500,-1);} finally {exchange.close();}
        });
        app.createContext("/internal/v1/analysis/verify",exchange -> {
            try {byte[] bytes=MediaInputs.JSON.writeValueAsBytes(saved.get());exchange.getResponseHeaders().set("Content-Type","application/json");
                exchange.sendResponseHeaders(200,bytes.length);exchange.getResponseBody().write(bytes);
            } catch(Exception e) {exchange.sendResponseHeaders(500,-1);} finally {exchange.close();}
        });app.start();
        h.extra.add("--service.recipe-steps-enabled=true");h.extra.add("--service.recipe-auto-enabled=true");
        h.extra.add("--service.recipe-process-url=http://127.0.0.1:"+app.getAddress().getPort()+"/internal/v1/analysis/process");
        h.extra.add("--service.recipe-verifier-url=http://127.0.0.1:"+app.getAddress().getPort()+"/internal/v1/analysis/verify");
        h.extra.add("--service.internal-key="+key);
        try {
            h.start();
            h.db.update("INSERT INTO robotable_service.media_input(id,owner_id,sha256,size_bytes,state,expires_at,finalized_at,media_json,storage_kind) VALUES (?,?,?,100,'finalized',clock_timestamp()+interval '10 minutes',clock_timestamp(),?,'parts')",
                upload,"alice",sourceSha,"{\"duration_s\":20,\"frame_rate\":1,\"width_px\":160,\"height_px\":90,\"video_codec\":\"h264\"}");
            var cap=h.http("alice","GET","/api/v1/capabilities",null).body();
            assertFalse(cap.path("recipe_steps_available").asBoolean());
            assertEquals(0,cap.path("recipe_steps_verified_max_duration_s").asInt());
            UUID device=UUID.randomUUID();assertEquals(200,h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,
                Map.of("expo_token","ExpoPushToken[abcdefghijklmnop]","platform","android")).code());
            var created=h.http("alice","POST","/api/v1/requests",Map.of("input_ref",input,"result_kind","recipe-steps-v1","record_client_id","client-1"),"Idempotency-Key","recipe-auto-1");
            assertEquals(201,created.code(),String.valueOf(created.body()));UUID job=UUID.fromString(created.body().path("request_id").asText());
            JsonNode status=null;long deadline=System.currentTimeMillis()+15000;
            while(System.currentTimeMillis()<deadline) {
                status=h.http("alice","GET","/api/v1/requests/"+job,null).body();
                if("succeeded".equals(status.path("state").asText())||"failed".equals(status.path("state").asText()))break;
                Thread.sleep(200);
            }
            assertEquals("succeeded",status.path("state").asText(),String.valueOf(status));
            assertEquals(read.toString(),status.path("result").path("analysis").path("read_id").asText());
            assertEquals(1,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_outbox WHERE request_id=? AND state='pending'",Integer.class,job));
            assertEquals(404,h.http("bob","GET","/api/v1/requests/"+job+"/result",null).code());
        } finally {if(h.app!=null||h.pg!=null)h.stop();app.stop(0);}
    }
}
