package com.robotable.service;

import static com.robotable.service.ResearchDto.*;
import java.nio.charset.StandardCharsets;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Transactional owner registry; producer-reported observations never start a worker or model. */
@Service @DependsOn("serviceMigrations")
public class ResearchRegistry {
    final JdbcTemplate db;final TransactionTemplate tx;
    ResearchRegistry(DataSource ds,PlatformTransactionManager manager){db=new JdbcTemplate(ds);tx=new TransactionTemplate(manager);}
    static Timestamp time(Instant value){return value==null?null:Timestamp.from(value);}
    static String sha(String s){return ArtifactStore.sha(s.getBytes(StandardCharsets.UTF_8));}
    static void key(String value){if(value==null||!value.matches("[A-Za-z0-9._:-]{1,128}"))throw new Problem(400,"invalid_idempotency_key");}
    Map<String,Object> owned(String actor,UUID id,boolean lock){
        var rows=db.queryForList("SELECT * FROM robotable_service.research_campaign WHERE id=?"+(lock?" FOR UPDATE":""),id);
        if(rows.isEmpty()||!actor.equals(rows.get(0).get("owner_id")))throw new Problem(404,"not_found");return rows.get(0);
    }
    private List<Map<String,Object>> timestamps(List<Map<String,Object>> rows){for(var row:rows)row.replaceAll((k,v)->v instanceof Timestamp t?t.toInstant():v);return rows;}
    public List<Map<String,Object>> campaigns(String actor){return timestamps(db.queryForList("SELECT id,campaign_key,current_task_key,question,status,revision,created_at,updated_at FROM robotable_service.research_campaign WHERE owner_id=? ORDER BY updated_at DESC LIMIT 16",actor));}
    public Map<String,Object> ingest(String actor,String key,Ingest input){
        key(key);validate(input);String payload=json(input.observation()),digest=sha(json(input));
        if(payload.getBytes(StandardCharsets.UTF_8).length>262144)throw new Problem(413,"research_payload_too_large");
        return tx.execute(t->{
            db.queryForObject("SELECT pg_advisory_xact_lock(214)",Object.class); // Bounded metadata/quota serialization, not a worker lease.
            var old=db.queryForList("SELECT id FROM robotable_service.research_campaign WHERE owner_id=? AND campaign_key=?",UUID.class,actor,input.campaign_key());
            Current current=input.observation().current();UUID campaign=old.isEmpty()?UUID.randomUUID():old.get(0);
            if(old.isEmpty()){
                if(db.queryForObject("SELECT count(*) FROM robotable_service.research_campaign WHERE owner_id=?",Long.class,actor)>=16)throw new Problem(413,"research_capacity");
                db.update("INSERT INTO robotable_service.research_campaign(id,owner_id,campaign_key,question,why_text,stage,status,latest_result,next_attempt,current_task_key,revision) VALUES (?,?,?,?,?,?,?,?,?,?,0)",campaign,actor,input.campaign_key(),current.question(),current.why(),current.stage(),current.status(),current.latest_result(),current.next_attempt(),current.task_key());
            }
            owned(actor,campaign,true);
            var prior=db.queryForList("SELECT id,payload_sha256 FROM robotable_service.research_observation WHERE campaign_id=? AND idempotency_key=?",campaign,key);
            if(!prior.isEmpty()){
                if(!digest.equals(prior.get(0).get("payload_sha256")))throw new Problem(409,"idempotency_conflict");
                return Map.<String,Object>of("campaign_id",campaign,"observation_id",prior.get(0).get("id"),"replayed",true);
            }
            if(db.queryForObject("SELECT count(*) FROM robotable_service.research_observation WHERE campaign_id=?",Long.class,campaign)>=32)throw new Problem(413,"research_capacity");
            Timestamp latest=db.queryForObject("SELECT max(source_updated_at) FROM robotable_service.research_observation WHERE campaign_id=?",Timestamp.class,campaign);
            Instant producer=input.observation().source_updated_at();if(latest!=null&&producer!=null&&producer.isBefore(latest.toInstant()))throw new Problem(409,"stale_research_observation");
            MetricComparisons.bindExisting(db,campaign,input.observation());
            UUID observation=UUID.randomUUID();db.update("INSERT INTO robotable_service.research_observation(id,campaign_id,idempotency_key,payload_sha256,source_updated_at,payload_json) VALUES (?,?,?,?,?,?)",observation,campaign,key,digest,time(producer),payload);
            db.update("INSERT INTO robotable_service.research_hypothesis(id,campaign_id,statement_sha256,statement,observation_id) VALUES (?,?,?,?,?) ON CONFLICT(campaign_id,statement_sha256) DO NOTHING",UUID.randomUUID(),campaign,sha(current.hypothesis()),current.hypothesis(),observation);
            for(Group group:input.observation().groups())storeGroup(campaign,observation,group);
            MetricComparisons.store(db,campaign,observation,input.observation());
            db.update("UPDATE robotable_service.research_campaign SET question=?,why_text=?,stage=?,status=?,latest_result=?,next_attempt=?,current_task_key=?,revision=revision+1,updated_at=clock_timestamp() WHERE id=?",current.question(),current.why(),current.stage(),current.status(),current.latest_result(),current.next_attempt(),current.task_key(),campaign);
            return Map.<String,Object>of("campaign_id",campaign,"observation_id",observation,"replayed",false);
        });
    }
    private void storeGroup(UUID campaign,UUID observation,Group group){
        String conditions=json(group.conditions()),fingerprint=sha(conditions);var groups=db.queryForList("SELECT id,condition_fingerprint FROM robotable_service.research_comparison_group WHERE campaign_id=? AND group_key=?",campaign,group.comparison_group_id());
        UUID groupId=groups.isEmpty()?UUID.randomUUID():(UUID)groups.get(0).get("id");
        if(!groups.isEmpty()&&!fingerprint.equals(groups.get(0).get("condition_fingerprint")))throw new Problem(409,"comparison_condition_conflict");
        if(groups.isEmpty())db.update("INSERT INTO robotable_service.research_comparison_group(id,campaign_id,group_key,condition_fingerprint,conditions_json,comparison_eligible) VALUES (?,?,?,?,?,?)",groupId,campaign,group.comparison_group_id(),fingerprint,conditions,eligible(group));
        // This convenience flag describes the latest accepted report, like run state.
        // Immutable conditions and append-only observation bytes remain unchanged.
        else db.update("UPDATE robotable_service.research_comparison_group SET comparison_eligible=? WHERE id=?",eligible(group),groupId);
        for(Run run:group.runs()){
            String methodKey=sha(json(List.of(run.method(),run.config()==null?"unknown-config":run.config())));
            db.update("INSERT INTO robotable_service.research_method(method_key,name,config_json) VALUES (?,?,?) ON CONFLICT DO NOTHING",methodKey,run.method(),run.config()==null?null:json(run.config()));
            var previous=db.queryForList("SELECT id,group_id,method_key FROM robotable_service.research_run WHERE campaign_id=? AND run_key=?",campaign,run.run_id());
            UUID runId=previous.isEmpty()?UUID.randomUUID():(UUID)previous.get(0).get("id");
            if(!previous.isEmpty()&&(!groupId.equals(previous.get(0).get("group_id"))||!methodKey.equals(previous.get(0).get("method_key"))))throw new Problem(409,"research_run_provenance_conflict");
            if(previous.isEmpty())db.update("INSERT INTO robotable_service.research_run(id,campaign_id,group_id,run_key,method_key,state,source_updated_at,last_observation_id) VALUES (?,?,?,?,?,?,?,?)",runId,campaign,groupId,run.run_id(),methodKey,run.state(),time(run.updated_at()),observation);
            else db.update("UPDATE robotable_service.research_run SET state=?,source_updated_at=?,last_observation_id=? WHERE id=?",run.state(),time(run.updated_at()),observation,runId);
            storeVersions(runId,run.versions());storeVersions(runId,group.conditions().versions());
            storeMetric(runId,observation,"quality",run.quality());storeMetric(runId,observation,"latency",run.latency());
            if(run.metrics()!=null)for(Metric metric:run.metrics())storeMetric(runId,observation,metric.name(),metric);
            String semantics=run.cost()==null?"unavailable":run.cost().semantics()==null?"reported":run.cost().semantics();
            db.update("INSERT INTO robotable_service.research_usage(id,run_id,observation_id,semantics,payload_json) VALUES (?,?,?,?,?)",UUID.randomUUID(),runId,observation,semantics,json(run.cost()));
            db.update("INSERT INTO robotable_service.research_status_event(run_id,observation_id,reported_state,source_updated_at) VALUES (?,?,?,?)",runId,observation,run.state(),time(run.updated_at()));
            if(run.source_refs()!=null)for(Ref ref:run.source_refs())db.update("INSERT INTO robotable_service.research_evidence(id,run_id,observation_id,kind,sha256) VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",UUID.randomUUID(),runId,observation,ref.kind(),ref.sha256());
        }
    }
    private void storeVersions(UUID run,Versions version){if(version==null)return;
        var values=new LinkedHashMap<String,String>();values.put("dataset",version.dataset_sha256());values.put("label",version.label_sha256());values.put("code",version.code_sha());values.put("evaluation_code",version.evaluation_code_sha());values.put("config",version.config_sha256());values.put("prompt",version.prompt_sha256());values.put("identity_evidence",version.identity_evidence_sha256());
        values.forEach((kind,hash)->{if(hash!=null)db.update("INSERT INTO robotable_service.research_version(id,run_id,kind,sha) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",UUID.randomUUID(),run,kind,hash);});
    }
    private void storeMetric(UUID run,UUID observation,String name,Metric metric){if(metric==null)return;db.update("INSERT INTO robotable_service.research_metric(id,run_id,observation_id,metric_name,value,unit,scope,population_size) VALUES (?,?,?,?,?,?,?,?)",UUID.randomUUID(),run,observation,name,metric.value(),metric.unit(),metric.scope(),metric.population_size());}
    public Map<String,Object> observation(String actor,UUID campaign,boolean ops){
        return tx.execute(t->{
            if(!ops)owned(actor,campaign,false);
            var rows=campaign==null?db.queryForList("SELECT * FROM robotable_service.research_observation ORDER BY received_at DESC,id DESC LIMIT 1"):db.queryForList("SELECT * FROM robotable_service.research_observation WHERE campaign_id=? ORDER BY received_at DESC,id DESC LIMIT 1",campaign);
            var result=new LinkedHashMap<String,Object>();result.put("schema_version","1.0");result.put("scope","research-observation");result.put("observed_at",db.queryForObject("SELECT clock_timestamp()",Timestamp.class).toInstant());
            result.put("source_updated_at",null);result.put("current",null);result.put("groups",List.of());result.put("verification","producer-reported; typed schema/hash validated, not model identity/quality/human review");result.put("comparison_policy","No delta unless explicit complete condition fingerprint plus matching metric unit/scope/population; unknown never zero");
            if(rows.isEmpty())return result;var row=rows.get(0);Observation data;
            try{data=parse(((String)row.get("payload_json")).getBytes(StandardCharsets.UTF_8),Observation.class);validate(new Ingest("stored-observation",data));}catch(Problem e){throw new Problem(503,"invalid_research_projection");}
            result.put("campaign_id",row.get("campaign_id"));result.put("observation_id",row.get("id"));result.put("source_updated_at",data.source_updated_at());result.put("producer_observed_at",data.observed_at());result.put("source_received_at",((Timestamp)row.get("received_at")).toInstant());result.put("current",data.current());
            var groups=new ArrayList<Map<String,Object>>();for(Group group:data.groups()){
                var value=new LinkedHashMap<String,Object>();value.put("comparison_group_id",group.comparison_group_id());value.put("conditions",group.conditions());value.put("runs",group.runs());value.put("condition_fingerprint",sha(json(group.conditions())));value.put("comparison_eligible",eligible(group));groups.add(value);
            }result.put("groups",groups);result.put("feedback",feedbackRows((UUID)row.get("campaign_id")));
            var comparisons=MetricComparisons.project(db,(UUID)row.get("id"),data);if(comparisons!=null)result.put("metric_comparisons",comparisons);return result;
        });
    }
    public List<Map<String,Object>> runs(String actor,UUID campaign){owned(actor,campaign,false);return timestamps(db.queryForList("SELECT r.id,r.run_key,r.state,r.source_updated_at,g.group_key,g.condition_fingerprint,g.comparison_eligible,m.name AS method,m.config_json FROM robotable_service.research_run r JOIN robotable_service.research_comparison_group g ON g.id=r.group_id JOIN robotable_service.research_method m ON m.method_key=r.method_key WHERE r.campaign_id=? ORDER BY r.run_key LIMIT 128",campaign));}
    public List<Map<String,Object>> events(String actor,UUID run){
        var ids=db.queryForList("SELECT campaign_id FROM robotable_service.research_run WHERE id=?",UUID.class,run);if(ids.isEmpty())throw new Problem(404,"not_found");owned(actor,ids.get(0),false);
        return timestamps(db.queryForList("SELECT id,observation_id,reported_state,source_updated_at,received_at FROM robotable_service.research_status_event WHERE run_id=? ORDER BY id DESC LIMIT 100",run));
    }
    public Map<String,Object> feedback(String actor,UUID campaign,String key,Feedback feedback){key(key);if(feedback==null||feedback.reviewer_type()==null)throw new Problem(422,"invalid_feedback");text(feedback.area(),32);text(feedback.observation(),2000);if(!List.of("reader","ops","b2c","api").contains(feedback.area())||!List.of("human","agent","unknown").contains(feedback.reviewer_type())||feedback.rating()!=null&&(feedback.rating()<1||feedback.rating()>5))throw new Problem(422,"invalid_feedback");ref(feedback.evidence());privacy(feedback);
        return tx.execute(t->{owned(actor,campaign,true);String payload=json(feedback),digest=sha(payload);var old=db.queryForList("SELECT id,payload_sha256 FROM robotable_service.research_feedback WHERE campaign_id=? AND author_id=? AND idempotency_key=?",campaign,actor,key);
            if(!old.isEmpty()){if(!digest.equals(old.get(0).get("payload_sha256")))throw new Problem(409,"idempotency_conflict");return Map.<String,Object>of("feedback_id",old.get(0).get("id"),"replayed",true);}
            if(db.queryForObject("SELECT count(*) FROM robotable_service.research_feedback WHERE campaign_id=?",Long.class,campaign)>=100)throw new Problem(413,"research_capacity");UUID id=UUID.randomUUID();db.update("INSERT INTO robotable_service.research_feedback(id,campaign_id,author_id,idempotency_key,payload_sha256,payload_json) VALUES (?,?,?,?,?,?)",id,campaign,actor,key,digest,payload);return Map.<String,Object>of("feedback_id",id,"replayed",false);
        });
    }
    private List<Map<String,Object>> feedbackRows(UUID campaign){var result=new ArrayList<Map<String,Object>>();for(var row:db.queryForList("SELECT id,payload_json,created_at FROM robotable_service.research_feedback WHERE campaign_id=? ORDER BY created_at DESC LIMIT 20",campaign)){
        Feedback data=parse(((String)row.get("payload_json")).getBytes(StandardCharsets.UTF_8),Feedback.class);privacy(data);result.add(Map.of("feedback_id",row.get("id"),"feedback",data,"received_at",((Timestamp)row.get("created_at")).toInstant()));}return result;
    }
    public Map<String,Object> draft(String actor,String key,Draft draft){key(key);validate(draft);String payload=json(draft),digest=sha(payload);if(payload.getBytes(StandardCharsets.UTF_8).length>1048576)throw new Problem(413,"research_payload_too_large");
        return tx.execute(t->{owned(actor,draft.campaign_id(),true);var prior=db.queryForList("SELECT id,payload_sha256,revision FROM robotable_service.research_draft WHERE campaign_id=? AND owner_id=? AND idempotency_key=?",draft.campaign_id(),actor,key);
            if(!prior.isEmpty()){if(!digest.equals(prior.get(0).get("payload_sha256")))throw new Problem(409,"idempotency_conflict");return Map.<String,Object>of("draft_id",prior.get(0).get("id"),"revision",prior.get(0).get("revision"),"replayed",true);}
            if(db.queryForObject("SELECT count(*) FROM robotable_service.research_draft WHERE owner_id=?",Long.class,actor)>=100)throw new Problem(413,"research_capacity");long revision=db.queryForObject("SELECT COALESCE(max(revision),0)+1 FROM robotable_service.research_draft WHERE campaign_id=? AND source_sha256=?",Long.class,draft.campaign_id(),draft.source_sha256());UUID id=UUID.randomUUID();db.update("INSERT INTO robotable_service.research_draft(id,campaign_id,owner_id,idempotency_key,payload_sha256,source_sha256,revision,payload_json) VALUES (?,?,?,?,?,?,?,?)",id,draft.campaign_id(),actor,key,digest,draft.source_sha256(),revision,payload);return Map.<String,Object>of("draft_id",id,"revision",revision,"replayed",false);
        });
    }
    public Map<String,Object> draft(String actor,UUID id){var rows=db.queryForList("SELECT * FROM robotable_service.research_draft WHERE id=? AND owner_id=?",id,actor);if(rows.isEmpty())throw new Problem(404,"not_found");var row=rows.get(0);Draft value=parse(((String)row.get("payload_json")).getBytes(StandardCharsets.UTF_8),Draft.class);validate(value);
        return Map.of("draft_id",id,"revision",row.get("revision"),"draft",value,"received_at",((Timestamp)row.get("created_at")).toInstant(),"verification","producer-reported AI draft; not human reviewed, independently quality-evaluated or media processing output");}
}
