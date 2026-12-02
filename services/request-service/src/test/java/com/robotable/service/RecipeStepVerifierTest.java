package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;

class RecipeStepVerifierTest {
    final UUID requestId=UUID.randomUUID(),uploadId=UUID.randomUUID(),readId=UUID.randomUUID(),recordId=UUID.randomUUID();
    final String owner=UUID.randomUUID().toString(),sourceSha="a".repeat(64);
    MediaInputs.Input source() {return new MediaInputs.Input(uploadId,owner,sourceSha,100,"finalized",Instant.now().plusSeconds(600),false,
        "{\"duration_s\":20}",0.0,0.0,"parts",false);}
    byte[] result(String record,String read) throws Exception {return MediaInputs.JSON.writeValueAsBytes(Map.of(
        "schema_version","robotable.recipe-steps.v1","kind","recipe-steps-v1","source_request_id",requestId.toString(),
        "input_ref","media:"+uploadId,"source_sha256",sourceSha,"record_id",record,"read_id",read,"analyzer","read:synthetic",
        "steps",List.of(Map.of("label","볶기","start_s",0,"end_s",10))));}
    @Test void authenticatedSavedDraftMustMatchOwnerSourceReadAndExactSteps() throws Exception {
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        var reply=new java.util.concurrent.atomic.AtomicReference<Map<String,Object>>();
        server.createContext("/internal/v1/analysis/verify",exchange -> {
            byte[] received=exchange.getRequestBody().readAllBytes();
            JsonNode request=MediaInputs.JSON.readTree(received);
            if(!"shared-secret".equals(exchange.getRequestHeaders().getFirst("X-Internal-Key"))
                ||!owner.equals(request.path("owner_id").asText())||!sourceSha.equals(request.path("source_sha256").asText())) {
                exchange.sendResponseHeaders(401,-1);exchange.close();return;
            }
            byte[] bytes=MediaInputs.JSON.writeValueAsBytes(reply.get());
            exchange.getResponseHeaders().set("Content-Type","application/json");exchange.sendResponseHeaders(200,bytes.length);
            exchange.getResponseBody().write(bytes);exchange.close();
        });
        server.start();
        try {
            byte[] bytes=result(recordId.toString(),readId.toString());String artifactSha=ArtifactStore.sha(bytes);
            var saved=new LinkedHashMap<String,Object>();saved.put("verified",true);saved.put("request_id",requestId.toString());
            saved.put("owner_id",owner);saved.put("input_ref","media:"+uploadId);saved.put("source_sha256",sourceSha);
            saved.put("record_id",recordId.toString());saved.put("read_id",readId.toString());saved.put("analyzer","read:synthetic");
            saved.put("steps",List.of(Map.of("label","볶기","start_s",0,"end_s",10)));saved.put("artifact_sha256",artifactSha);
            reply.set(saved);
            var verifier=new RecipeStepVerifier(URI.create("http://127.0.0.1:"+server.getAddress().getPort()+"/internal/v1/analysis/verify"),"shared-secret",HttpClient.newHttpClient());
            JsonNode claimed=RecipeStepResult.parse(bytes);
            assertEquals("recipe-steps-v1",RecipeStepResult.validate(bytes,requestId,source(),verifier.verify(requestId,owner,source(),artifactSha,claimed)).get("kind"));
            var wrongOwner=new LinkedHashMap<>(saved);wrongOwner.put("owner_id",UUID.randomUUID().toString());reply.set(wrongOwner);
            assertEquals("recipe_result_not_verified",assertThrows(Problem.class,()->verifier.verify(requestId,owner,source(),artifactSha,claimed)).code);
            var wrongVideo=new LinkedHashMap<>(saved);wrongVideo.put("source_sha256","b".repeat(64));reply.set(wrongVideo);
            assertEquals("recipe_result_not_verified",assertThrows(Problem.class,()->RecipeStepResult.validate(bytes,requestId,source(),verifier.verify(requestId,owner,source(),artifactSha,claimed))).code);
            var wrongRead=new LinkedHashMap<>(saved);wrongRead.put("read_id",UUID.randomUUID().toString());reply.set(wrongRead);
            assertEquals("recipe_result_not_verified",assertThrows(Problem.class,()->RecipeStepResult.validate(bytes,requestId,source(),verifier.verify(requestId,owner,source(),artifactSha,claimed))).code);
            var notSaved=new LinkedHashMap<>(saved);notSaved.put("steps",List.of(Map.of("label","위조 단계","start_s",0,"end_s",10)));reply.set(notSaved);
            assertEquals("recipe_result_not_verified",assertThrows(Problem.class,()->RecipeStepResult.validate(bytes,requestId,source(),verifier.verify(requestId,owner,source(),artifactSha,claimed))).code);
            reply.set(saved);var badKey=new RecipeStepVerifier(URI.create("http://127.0.0.1:"+server.getAddress().getPort()+"/internal/v1/analysis/verify"),"wrong",HttpClient.newHttpClient());
            assertEquals("recipe_result_not_verified",assertThrows(Problem.class,()->badKey.verify(requestId,owner,source(),artifactSha,claimed)).code);
        } finally {server.stop(0);}
    }
}
