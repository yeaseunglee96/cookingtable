package com.robotable.service;

import java.util.*;
import tools.jackson.databind.JsonNode;

/** Validate and serialize an explicit media-only domain. Never forward arbitrary worker JSON. */
final class MediaAnalysis {
    private static final tools.jackson.databind.json.JsonMapper STRICT=tools.jackson.databind.json.JsonMapper.builder()
        .enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();
    static Map<String,Object> validate(byte[] bytes,MediaInputs.Input source) {
        try {
            JsonNode n=STRICT.readTree(bytes);
            exact(n,"schema_version","kind","source","media","decode","metrics","limits","model_calls");
            if(!n.path("schema_version").asText().equals("robotable.media-analysis.v1")||!n.path("kind").asText().equals("media-analysis-only")
                ||!n.path("model_calls").isIntegralNumber()||n.path("model_calls").asInt(-1)!=0)throw new Problem(422,"invalid_media_result");
            JsonNode s=n.path("source");
            exact(s,"input_ref","sha256","size_bytes");
            if(!s.path("input_ref").asText().equals("media:"+source.id())||!s.path("sha256").asText().equals(source.sha())||!s.path("size_bytes").isIntegralNumber()||s.path("size_bytes").asLong(-1)!=source.bytes())
                throw new Problem(422,"media_result_source_mismatch");
            JsonNode m=n.path("media"),expected=MediaInputs.JSON.readTree(source.media());
            exact(m,"duration_s","frame_rate","width_px","height_px","video_codec");
            for(String key:List.of("width_px","height_px","video_codec"))if(!m.path(key).equals(expected.path(key)))throw new Problem(422,"media_result_source_mismatch");
            double duration=finite(m,"duration_s"),fps=finite(m,"frame_rate");
            if(Math.abs(duration-expected.path("duration_s").asDouble())>0.1||Math.abs(fps-expected.path("frame_rate").asDouble())>0.1)throw new Problem(422,"media_result_source_mismatch");
            JsonNode d=n.path("decode");long frames=d.path("frames_decoded").asLong(-1),count=d.path("output_bytes").asLong(-1);
            exact(d,"frames_decoded","output_bytes","output_sha256","first_pts_s","last_pts_s");
            String hash=d.path("output_sha256").asText();
            if(!d.path("frames_decoded").isIntegralNumber()||!d.path("output_bytes").isIntegralNumber()||frames<1||frames>120||count!=frames*64*64*3||!hash.matches("[a-f0-9]{64}"))throw new Problem(422,"invalid_media_result");
            JsonNode metric=n.path("metrics");double probe=finite(metric,"probe_wall_s"),decode=finite(metric,"decode_wall_s"),wall=finite(metric,"process_wall_s");
            exact(metric,"probe_wall_s","decode_wall_s","process_wall_s");
            if(wall>35||probe>wall+0.01||decode>wall+0.01)throw new Problem(422,"invalid_media_result");
            JsonNode limits=n.path("limits");exact(limits,"max_wall_s","max_decode_frames","max_decode_span_s","threads");
            for(String key:List.of("max_wall_s","max_decode_frames","max_decode_span_s","threads"))if(!limits.path(key).isIntegralNumber())throw new Problem(422,"invalid_media_result");
            if(limits.path("max_wall_s").asInt()!=30||limits.path("max_decode_frames").asInt()!=120||limits.path("max_decode_span_s").asInt()!=5||limits.path("threads").asInt()!=1)throw new Problem(422,"invalid_media_result");
            var decodeSafe=new LinkedHashMap<String,Object>();decodeSafe.put("frames_decoded",frames);decodeSafe.put("output_bytes",count);decodeSafe.put("output_sha256",hash);
            for(String key:List.of("first_pts_s","last_pts_s")){JsonNode p=d.path(key);if(!p.isNull()&&!p.isNumber())throw new Problem(422,"invalid_media_result");decodeSafe.put(key,p.isNumber()?finite(d,key):null);}
            var result=new LinkedHashMap<String,Object>();result.put("schema_version","robotable.media-analysis.v1");result.put("kind","media-analysis-only");
            result.put("source",Map.of("input_ref","media:"+source.id(),"sha256",source.sha(),"size_bytes",source.bytes()));
            result.put("media",Map.of("duration_s",duration,"frame_rate",fps,"width_px",m.path("width_px").asInt(),"height_px",m.path("height_px").asInt(),"video_codec",m.path("video_codec").asText()));
            result.put("decode",decodeSafe);result.put("metrics",Map.of("probe_wall_s",probe,"decode_wall_s",decode,"process_wall_s",wall));
            result.put("limits",Map.of("max_wall_s",30,"max_decode_frames",120,"max_decode_span_s",5,"threads",1));result.put("model_calls",0);
            return result;
        } catch(Problem e){throw e;}catch(Exception e){throw new Problem(422,"invalid_media_result");}
    }
    private static void exact(JsonNode node,String...keys) {
        // Reject rather than discard unknown fields: the original hash-verified bytes are downloadable.
        if(!node.isObject()||node.size()!=keys.length)throw new Problem(422,"invalid_media_result");
        for(String key:keys)if(!node.has(key))throw new Problem(422,"invalid_media_result");
    }
    private static double finite(JsonNode n,String key){JsonNode v=n.path(key);double x=v.asDouble(-1);if(!v.isNumber()||!Double.isFinite(x)||x<0)throw new Problem(422,"invalid_media_result");return x;}
}
