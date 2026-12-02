package com.robotable.service;

import java.net.*;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;

/** Server-to-server read-back of the app service's saved, source-bound step draft. */
@Component
final class RecipeStepVerifier {
    private final URI uri;
    private final String key;
    private final HttpClient http;
    @org.springframework.beans.factory.annotation.Autowired
    RecipeStepVerifier(@Value("${service.recipe-verifier-url:}") String url,
                       @Value("${service.internal-key:}") String key) {
        this(url.isBlank()?null:URI.create(url),key,HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build());
        if(uri!=null && (!"http".equals(uri.getScheme())||!"127.0.0.1".equals(uri.getHost())
            ||!"/internal/v1/analysis/verify".equals(uri.getPath())||uri.getRawQuery()!=null||uri.getRawUserInfo()!=null))
            throw new IllegalArgumentException("recipe verifier must be an exact loopback URL");
    }
    RecipeStepVerifier(URI uri,String key,HttpClient http) {this.uri=uri;this.key=key;this.http=http;}
    boolean configured() {return uri!=null&&key!=null&&!key.isBlank();}
    JsonNode verify(UUID requestId,String owner,MediaInputs.Input source,String artifactSha,JsonNode claimed) {
        if(!configured())throw new Problem(503,"recipe_verifier_unavailable");
        try {
            byte[] body=MediaInputs.JSON.writeValueAsBytes(Map.of("request_id",requestId,"owner_id",owner,
                "input_ref","media:"+source.id(),"source_sha256",source.sha(),
                "record_id",claimed.path("record_id").asText(),"read_id",claimed.path("read_id").asText(),"artifact_sha256",artifactSha));
            var request=HttpRequest.newBuilder(uri).timeout(Duration.ofSeconds(5)).header("X-Internal-Key",key)
                .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofByteArray(body)).build();
            var response=http.send(request,HttpResponse.BodyHandlers.ofByteArray());
            if(response.statusCode()!=200||response.body().length==0||response.body().length>65536)
                throw new Problem(422,"recipe_result_not_verified");
            JsonNode verified=RecipeStepResult.parse(response.body());
            if(!owner.equals(verified.path("owner_id").asText()))throw new Problem(422,"recipe_result_not_verified");
            if(!artifactSha.equals(verified.path("artifact_sha256").asText()))throw new Problem(422,"recipe_result_not_verified");
            return verified;
        }catch(Problem e){throw e;}catch(Exception e){throw new Problem(503,"recipe_verifier_unavailable");}
    }
}
