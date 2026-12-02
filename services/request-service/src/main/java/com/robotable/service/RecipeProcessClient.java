package com.robotable.service;

import java.net.*;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;

/** Calls the app service's server-owned original-video reader. The returned bytes remain untrusted until verification. */
@Component
final class RecipeProcessClient {
    private final URI uri;
    private final String key;
    private final HttpClient http;
    @org.springframework.beans.factory.annotation.Autowired
    RecipeProcessClient(@Value("${service.recipe-process-url:}") String url,@Value("${service.internal-key:}") String key) {
        this(url.isBlank()?null:URI.create(url),key,HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build());
        if(uri!=null&&(!"http".equals(uri.getScheme())||!"127.0.0.1".equals(uri.getHost())
            ||!"/internal/v1/analysis/process".equals(uri.getPath())||uri.getRawQuery()!=null||uri.getRawUserInfo()!=null))
            throw new IllegalArgumentException("recipe process URL must be exact loopback address");
    }
    RecipeProcessClient(URI uri,String key,HttpClient http) {this.uri=uri;this.key=key;this.http=http;}
    boolean configured() {return uri!=null&&key!=null&&!key.isBlank();}
    int verifiedMaxDuration(int localEvidenceSeconds) {
        if(!configured()||localEvidenceSeconds<600)return 0;
        try {
            var request=HttpRequest.newBuilder(uri.resolve("capabilities")).timeout(Duration.ofSeconds(3))
                .header("X-Internal-Key",key).GET().build();
            var response=http.send(request,HttpResponse.BodyHandlers.ofByteArray());
            if(response.statusCode()!=200||response.body().length==0||response.body().length>4096)return 0;
            JsonNode cap=RecipeStepResult.parse(response.body());
            if(!cap.path("available").asBoolean(false)||!cap.path("original_verified").asBoolean(false)
                ||!cap.path("max_duration_s").isIntegralNumber())return 0;
            int supported=cap.path("max_duration_s").asInt(0);
            return supported>=600?Math.min(localEvidenceSeconds,supported):0;
        }catch(Exception e){return 0;}
    }
    byte[] process(Map<String,Object> job) throws Exception {
        if(!configured())throw new Problem(503,"recipe_processor_unavailable");
        byte[] body=MediaInputs.JSON.writeValueAsBytes(Map.of("request_id",job.get("request_id"),"owner_id",job.get("owner_id"),
            "input_ref",job.get("input_ref"),"source_sha256",job.get("source_sha256"),"record_client_id",job.get("record_client_id")));
        var request=HttpRequest.newBuilder(uri).timeout(Duration.ofHours(2)).header("X-Internal-Key",key)
            .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofByteArray(body)).build();
        var response=http.send(request,HttpResponse.BodyHandlers.ofByteArray());
        // S15P31E109-880: app-service read the video and it is not cooking; a final answer, not a failure to retry
        if(response.statusCode()==422&&"not_cooking".equals(response.headers().firstValue("X-Recipe-Reason").orElse("")))
            throw new Problem(422,"recipe_not_cooking");
        if(response.statusCode()!=200||response.body().length==0||response.body().length>1500000)
            throw new Problem(response.statusCode()==409?409:503,"recipe_process_failed");
        JsonNode result=RecipeStepResult.parse(response.body());
        if(!job.get("request_id").toString().equals(result.path("request_id").asText())
            ||!job.get("owner_id").equals(result.path("owner_id").asText())
            ||!job.get("input_ref").equals(result.path("input_ref").asText())
            ||!job.get("source_sha256").equals(result.path("source_sha256").asText())
            ||!result.path("artifact_sha256").asText().matches("[0-9a-f]{64}"))
            throw new Problem(422,"recipe_process_mismatch");
        byte[] artifact;
        try {artifact=Base64.getDecoder().decode(result.path("artifact_base64").asText());}
        catch(IllegalArgumentException e){throw new Problem(422,"recipe_process_mismatch");}
        if(artifact.length==0||artifact.length>1048576||!ArtifactStore.sha(artifact).equals(result.path("artifact_sha256").asText()))
            throw new Problem(422,"recipe_process_mismatch");
        JsonNode canonical=RecipeStepResult.parse(artifact);
        if(!job.get("request_id").toString().equals(canonical.path("source_request_id").asText())
            ||!job.get("input_ref").equals(canonical.path("input_ref").asText())
            ||!job.get("source_sha256").equals(canonical.path("source_sha256").asText())
            ||!result.path("record_id").equals(canonical.path("record_id"))
            ||!result.path("read_id").equals(canonical.path("read_id")))throw new Problem(422,"recipe_process_mismatch");
        return artifact;
    }
}
