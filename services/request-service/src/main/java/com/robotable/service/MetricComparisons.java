package com.robotable.service;

import static com.robotable.service.ResearchDto.*;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Saved-quality comparisons only. Treatments and provider reproduction are orthogonal to quality invariants. */
final class MetricComparisons {
    static final List<String> AXES=List.of("inputsethash","truthversion","split","evaluatorversion","tolerance","unit","denominator","scope");
    record Key(String group_id,String run_id) {}
    record Truth(String frozen_result_sha256,String exact_reference_subset_sha256) {}
    record Tolerance(Double value,String unit) {}
    record Denominator(Integer truth_boundary_count,String aggregation,String rule) {}
    record Invariants(String inputsethash,Truth truthversion,String split,String evaluatorversion,Tolerance tolerance,String unit,Denominator denominator,String scope) {}
    record Treatment(String method,String config,String model,String implementationcode,Integer candidate_count,String prediction_sha256) {}
    record Reproduction(Boolean metric_score_reproducible_from_pinned_outputs,String provider_actual_identity,Boolean inference_rerun_reproducibility,Boolean independent_generalization,Boolean causal_treatment_isolation) {}
    record Pair(String schema_version,String metric,Key left,Key right,List<String> invariant_axes,Invariants left_invariants,Invariants right_invariants,
        Treatment left_treatment,Treatment right_treatment,Double left_value,Double right_value,Boolean eligible,List<String> blocked_reasons,List<Ref> source_refs,Reproduction reproduction) {}
    record Verdict(boolean eligible,List<String> blocked_reasons) {}
    static void fail(){throw new Problem(422,"invalid_metric_comparison");}
    static void optionalText(String s,int max){if(s!=null)text(s,max);}
    static void identity(Key k){if(k==null)fail();slug(k.group_id());if(k.run_id()==null||!k.run_id().matches("[A-Za-z0-9._:/-]{1,128}"))fail();}
    static Map<Key,Run> index(Observation o){var runs=new HashMap<Key,Run>();for(Group g:o.groups())for(Run r:g.runs())if(runs.put(new Key(g.comparison_group_id(),r.run_id()),r)!=null)fail();return runs;}
    static void invariants(Invariants i){if(i==null)return;optionalHash(i.inputsethash());optionalHash(i.evaluatorversion());optionalText(i.split(),300);optionalText(i.unit(),64);optionalText(i.scope(),1000);
        if(i.truthversion()!=null){optionalHash(i.truthversion().frozen_result_sha256());optionalHash(i.truthversion().exact_reference_subset_sha256());}
        if(i.tolerance()!=null){nonnegative(i.tolerance().value());optionalText(i.tolerance().unit(),64);}
        if(i.denominator()!=null){nonnegative(i.denominator().truth_boundary_count());optionalText(i.denominator().aggregation(),200);optionalText(i.denominator().rule(),1000);}}
    static void treatment(Treatment t){if(t==null)return;optionalText(t.method(),300);optionalText(t.config(),1000);optionalText(t.model(),300);optionalText(t.implementationcode(),1000);nonnegative(t.candidate_count());optionalHash(t.prediction_sha256());}
    static List<Object> axes(Invariants i){if(i==null)return Arrays.asList(null,null,null,null,null,null,null,null);return Arrays.asList(i.inputsethash(),i.truthversion(),i.split(),i.evaluatorversion(),i.tolerance(),i.unit(),i.denominator(),i.scope());}
    static boolean known(Object x){if(x==null)return false;if(x instanceof Truth t)return t.frozen_result_sha256()!=null&&t.exact_reference_subset_sha256()!=null;if(x instanceof Tolerance t)return t.value()!=null&&t.unit()!=null;if(x instanceof Denominator d)return d.truth_boundary_count()!=null&&d.truth_boundary_count()>0&&d.aggregation()!=null&&d.rule()!=null;return true;}
    static void value(Double value,Run run){if(run==null||run.quality()==null||!Objects.equals(value,run.quality().value())||value!=null&&(!Double.isFinite(value)||value<0||value>1)||!"fraction".equals(run.quality().unit()))fail();}
    static Verdict verdict(Pair p,Map<Key,Run> runs){
        Run left=runs.get(p.left()),right=runs.get(p.right());value(p.left_value(),left);value(p.right_value(),right);
        var reasons=new ArrayList<String>();var a=axes(p.left_invariants());var b=axes(p.right_invariants());
        if(!"completed".equals(left.state())||!"completed".equals(right.state()))reasons.add("referenced_run_not_completed");
        for(int i=0;i<AXES.size();i++)if(!known(a.get(i))||!known(b.get(i))||!Objects.equals(a.get(i),b.get(i)))reasons.add("unknown_or_mismatched_"+AXES.get(i));
        if(p.left_value()==null||p.right_value()==null)reasons.add("unknown_quality_value");
        if(p.left_invariants()!=null&&p.left_invariants().tolerance()!=null&&p.left_invariants().tolerance().value()!=null&&(!Double.valueOf(3).equals(p.left_invariants().tolerance().value())||!"seconds".equals(p.left_invariants().tolerance().unit())))fail();
        if(p.left_invariants()!=null&&p.left_invariants().unit()!=null&&!"fraction".equals(p.left_invariants().unit()))fail();
        if(p.left_treatment()==null||p.left_treatment().prediction_sha256()==null||p.right_treatment()==null||p.right_treatment().prediction_sha256()==null)reasons.add("missing_prediction_evidence");
        if(p.reproduction()==null||!Boolean.TRUE.equals(p.reproduction().metric_score_reproducible_from_pinned_outputs()))reasons.add("score_reproduction_unverified");
        for(Run run:List.of(left,right))if(run.quality().source()==null||p.source_refs()==null||p.source_refs().stream().noneMatch(r->("sha256:"+r.sha256()).equals(run.quality().source())))if(!reasons.contains("missing_source_evidence"))reasons.add("missing_source_evidence");
        return new Verdict(reasons.isEmpty(),List.copyOf(reasons));
    }
    static void validate(Observation o){if(o.metric_comparisons()==null)return;if(o.metric_comparisons().size()>64)throw new Problem(413,"research_capacity");var runs=index(o);var pairs=new HashSet<String>();
        for(Pair p:o.metric_comparisons()){
            if(p==null||!"robotable.metric-comparison.v1".equals(p.schema_version())||!"boundary_f1_3s".equals(p.metric())||p.eligible()==null||p.blocked_reasons()==null||p.blocked_reasons().size()>16||!AXES.equals(p.invariant_axes()))fail();
            identity(p.left());identity(p.right());if(p.left().equals(p.right()))fail();String l=json(p.left()),r=json(p.right());if(!pairs.add(l.compareTo(r)<0?l+"|"+r:r+"|"+l))fail();
            invariants(p.left_invariants());invariants(p.right_invariants());treatment(p.left_treatment());treatment(p.right_treatment());for(String reason:p.blocked_reasons())text(reason,200);
            if(p.source_refs()!=null){if(p.source_refs().size()>16)fail();for(Ref ref:p.source_refs()){if(ref==null)fail();ref(ref);}}
            if(p.reproduction()!=null){optionalText(p.reproduction().provider_actual_identity(),300);if(!Boolean.FALSE.equals(p.reproduction().independent_generalization())||!Boolean.FALSE.equals(p.reproduction().causal_treatment_isolation()))fail();}
            Verdict v=verdict(p,runs);if(p.eligible()!=v.eligible())throw new Problem(422,"metric_eligibility_claim_mismatch");
        }
    }
    /** Resolve existing rows before ingest can create a group/run. Owner scope comes from the locked campaign. */
    static UUID resolve(JdbcTemplate db,UUID campaign,Key key){var rows=db.queryForList("SELECT r.id FROM robotable_service.research_run r JOIN robotable_service.research_comparison_group g ON g.id=r.group_id AND g.campaign_id=r.campaign_id WHERE r.campaign_id=? AND g.group_key=? AND r.run_key=?",UUID.class,campaign,key.group_id(),key.run_id());if(rows.size()!=1)throw new Problem(422,"metric_reference_not_existing");return rows.get(0);}
    static void bindExisting(JdbcTemplate db,UUID campaign,Observation o){if(o.metric_comparisons()==null)return;
        for(Pair p:o.metric_comparisons())for(Key key:List.of(p.left(),p.right())){
            UUID run=resolve(db,campaign,key);var rows=db.queryForList("SELECT m.value,m.unit FROM robotable_service.research_metric m JOIN robotable_service.research_run r ON r.id=m.run_id WHERE m.run_id=? AND m.observation_id=r.last_observation_id AND m.metric_name='quality'",run);
            Double expected=key.equals(p.left())?p.left_value():p.right_value();if(rows.size()!=1||!"fraction".equals(rows.get(0).get("unit"))||!Objects.equals(expected,rows.get(0).get("value")))throw new Problem(422,"metric_reference_value_mismatch");
            String prior=db.queryForObject("SELECT o.payload_json FROM robotable_service.research_run r JOIN robotable_service.research_observation o ON o.id=r.last_observation_id WHERE r.id=?",String.class,run);
            Run saved=index(parse(prior.getBytes(java.nio.charset.StandardCharsets.UTF_8),Observation.class)).get(key),submitted=index(o).get(key);
            if(saved==null||!"completed".equals(saved.state())||saved.quality()==null||!Objects.equals(saved.quality().source(),submitted.quality().source()))throw new Problem(422,"metric_reference_source_mismatch");
        }
    }
    static void store(JdbcTemplate db,UUID campaign,UUID observation,Observation o){if(o.metric_comparisons()==null)return;int n=0;for(Pair p:o.metric_comparisons())db.update("INSERT INTO robotable_service.research_metric_comparison(observation_id,pair_index,campaign_id,left_run_id,right_run_id,payload_json) VALUES (?,?,?,?,?,?)",observation,n++,campaign,resolve(db,campaign,p.left()),resolve(db,campaign,p.right()),json(p));}
    static List<Map<String,Object>> project(JdbcTemplate db,UUID observation,Observation o){if(o.metric_comparisons()==null)return null;
        var stored=db.queryForList("SELECT payload_json FROM robotable_service.research_metric_comparison WHERE observation_id=? ORDER BY pair_index",String.class,observation);if(stored.size()!=o.metric_comparisons().size())throw new Problem(503,"invalid_metric_projection");var runs=index(o);var out=new ArrayList<Map<String,Object>>();int n=0;
        for(Pair p:o.metric_comparisons()){if(!json(p).equals(stored.get(n++)))throw new Problem(503,"invalid_metric_projection");var v=verdict(p,runs);Map<String,Object> row=new LinkedHashMap<>();ResearchDto.JSON.valueToTree(p).properties().forEach(e->row.put(e.getKey(),e.getValue()));row.put("eligible",v.eligible());row.put("blocked_reasons",v.blocked_reasons());row.put("right_minus_left",v.eligible()?p.right_value()-p.left_value():null);out.add(row);}return out;
    }
}
