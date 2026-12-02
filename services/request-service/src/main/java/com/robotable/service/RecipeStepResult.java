package com.robotable.service;

import java.util.*;
import tools.jackson.databind.JsonNode;

/** A worker result is publishable only when the app service returns the same saved draft. */
final class RecipeStepResult {
    private static final tools.jackson.databind.json.JsonMapper STRICT=tools.jackson.databind.json.JsonMapper.builder()
        .enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();
    static JsonNode parse(byte[] bytes) {try {return STRICT.readTree(bytes);}catch(Exception e){throw new Problem(422,"invalid_recipe_result");}}
    static Map<String,Object> validate(byte[] bytes,UUID requestId,MediaInputs.Input source,JsonNode verified) {
        try {
            JsonNode n=parse(bytes);
            exact(n,"schema_version","kind","source_request_id","input_ref","source_sha256","record_id","read_id","analyzer","steps");
            if(!"robotable.recipe-steps.v1".equals(n.path("schema_version").asText())||!"recipe-steps-v1".equals(n.path("kind").asText())
                ||!requestId.toString().equals(n.path("source_request_id").asText())||!("media:"+source.id()).equals(n.path("input_ref").asText())
                ||!source.sha().equals(n.path("source_sha256").asText()))throw new Problem(422,"invalid_recipe_result");
            UUID.fromString(n.path("read_id").asText());UUID.fromString(n.path("record_id").asText());
            if(!n.path("analyzer").isTextual()||!n.path("analyzer").asText().startsWith("read:"))throw new Problem(422,"invalid_recipe_result");
            JsonNode steps=n.path("steps");
            if(!steps.isArray()||steps.isEmpty()||steps.size()>100)throw new Problem(422,"invalid_recipe_result");
            double last=0;
            for(JsonNode step:steps) {
                exact(step,"label","start_s","end_s");
                double start=finite(step,"start_s"),end=finite(step,"end_s");
                if(!step.path("label").isTextual()||step.path("label").asText().isBlank()||step.path("label").asText().length()>60
                    ||start<last||end<=start||end>sourceDuration(source)+1)throw new Problem(422,"invalid_recipe_result");
                last=end;
            }
            // All fields of the authenticated response must match the request and worker bytes. The app service
            // must construct this response from its saved binding and draft, never echo the posted values.
            exact(verified,"verified","request_id","owner_id","input_ref","source_sha256","record_id","read_id","analyzer","steps","artifact_sha256");
            if(!verified.path("verified").isBoolean()||!verified.path("verified").asBoolean()
                ||!requestId.toString().equals(verified.path("request_id").asText())
                ||!n.path("input_ref").equals(verified.path("input_ref"))||!n.path("source_sha256").equals(verified.path("source_sha256"))
                ||!n.path("record_id").equals(verified.path("record_id"))||!n.path("read_id").equals(verified.path("read_id"))
                ||!n.path("analyzer").equals(verified.path("analyzer"))||!steps.equals(verified.path("steps")))
                throw new Problem(422,"recipe_result_not_verified");
            return MediaInputs.JSON.convertValue(n,Map.class);
        }catch(Problem e){throw e;}catch(Exception e){throw new Problem(422,"invalid_recipe_result");}
    }
    private static double sourceDuration(MediaInputs.Input source) {return MediaInputs.JSON.readTree(source.media()).path("duration_s").asDouble();}
    private static double finite(JsonNode n,String key) {JsonNode v=n.path(key);double d=v.asDouble(-1);if(!v.isNumber()||!Double.isFinite(d)||d<0)throw new Problem(422,"invalid_recipe_result");return d;}
    private static void exact(JsonNode n,String...keys) {if(!n.isObject()||n.size()!=keys.length)throw new Problem(422,"invalid_recipe_result");for(String key:keys)if(!n.has(key))throw new Problem(422,"invalid_recipe_result");}
}
