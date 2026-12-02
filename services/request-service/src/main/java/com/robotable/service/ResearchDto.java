package com.robotable.service;

import java.time.Instant;
import java.util.*;
import java.util.regex.Pattern;
import tools.jackson.databind.*;
import tools.jackson.databind.json.JsonMapper;

/** Closed domain records; no arbitrary producer maps, filesystem paths, raw receipts or HTML. */
final class ResearchDto {
    static final JsonMapper JSON=JsonMapper.builder()
        .enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
        .enable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES).build();
    record Ingest(String campaign_key,Observation observation) {}
    record Observation(String schema_version,String scope,Instant observed_at,Instant source_updated_at,Current current,List<Group> groups,
        @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
        List<MetricComparisons.Pair> metric_comparisons) {}
    record Current(String task_key,String question,String why,String stage,String status,String hypothesis,String latest_result,String next_attempt) {}
    record Group(String comparison_group_id,Conditions conditions,List<Run> runs,Boolean comparison_eligible) {}
    record Conditions(Integer sources,Integer clips,String label_trust,String split,Double sampling_fps,
        Double core_seconds,Double context_seconds,Boolean quality_comparable_to_contextual107,String labels,
        String provider_actual_model,String requested_model,String requested_thinking,List<String> source_sha256s,
        Versions versions,String metric_scope,String population_id,String dataset_version,String label_version,
        String exposure,String sampling,String model,String thinking_level,String metric_version,String code_version,String timing_scope) {}
    record Versions(String dataset_sha256,String label_sha256,String code_sha,String evaluation_code_sha,
        String config_sha256,String prompt_sha256,String requested_model,String requested_thinking,
        String actual_model,String identity_source,String identity_evidence_sha256,String model_kind) {}
    record Config(Double sampling_fps,Integer max_frames,Double max_wall_s,Integer threads,Integer frame_width_px,
        Integer frame_height_px,Double core_seconds,Double context_seconds,Double threshold,Integer top_k,Long seed) {}
    record Run(String run_id,String state,Instant updated_at,String method,Metric quality,Metric latency,Cost cost,
        String label_trust,Resources resources,List<Ref> source_refs,Versions versions,Config config,List<Metric> metrics) {}
    record Metric(String name,Double value,String unit,String scope,Long population_size,String denominator,String source) {}
    record Resources(Double cpu_percent,Double gpu_percent,Long memory_bytes) {}
    record Cost(Long new_model_calls,Long new_direct_api_calls,Double amount,String currency,Double billing,
        Boolean raw_historical_usage_available,Boolean raw_usage_normalized,Boolean cli_raw_counters_preserved,
        String semantics,List<Counter> raw_counters) {}
    record Counter(String name,Long value,String unit,String scope,Ref evidence) {}
    record Ref(String kind,String sha256) {}
    record Feedback(String area,String observation,Integer rating,Boolean context_blind,String reviewer_type,Ref evidence) {}
    record Draft(UUID campaign_id,String schema_version,String draft_key,String source_sha256,Double duration_s,
        Double sampling_fps,String draft_state,Boolean human_reviewed,Boolean independent_quality_evaluation,
        String requested_model,String requested_thinking,String provider_actual_model,Ref provenance,List<Frame> frames) {}
    record Frame(Integer sample_index,String frame_sha256,Double target_time_s,Long original_pts,
        Double original_pts_time_s,String label,String description,String image_read_receipt_sha256) {}
    private static final Pattern PRIVATE=Pattern.compile("(?i)(?:[a-z]:[\\\\/]|file://|\\\\\\\\[^\\s]+|(?:^|\\s)/(?:Users|home|tmp|private|etc|var|root|mnt)/|-----BEGIN [A-Z ]*KEY-----|\\bBearer\\s+[^\\s]+|\\b(?:api_key|password|access_token)\\s*[:=])");
    static <T>T parse(byte[] raw,Class<T> type){try{return JSON.readValue(raw,type);}catch(Exception e){throw new Problem(400,"invalid_research_payload");}}
    static String json(Object value){return JSON.writeValueAsString(value);}
    static void privacy(Object value){walk(JSON.valueToTree(value));}
    private static void walk(JsonNode n){
        if(n.isTextual()&&(n.asText().length()>4000||PRIVATE.matcher(n.asText()).find()))throw new Problem(422,"private_research_content");
        if(n.isObject()||n.isArray())for(JsonNode child:n)walk(child);
    }
    static void text(String s,int max){if(s==null||s.isBlank()||s.length()>max)throw new Problem(422,"invalid_research_field");}
    static void slug(String s){if(s==null||!s.matches("[A-Za-z0-9._:-]{1,128}"))throw new Problem(422,"invalid_research_identity");}
    static void hash(String s){if(s==null||!s.matches("[a-f0-9]{64}"))throw new Problem(422,"invalid_research_hash");}
    static void optionalHash(String s){if(s!=null)hash(s);}
    static void nonnegative(Number n){if(n!=null&&(!Double.isFinite(n.doubleValue())||n.doubleValue()<0))throw new Problem(422,"invalid_research_number");}
    static void ref(Ref r){if(r!=null){text(r.kind,64);hash(r.sha256);}}
    static void versions(Versions v){if(v==null)return;
        for(String s:Arrays.asList(v.dataset_sha256,v.label_sha256,v.config_sha256,v.prompt_sha256,v.identity_evidence_sha256))optionalHash(s);
        for(String s:Arrays.asList(v.code_sha,v.evaluation_code_sha))if(s!=null&&!s.matches("[a-f0-9]{40}|[a-f0-9]{64}"))throw new Problem(422,"invalid_research_hash");
        if(v.actual_model!=null&&(!"provider-receipt".equals(v.identity_source)||v.identity_evidence_sha256==null))throw new Problem(422,"unverified_actual_model");
    }
    static boolean eligible(Conditions c){
        if(c==null||c.versions==null)return false;Versions v=c.versions;
        return c.source_sha256s!=null&&!c.source_sha256s.isEmpty()&&c.label_trust!=null&&!c.label_trust.isBlank()&&c.split!=null&&!c.split.isBlank()&&c.sampling_fps!=null&&c.sampling_fps>0&&c.metric_scope!=null&&!c.metric_scope.isBlank()&&c.population_id!=null&&!c.population_id.isBlank()
            &&v.dataset_sha256!=null&&v.label_sha256!=null&&v.code_sha!=null&&v.evaluation_code_sha!=null&&v.config_sha256!=null
            &&("none".equals(v.model_kind)||(v.actual_model!=null&&v.requested_thinking!=null));
    }
    static boolean eligible(Group g){return !Boolean.FALSE.equals(g.comparison_eligible)&&eligible(g.conditions);}
    static void metric(Metric m){if(m==null)return;text(m.unit,64);text(m.scope,1000);nonnegative(m.population_size);
        if(m.name!=null)slug(m.name);if(m.source!=null&&!m.source.matches("sha256:[a-f0-9]{64}"))throw new Problem(422,"invalid_research_evidence");if(m.value!=null&&!Double.isFinite(m.value))throw new Problem(422,"invalid_research_number");
        if("fraction".equals(m.unit)&&m.value!=null&&(m.value<0||m.value>1))throw new Problem(422,"invalid_research_number");}
    static void validate(Ingest data){
        if(data==null||data.observation==null)throw new Problem(422,"invalid_research_payload");slug(data.campaign_key);Observation o=data.observation;
        if(!"1.0".equals(o.schema_version)||!"research-observation".equals(o.scope)||o.current==null||o.groups==null||o.groups.size()>32)throw new Problem(422,"invalid_research_payload");
        Current c=o.current;text(c.task_key,64);text(c.question,2000);text(c.why,2000);text(c.stage,200);text(c.status,64);text(c.hypothesis,2000);text(c.latest_result,4000);text(c.next_attempt,2000);
        Set<String> groups=new HashSet<>(),runs=new HashSet<>();int count=0;
        for(Group g:o.groups){if(g==null)throw new Problem(422,"invalid_research_group");slug(g.comparison_group_id);if(!groups.add(g.comparison_group_id)||g.conditions==null||g.runs==null)throw new Problem(422,"invalid_research_group");
            Conditions cond=g.conditions;nonnegative(cond.sources);nonnegative(cond.clips);nonnegative(cond.sampling_fps);nonnegative(cond.core_seconds);nonnegative(cond.context_seconds);versions(cond.versions);
            if(cond.source_sha256s!=null){if(cond.source_sha256s.size()>256)throw new Problem(413,"research_capacity");cond.source_sha256s.forEach(ResearchDto::hash);}
            for(Run run:g.runs){if(run==null||run.run_id==null||!run.run_id.matches("[A-Za-z0-9._:/-]{1,128}"))throw new Problem(422,"invalid_research_run");if(++count>128)throw new Problem(413,"research_capacity");text(run.state,96);text(run.method,300);if(!runs.add(run.run_id))throw new Problem(422,"duplicate_research_run");versions(run.versions);
                metric(run.quality);metric(run.latency);if(run.metrics!=null){if(run.metrics.size()>16)throw new Problem(413,"research_capacity");Set<String> names=new HashSet<>();for(Metric m:run.metrics){if(m==null)throw new Problem(422,"invalid_research_metric");metric(m);slug(m.name);if(!names.add(m.name)||List.of("quality","latency").contains(m.name))throw new Problem(422,"duplicate_research_metric");}}
                if(run.source_refs!=null){if(run.source_refs.size()>32)throw new Problem(413,"research_capacity");for(Ref source:run.source_refs){if(source==null)throw new Problem(422,"invalid_research_evidence");ref(source);}}
                if(run.cost!=null){Cost cost=run.cost;nonnegative(cost.new_model_calls);nonnegative(cost.new_direct_api_calls);nonnegative(cost.amount);nonnegative(cost.billing);
                    if(cost.semantics!=null&&!List.of("per-request","cumulative-session","unavailable","reported").contains(cost.semantics))throw new Problem(422,"invalid_usage_scope");
                    if(cost.raw_counters!=null){if(cost.raw_counters.size()>32)throw new Problem(413,"research_capacity");for(Counter x:cost.raw_counters){if(x==null)throw new Problem(422,"invalid_usage_scope");text(x.name,64);nonnegative(x.value);text(x.unit,32);text(x.scope,200);ref(x.evidence);}}}
                if(run.resources!=null){nonnegative(run.resources.cpu_percent);nonnegative(run.resources.gpu_percent);nonnegative(run.resources.memory_bytes);}
                if(run.config!=null){Config cfg=run.config;nonnegative(cfg.sampling_fps);nonnegative(cfg.max_frames);nonnegative(cfg.max_wall_s);nonnegative(cfg.threads);nonnegative(cfg.frame_width_px);nonnegative(cfg.frame_height_px);nonnegative(cfg.core_seconds);nonnegative(cfg.context_seconds);nonnegative(cfg.threshold);nonnegative(cfg.top_k);}
            }
        }
        MetricComparisons.validate(o);
        privacy(data);
    }
    static void validate(Draft d){
        if(d==null||d.campaign_id==null||!"robotable.contextual-ai-draft.v1".equals(d.schema_version)||!Boolean.FALSE.equals(d.human_reviewed)||!Boolean.FALSE.equals(d.independent_quality_evaluation))throw new Problem(422,"invalid_research_draft");
        slug(d.draft_key);hash(d.source_sha256);if(d.duration_s==null||!Double.isFinite(d.duration_s)||d.duration_s<=0||d.duration_s>600||d.sampling_fps==null||d.sampling_fps!=1.0||d.draft_state==null||!List.of("partial","complete").contains(d.draft_state)||d.frames==null||d.frames.isEmpty()||d.frames.size()>600)throw new Problem(422,"invalid_research_draft");
        int expected=(int)Math.ceil(d.duration_s);if(d.frames.size()>expected||("complete".equals(d.draft_state)&&d.frames.size()!=expected))throw new Problem(422,"invalid_draft_coverage");
        int previous=-1;double time=-1;
        for(Frame f:d.frames){if(f==null||f.sample_index==null||f.sample_index<=previous||f.sample_index>=expected||f.target_time_s==null||!Double.isFinite(f.target_time_s)||f.target_time_s<=time||Math.abs(f.target_time_s-f.sample_index)>0.001||f.target_time_s>=d.duration_s)throw new Problem(422,"invalid_draft_timeline");
            hash(f.frame_sha256);optionalHash(f.image_read_receipt_sha256);if(f.original_pts_time_s!=null&&!Double.isFinite(f.original_pts_time_s))throw new Problem(422,"invalid_draft_timeline");text(f.label,200);text(f.description,2000);previous=f.sample_index;time=f.target_time_s;}
        if("complete".equals(d.draft_state)&&d.frames.get(0).sample_index!=0)throw new Problem(422,"invalid_draft_coverage");
        // Actual provider identity requires separately verifiable identity evidence in a later domain version.
        if(d.provider_actual_model!=null)throw new Problem(422,"unverified_actual_model");ref(d.provenance);privacy(d);
    }
}
