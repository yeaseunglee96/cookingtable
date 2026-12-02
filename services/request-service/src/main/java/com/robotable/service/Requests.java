package com.robotable.service;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.transaction.PlatformTransactionManager;

/** Local execution control. Historical research result IDs are never rewritten or inferred here. */
@Service @DependsOn("serviceMigrations")
public class Requests {
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private final ArtifactStore files;
    private final int leaseSeconds;
    private final MediaInputs inputs;
    private final AnalysisNotifications notifications;
    private final RecipeStepVerifier recipeVerifier;
    private final RecipeProcessClient recipeProcessor;
    private final boolean recipeEnabled;
    private final boolean localFixture;
    private final int verifiedRecipeSeconds;
    private final String instanceId="local-service:"+UUID.randomUUID();
    private final Instant serviceStarted=ProcessHandle.current().info().startInstant().orElse(Instant.now());
    Requests(DataSource ds, PlatformTransactionManager manager, ArtifactStore files, MediaInputs inputs, AnalysisNotifications notifications,
             RecipeStepVerifier recipeVerifier,RecipeProcessClient recipeProcessor,org.springframework.core.env.Environment env,
             @Value("${service.recipe-steps-enabled:false}") boolean recipeEnabled,
             @Value("${service.recipe-verified-max-duration-seconds:0}") int verifiedRecipeSeconds,
             @Value("${service.lease-seconds}") int leaseSeconds) {
        db=new JdbcTemplate(ds); tx=new TransactionTemplate(manager); this.files=files; this.inputs=inputs;this.notifications=notifications;this.recipeVerifier=recipeVerifier;this.recipeProcessor=recipeProcessor;this.recipeEnabled=recipeEnabled;this.localFixture=Arrays.asList(env.getActiveProfiles()).contains("local-fixture")&&!Arrays.asList(env.getActiveProfiles()).contains("prod-jwt");this.verifiedRecipeSeconds=verifiedRecipeSeconds;this.leaseSeconds=leaseSeconds;
    }
    record Row(UUID id,String owner,String input,String kind,String recordClientId,String state,long revision,long epoch,UUID attempt,
               Instant accepted,Instant updated,Instant published,String error,boolean retryable) {}
    record Artifact(UUID id,UUID attempt,String sha,long size,String state,Instant published) {}
    static Row row(ResultSet r,int index) throws SQLException {
        return new Row(r.getObject("id",UUID.class),r.getString("owner_id"),r.getString("input_ref"),r.getString("result_kind"),r.getString("record_client_id"),r.getString("state"),
            r.getLong("revision"),r.getLong("epoch"),r.getObject("current_attempt",UUID.class),
            r.getTimestamp("accepted_at").toInstant(),r.getTimestamp("updated_at").toInstant(),
            r.getTimestamp("published_at")==null?null:r.getTimestamp("published_at").toInstant(),r.getString("error_code"),r.getBoolean("retryable"));
    }
    static Artifact artifact(ResultSet r,int index) throws SQLException {
        return new Artifact(r.getObject("id",UUID.class),r.getObject("attempt_id",UUID.class),r.getString("sha256"),
            r.getLong("size_bytes"),r.getString("state"),r.getTimestamp("published_at")==null?null:r.getTimestamp("published_at").toInstant());
    }
    private Row get(UUID id,boolean lock) {
        var rows=db.query("SELECT * FROM robotable_service.request WHERE id=?"+(lock?" FOR UPDATE":""),Requests::row,id);
        if(rows.isEmpty()) throw new Problem(404,"not_found");
        return rows.get(0);
    }
    private Row owned(String actor,UUID id,boolean lock) {
        Row r=get(id,lock); if(!r.owner.equals(actor)) throw new Problem(404,"not_found"); return r;
    }
    private static void key(String key) {
        if(key==null || !key.matches("[A-Za-z0-9._:-]{1,128}")) throw new Problem(400,"invalid_idempotency_key");
    }
    public Map<String,Object> create(String actor,String key,String input) {return create(actor,key,input,null,null);}
    boolean recipeAvailable(){return recipeEnabled&&recipeVerifier.configured()&&recipeProcessor.configured();}
    public Map<String,Object> create(String actor,String key,String input,String requestedKind,String recordClientId) {
        key(key);
        if(input==null)throw new Problem(400,"unsupported_input_ref");
        String kind=requestedKind==null?"media-analysis-only":requestedKind;
        if(!List.of("media-analysis-only","recipe-steps-v1").contains(kind))throw new Problem(400,"unsupported_result_kind");
        if(kind.equals("recipe-steps-v1")&&!recipeAvailable())throw new Problem(503,"recipe_steps_unavailable");
        if(kind.equals("recipe-steps-v1")&&!input.startsWith("media:"))throw new Problem(400,"media_request_required");
        if(kind.equals("recipe-steps-v1")&&(recordClientId==null||!recordClientId.matches("[A-Za-z0-9_-]{1,64}")))throw new Problem(400,"invalid_record_client_id");
        if(!kind.equals("recipe-steps-v1")&&recordClientId!=null)throw new Problem(400,"record_client_id_not_supported");
        return tx.execute(t -> {
            var existing=db.query("SELECT * FROM robotable_service.request WHERE owner_id=? AND idempotency_key=? FOR UPDATE",Requests::row,actor,key);
            if(!existing.isEmpty()){Row old=existing.get(0);if(!old.input.equals(input)||!old.kind.equals(kind)||!Objects.equals(old.recordClientId,recordClientId))throw new Problem(409,"idempotency_conflict");return projection(old);}
            UUID id=UUID.randomUUID();
            MediaInputs.Input media=List.of("fixture:sample-v1","fixture:sample-v2").contains(input)?null:inputs.resolve(actor,input);
            if(kind.equals("recipe-steps-v1")&&!localFixture) {
                int verified=recipeProcessor.verifiedMaxDuration(verifiedRecipeSeconds);
                double duration=MediaInputs.JSON.readTree(media.media()).path("duration_s").asDouble(Double.POSITIVE_INFINITY);
                if(verified<600||!Double.isFinite(duration)||duration>verified)throw new Problem(503,"recipe_duration_unverified");
            }
            db.update("INSERT INTO robotable_service.request(id,owner_id,idempotency_key,input_ref,input_id,result_kind,record_client_id,state) VALUES (?,?,?,?,?,?,?,'queued') ON CONFLICT(owner_id,idempotency_key) DO NOTHING",id,actor,key,input,media==null?null:media.id(),kind,recordClientId);
            Row r=db.queryForObject("SELECT * FROM robotable_service.request WHERE owner_id=? AND idempotency_key=? FOR UPDATE",Requests::row,actor,key);
            if(!r.input.equals(input)||!r.kind.equals(kind)||!Objects.equals(r.recordClientId,recordClientId)) throw new Problem(409,"idempotency_conflict");
            return projection(r);
        });
    }
    public Map<String,Object> status(String actor,UUID id) { return tx.execute(t -> projection(owned(actor,id,false))); }
    Map<String,Object> recipeJobMetadata(UUID id) {
        return tx.execute(t -> {
            Row r=get(id,false);
            if(!r.kind.equals("recipe-steps-v1")||!r.input.startsWith("media:"))throw new Problem(404,"not_found");
            MediaInputs.Input source=inputs.get(UUID.fromString(r.input.substring(6)),false);
            if(!r.owner.equals(source.owner()))throw new Problem(409,"source_owner_mismatch");
            return Map.of("request_id",r.id,"owner_id",r.owner,"input_ref",r.input,"source_sha256",source.sha(),
                "record_client_id",r.recordClientId,"result_kind",r.kind,"state",r.state);
        });
    }
    private Map<String,Object> projection(Row r) {
        var m=new LinkedHashMap<String,Object>();
        m.put("schema_version","1.0");m.put("request_id",r.id);m.put("state",r.state);m.put("revision",r.revision);
        m.put("accepted_at",r.accepted);m.put("updated_at",r.updated);m.put("observed_at",Instant.now());
        m.put("stale",null);m.put("progress",null);m.put("completed_at",r.published);
        m.put("processing_kind",r.input.startsWith("media:")?r.kind:"fixture-only");
        if(r.input.startsWith("media:")) {
            var values=db.queryForMap("SELECT stage_code,completed_units,total_units,progress_unit,progress_at,process_wall_s FROM robotable_service.request WHERE id=?",r.id);
            if(values.get("stage_code")!=null){var p=new LinkedHashMap<String,Object>();p.put("stage_code",values.get("stage_code"));p.put("completed_units",values.get("completed_units"));p.put("total_units",values.get("total_units"));p.put("unit",values.get("progress_unit"));p.put("as_of",values.get("progress_at") instanceof java.sql.Timestamp ts?ts.toInstant():null);p.put("eta_s",null);p.put("process_wall_s",values.get("process_wall_s"));m.put("progress",p);}
            if(r.attempt!=null&&List.of("running","publishing").contains(r.state))m.put("stale",db.queryForObject("SELECT heartbeat_at<clock_timestamp()-interval '15 seconds' OR lease_until<=clock_timestamp() FROM robotable_service.attempt WHERE id=?",Boolean.class,r.attempt));
        }
        m.put("allowed_actions",switch(r.state) {case "queued","running","publishing" -> List.of("cancel");case "failed" -> r.retryable?List.of("retry"):List.of();default -> List.of();});
        m.put("error",r.error==null?null:Map.of("code",r.error,"message_key",r.error,"retryable",r.retryable));
        m.put("result",r.state.equals("succeeded")?result(r):null);return m;
    }
    private Map<String,Object> result(Row r) {
        var artifacts=db.query("SELECT * FROM robotable_service.artifact WHERE attempt_id=? AND state='published'",Requests::artifact,r.attempt);
        boolean media=r.input.startsWith("media:");
        var items=artifacts.stream().map(a -> Map.<String,Object>of("artifact_id",a.id,"kind",media?r.kind:"fixture-output","display_name",media?(r.kind.equals("recipe-steps-v1")?"Recipe steps":"Bounded media analysis"):"Fixture result", "media_type",media?"application/json":"application/octet-stream","size_bytes",a.size,"access_url","/api/v1/requests/"+r.id+"/artifacts/"+a.id)).toList();
        var result=new LinkedHashMap<String,Object>();result.put("result_id",r.id);result.put("version",1);result.put("published_at",r.published);result.put("availability","available");result.put("items",items);
        if(media&&!artifacts.isEmpty()){Artifact a=artifacts.get(0);byte[] bytes=files.read(a.id,a.sha,a.size);
            result.put("analysis",r.kind.equals("recipe-steps-v1")?MediaInputs.JSON.convertValue(RecipeStepResult.parse(bytes),Map.class)
                :MediaAnalysis.validate(bytes,inputs.get(UUID.fromString(r.input.substring(6)),false)));}
        return result;
    }
    public Map<String,Object> claim(UUID id,String worker) {
        return tx.execute(t -> {
            Row r=get(id,true);
            MediaInputs.Input media=r.input.startsWith("media:")?inputs.usable(UUID.fromString(r.input.substring(6))):null;
            if(r.kind.equals("recipe-steps-v1")&&(!recipeEnabled||!recipeVerifier.configured()||!recipeProcessor.configured()))throw new Problem(503,"recipe_steps_unavailable");
            if(r.state.equals("running") || r.state.equals("publishing")) {
                Boolean expired=db.queryForObject("SELECT lease_until <= clock_timestamp() FROM robotable_service.attempt WHERE id=?",Boolean.class,r.attempt);
                if(!Boolean.TRUE.equals(expired)) throw new Problem(409,"already_claimed");
                db.update("UPDATE robotable_service.attempt SET state='expired',ended_at=clock_timestamp() WHERE id=?",r.attempt);
            } else if(!r.state.equals("queued")) throw new Problem(409,"not_claimable");
            UUID attempt=UUID.randomUUID(); long epoch=r.epoch+1;
            db.update("INSERT INTO robotable_service.attempt(id,request_id,epoch,worker_id,state,lease_until) VALUES (?,?,?,?,'running',clock_timestamp()+(? * interval '1 second'))",attempt,id,epoch,worker,leaseSeconds);
            db.update("UPDATE robotable_service.request SET state='running',revision=revision+1,epoch=?,current_attempt=?,updated_at=clock_timestamp() WHERE id=?",epoch,attempt,id);
            var claim=new LinkedHashMap<String,Object>();claim.put("attempt_id",attempt);claim.put("lease_epoch",epoch);claim.put("request_id",id);claim.put("input_ref",r.input);claim.put("adapter_mode",media==null?"fixture-only":r.kind.equals("recipe-steps-v1")?"recipe-steps-v1":"local-media");
            if(media!=null){var source=inputs.descriptor(media);source.put("download_path","/internal/v1/attempts/"+attempt+"/input?lease_epoch="+epoch);claim.put("input",source);
                claim.put("limits",r.kind.equals("recipe-steps-v1")?Map.of("max_job_wall_s",7260,"artifact_max_bytes",1048576):MediaInputs.workerLimits());}
            return claim;
        });
    }
    Map<String,Object> nextRecipe(String worker) {
        if(!recipeEnabled||!recipeVerifier.configured()||!recipeProcessor.configured())return null;
        return tx.execute(t -> {
            var ids=db.queryForList("SELECT id FROM robotable_service.request WHERE result_kind='recipe-steps-v1' AND "
                +"(state='queued' OR (state IN ('running','publishing') AND EXISTS(SELECT 1 FROM robotable_service.attempt a WHERE a.id=current_attempt AND a.lease_until<=clock_timestamp()))) "
                +"ORDER BY accepted_at,id FOR UPDATE SKIP LOCKED LIMIT 1",UUID.class);
            if(ids.isEmpty())return null;
            try {return claim(ids.get(0),worker);}
            catch(Problem p) {
                if(p.status==410) {
                    db.update("UPDATE robotable_service.request SET state='failed',revision=revision+1,error_code='input_expired',retryable=false,updated_at=clock_timestamp() WHERE id=?",ids.get(0));
                    return null;
                }
                throw p;
            }
        });
    }
    private Row fence(UUID attempt,long epoch,String worker) {
        var ids=db.queryForList("SELECT request_id FROM robotable_service.attempt WHERE id=?",UUID.class,attempt);
        if(ids.isEmpty()) throw new Problem(404,"not_found");
        Row r=get(ids.get(0),true);
        var valid=db.queryForObject("SELECT worker_id=? AND epoch=? AND state='running' AND lease_until>clock_timestamp() FROM robotable_service.attempt WHERE id=?",Boolean.class,worker,epoch,attempt);
        if(!attempt.equals(r.attempt) || r.epoch!=epoch || !List.of("running","publishing").contains(r.state) || !Boolean.TRUE.equals(valid)) throw new Problem(409,"stale_attempt");
        return r;
    }
    public void heartbeat(UUID attempt,long epoch,String worker) {
        tx.executeWithoutResult(t -> {fence(attempt,epoch,worker);db.update("UPDATE robotable_service.attempt SET lease_until=clock_timestamp()+(? * interval '1 second'),heartbeat_at=clock_timestamp() WHERE id=?",leaseSeconds,attempt);});
    }
    public UUID stage(UUID attempt,long epoch,String worker,byte[] bytes,String sha) {
        if(sha==null || !sha.matches("[0-9a-f]{64}") || !ArtifactStore.sha(bytes).equals(sha)) throw new Problem(400,"artifact_hash_mismatch");
        return tx.execute(t -> {
            Row r=fence(attempt,epoch,worker);UUID id=UUID.randomUUID();
            if(r.input.startsWith("media:")) {
                MediaInputs.Input source=inputs.get(UUID.fromString(r.input.substring(6)),false);
                if(!r.owner.equals(source.owner()))throw new Problem(422,"recipe_result_not_verified");
                if(r.kind.equals("recipe-steps-v1")) {
                    if(!recipeEnabled)throw new Problem(503,"recipe_steps_unavailable");
                    var claimed=RecipeStepResult.parse(bytes);
                    RecipeStepResult.validate(bytes,r.id,source,recipeVerifier.verify(r.id,r.owner,source,sha,claimed));
                } else MediaAnalysis.validate(bytes,source);
            }
            files.stage(id,bytes);
            db.update("INSERT INTO robotable_service.artifact(id,attempt_id,sha256,size_bytes,state,kind,media_type) VALUES (?,?,?,?,'staged',?,?)",id,attempt,sha,bytes.length,r.input.startsWith("media:")?r.kind:"fixture-output",r.input.startsWith("media:")?"application/json":"application/octet-stream");
            db.update("UPDATE robotable_service.request SET state='publishing',revision=revision+1,updated_at=clock_timestamp() WHERE id=?",r.id);return id;
        });
    }
    public Map<String,Object> complete(UUID attempt,long epoch,String worker,UUID artifactId) {
        return tx.execute(t -> {
            // Duplicate completion may be replayed after response loss, but never republish stale epochs.
            var ids=db.queryForList("SELECT request_id FROM robotable_service.attempt WHERE id=?",UUID.class,attempt);
            if(ids.isEmpty()) throw new Problem(404,"not_found");
            Row prior=get(ids.get(0),true);
            var rows=db.query("SELECT * FROM robotable_service.artifact WHERE id=? AND attempt_id=?",Requests::artifact,artifactId,attempt);
            if(rows.isEmpty()) throw new Problem(404,"artifact_not_found");
            Artifact a=rows.get(0);
            boolean sameWorker=Boolean.TRUE.equals(db.queryForObject("SELECT worker_id=? FROM robotable_service.attempt WHERE id=?",Boolean.class,worker,attempt));
            if(prior.state.equals("succeeded") && attempt.equals(prior.attempt) && prior.epoch==epoch && a.state.equals("published") && sameWorker) return Map.<String,Object>of("state","succeeded","revision",prior.revision);
            Row r=fence(attempt,epoch,worker);
            // Filesystem and SQL are not one transaction. Persisted staged metadata supports retry.
            files.publish(a.id,a.sha,a.size);
            fence(attempt,epoch,worker); // Recheck time after IO; an expired lease cannot commit success.
            Map<String,Object> analysis=null;
            if(r.input.startsWith("media:")) {
                MediaInputs.Input source=inputs.get(UUID.fromString(r.input.substring(6)),false);
                if(!r.owner.equals(source.owner()))throw new Problem(422,"recipe_result_not_verified");
                byte[] bytes=files.read(a.id,a.sha,a.size);
                if(r.kind.equals("recipe-steps-v1")) {
                    if(!recipeEnabled)throw new Problem(503,"recipe_steps_unavailable");
                    var claimed=RecipeStepResult.parse(bytes);
                    analysis=RecipeStepResult.validate(bytes,r.id,source,recipeVerifier.verify(r.id,r.owner,source,a.sha,claimed));
                } else {
                    analysis=MediaAnalysis.validate(bytes,source);
                    Object wall=((Map<?,?>)analysis.get("metrics")).get("process_wall_s");
                    db.update("UPDATE robotable_service.request SET process_wall_s=? WHERE id=?",wall,r.id);
                }
            }
            fence(attempt,epoch,worker); // Recheck time after remote verification.
            db.update("UPDATE robotable_service.artifact SET state='published',published_at=clock_timestamp() WHERE id=?",a.id);
            db.update("UPDATE robotable_service.attempt SET state='succeeded',ended_at=clock_timestamp() WHERE id=?",attempt);
            db.update("UPDATE robotable_service.request SET state='succeeded',revision=revision+1,published_at=clock_timestamp(),updated_at=clock_timestamp() WHERE id=?",r.id);
            if(analysis!=null) notifications.enqueueVerified(r.owner,r.id,analysis);
            return Map.<String,Object>of("state","succeeded","revision",r.revision+1);
        });
    }
    public void fail(UUID attempt,long epoch,String worker) { fail(attempt,epoch,worker,"processing_failed"); }
    public void fail(UUID attempt,long epoch,String worker,String code) {
        if(!List.of("processing_failed","media_probe_failed","media_decode_failed","resource_limit","input_expired","input_integrity_error","service_operation_failed","worker_service_rejected","recipe_preflight_failed","recipe_process_uncertain","recipe_not_cooking").contains(code))throw new Problem(400,"invalid_error_code");
        tx.executeWithoutResult(t -> {
            Row r=fence(attempt,epoch,worker);
            db.update("UPDATE robotable_service.attempt SET state='failed',ended_at=clock_timestamp() WHERE id=?",attempt);
            db.update("UPDATE robotable_service.request SET state='failed',revision=revision+1,error_code=?,retryable=?,updated_at=clock_timestamp() WHERE id=?",code,!List.of("input_expired","input_integrity_error","worker_service_rejected","recipe_process_uncertain","recipe_not_cooking").contains(code),r.id);
            notifications.enqueueFailed(r.owner,r.id); // S15P31E109-954: the person may have left after the upload
        });
    }
    public Map<String,Object> action(String actor,UUID id,String operation,String key) {
        key(key);
        return tx.execute(t -> {
            Row r=owned(actor,id,true);
            int inserted=db.update("INSERT INTO robotable_service.operation(owner_id,request_id,kind,idempotency_key) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",actor,id,operation,key);
            if(inserted==0) return projection(r);
            if(operation.equals("retry")) {
                if(!r.state.equals("failed") || !r.retryable) throw new Problem(409,"not_retryable");
                if(r.input.startsWith("media:"))inputs.resolve(actor,r.input);
                db.update("UPDATE robotable_service.request SET state='queued',revision=revision+1,error_code=NULL,retryable=false,updated_at=clock_timestamp() WHERE id=?",id);
            } else {
                if(!List.of("queued","running","publishing").contains(r.state)) throw new Problem(409,"not_cancellable");
                if(r.attempt!=null) db.update("UPDATE robotable_service.attempt SET state='cancelled',ended_at=clock_timestamp() WHERE id=? AND state='running'",r.attempt);
                db.update("UPDATE robotable_service.request SET state='cancelled',revision=revision+1,epoch=epoch+1,updated_at=clock_timestamp() WHERE id=?",id);
            }
            return projection(get(id,false));
        });
    }
    public byte[] download(String actor,UUID id,UUID artifactId) {
        return tx.execute(t -> {
            Row r=owned(actor,id,false);
            if(!r.state.equals("succeeded")) throw new Problem(404,"not_found");
            var as=db.query("SELECT * FROM robotable_service.artifact WHERE id=? AND attempt_id=? AND state='published'",Requests::artifact,artifactId,r.attempt);
            if(as.isEmpty()) throw new Problem(404,"not_found");Artifact a=as.get(0);return files.read(a.id,a.sha,a.size);
        });
    }
    public String downloadType(String actor,UUID id) {return owned(actor,id,false).input.startsWith("media:")?"application/json":"application/octet-stream";}
    public Map<String,Object> reconcile() {
        var rows=db.query("SELECT * FROM robotable_service.artifact",Requests::artifact);
        var invalid=rows.stream().filter(a->!files.valid(a.id,a.state,a.sha,a.size)
            && !(a.state.equals("staged") && files.valid(a.id,"published",a.sha,a.size))).map(a->a.id).toList();
        var known=rows.stream().map(a->a.id.toString()).collect(java.util.stream.Collectors.toSet());
        var orphans=files.names("published").stream().filter(n->!known.contains(n)).toList();
        var untrackedStaged=files.names("staged").stream().filter(n->!known.contains(n)).toList();
        var pending=rows.stream().filter(a->a.state.equals("staged") && files.valid(a.id,"published",a.sha,a.size)).map(a->a.id).toList();
        return Map.of("mode","read-only","invalid_or_missing",invalid,"untracked_published",orphans,
            "untracked_staged",untrackedStaged,"published_pending_db",pending);
    }
    public Map<String,Object> next(String worker,UUID instance) {
        return tx.execute(t -> {
            db.update("INSERT INTO robotable_service.worker_presence(instance_id,worker_id) VALUES (?,?) ON CONFLICT(instance_id) DO UPDATE SET observed_at=clock_timestamp(),worker_id=EXCLUDED.worker_id",instance,worker);
            var ids=db.queryForList("SELECT r.id FROM robotable_service.request r WHERE input_id IS NOT NULL AND result_kind='media-analysis-only' AND (state='queued' OR (state IN ('running','publishing') AND EXISTS(SELECT 1 FROM robotable_service.attempt a WHERE a.id=r.current_attempt AND a.lease_until<=clock_timestamp()))) ORDER BY accepted_at FOR UPDATE OF r SKIP LOCKED LIMIT 1",UUID.class);
            var result=new LinkedHashMap<String,Object>();result.put("claim",null);result.put("observed_at",Instant.now());
            if(!ids.isEmpty()) {
                Row r=get(ids.get(0),false);
                try {inputs.usable(UUID.fromString(r.input.substring(6)));}
                catch(Problem p){if(p.status!=410)throw p;db.update("UPDATE robotable_service.request SET state='failed',revision=revision+1,error_code='input_expired',retryable=false,updated_at=clock_timestamp() WHERE id=?",r.id);return result;}
                result.put("claim",claim(r.id,worker));
            }
            return result;
        });
    }
    public MediaInputs.Source input(UUID attempt,long epoch,String worker) {
        return tx.execute(t -> {Row r=fence(attempt,epoch,worker);if(!r.input.startsWith("media:"))throw new Problem(404,"not_found");return inputs.open(UUID.fromString(r.input.substring(6)));});
    }
    public void progress(UUID attempt,long epoch,String worker,String stage,Long done,Long total,String unit,Double wall) {
        if(stage==null||!List.of("probe","decode","publish").contains(stage)||(done!=null&&done<0)||(total!=null&&(total<0||(done!=null&&done>total)))
           ||(unit!=null&&!unit.equals("frames"))||(wall!=null&&(!Double.isFinite(wall)||wall<0||wall>35)))throw new Problem(400,"invalid_progress");
        tx.executeWithoutResult(t -> {Row r=fence(attempt,epoch,worker);if(!r.input.startsWith("media:"))throw new Problem(400,"media_request_required");
            db.update("UPDATE robotable_service.request SET stage_code=?,completed_units=?,total_units=?,progress_unit=?,progress_at=clock_timestamp(),process_wall_s=?,revision=revision+1,updated_at=clock_timestamp() WHERE id=?",stage,done,total,unit,wall,r.id);
            db.update("INSERT INTO robotable_service.progress_observation(request_id,attempt_id,stage_code,completed_units,total_units,progress_unit,process_wall_s) VALUES (?,?,?,?,?,?,?)",r.id,attempt,stage,done,total,unit,wall);
            db.update("UPDATE robotable_service.attempt SET heartbeat_at=clock_timestamp(),lease_until=clock_timestamp()+(? * interval '1 second') WHERE id=?",leaseSeconds,attempt);
        });
    }
    public boolean workerConnected(){return Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM robotable_service.worker_presence WHERE observed_at>clock_timestamp()-interval '15 seconds')",Boolean.class));}
    public Map<String,Object> runtime(int limit) {
        int n=Math.max(1,Math.min(50,limit));
        var rows=db.queryForList("SELECT id AS request_id,input_ref,state,revision,accepted_at,updated_at,published_at,stage_code,completed_units,total_units,progress_unit,progress_at,process_wall_s,error_code,EXTRACT(EPOCH FROM (published_at-accepted_at))::double precision AS service_e2e_wall_s FROM robotable_service.request ORDER BY accepted_at DESC LIMIT ?",n);
        var worker=db.queryForList("SELECT instance_id,observed_at,EXTRACT(EPOCH FROM(clock_timestamp()-observed_at))::double precision AS age_s FROM robotable_service.worker_presence ORDER BY observed_at DESC LIMIT 8");
        for(var row:rows) {
            boolean media=row.get("input_ref").toString().startsWith("media:");UUID id=(UUID)row.get("request_id");
            row.put("processing_kind",media?get(id,false).kind:"fixture-only");row.put("source_updated_at",row.get("updated_at"));
            row.put("attempt_count",db.queryForObject("SELECT count(*) FROM robotable_service.attempt WHERE request_id=?",Long.class,id));
            row.put("queue_wait_s",db.queryForObject("SELECT EXTRACT(EPOCH FROM (min(started_at)-?::timestamptz))::double precision FROM robotable_service.attempt WHERE request_id=?",Double.class,row.get("accepted_at"),id));
            row.put("measurements",null);
            if(media&&get(id,false).kind.equals("media-analysis-only")&&row.get("state").equals("succeeded")) {
                try {
                    var publicResult=result(get(id,false));var analysis=(Map<?,?>)publicResult.get("analysis");
                    var measurements=new LinkedHashMap<String,Object>();measurements.put("scope","bounded-first5s-max120frames; worker process excludes queue/download/finalize; cache not flushed");
                    measurements.put("unit","seconds");measurements.putAll((Map<String,Object>)analysis.get("metrics"));
                    measurements.put("frames_decoded",((Map<?,?>)analysis.get("decode")).get("frames_decoded"));measurements.put("source","validated-published-artifact");
                    measurements.put("request_id",id);measurements.put("media",analysis.get("media"));measurements.put("decode",analysis.get("decode"));
                    UUID artifactId=(UUID)((Map<?,?>)((List<?>)publicResult.get("items")).get(0)).get("artifact_id");
                    Artifact artifact=db.queryForObject("SELECT * FROM robotable_service.artifact WHERE id=?",Requests::artifact,artifactId);
                    measurements.put("artifact",Map.of("artifact_id",artifact.id,"sha256",artifact.sha,"size_bytes",artifact.size,"media_type","application/json"));
                    measurements.put("provenance",Map.of("domain_schema","robotable.media-analysis.v1","source",analysis.get("source"),"validation","strict-published-bytes-hash-and-recursive-schema"));
                    row.put("measurements",measurements);
                }catch(Problem p){row.put("measurement_error",p.code);}
            }
        }
        for(var row:rows)row.replaceAll((k,v)->v instanceof java.sql.Timestamp ts?ts.toInstant():v);
        for(var row:worker)row.replaceAll((k,v)->v instanceof java.sql.Timestamp ts?ts.toInstant():v);
        Instant end=db.queryForObject("SELECT clock_timestamp()",java.sql.Timestamp.class).toInstant(),start=end.minusSeconds(300);
        long count=db.queryForObject("SELECT count(DISTINCT id) FROM robotable_service.request WHERE input_id IS NOT NULL AND published_at>=? AND published_at<?",Long.class,java.sql.Timestamp.from(start),java.sql.Timestamp.from(end));
        var counts=new LinkedHashMap<String,Long>();for(String state:List.of("queued","running","publishing","succeeded","failed","cancelled"))counts.put(state,0L);
        for(var state:db.queryForList("SELECT state,count(*) AS n FROM robotable_service.request WHERE input_id IS NOT NULL GROUP BY state"))counts.put(state.get("state").toString(),((Number)state.get("n")).longValue());
        var observations=db.queryForList("SELECT request_id,attempt_id,stage_code,observed_at,completed_units,total_units,progress_unit,process_wall_s FROM robotable_service.progress_observation ORDER BY observed_at DESC LIMIT 300");
        for(var row:observations)row.replaceAll((k,v)->v instanceof java.sql.Timestamp ts?ts.toInstant():v);
        var result=new LinkedHashMap<String,Object>();result.put("schema_version","1.0");result.put("scope","local-runtime-db-clock");result.put("observed_at",end);result.put("requests",rows);result.put("workers",worker);
        result.put("instance_id",instanceId);result.put("service_started_at",serviceStarted);result.put("database_started_at",db.queryForObject("SELECT pg_postmaster_start_time()",java.sql.Timestamp.class).toInstant());
        result.put("worker_connected",workerConnected());result.put("stale_threshold_s",15);result.put("stage_observations",observations);result.put("state_counts",counts);
        result.put("throughput",Map.of("scope","media-analysis-only","window_start",start,"window_end",end,"window_s",300,"completed_request_count",count,"completed_requests_per_min",count/5.0,"unit","completed requests/min"));
        result.put("metric_contract",Map.of("service_e2e_wall_s","success_update_after_verified_publish minus request_insert clock; visible after commit; includes queue/retries/publication, excludes upload/finalize","process_wall_s","worker measured process duration; excludes queue/download/upload/finalize; source cache not flushed","stage_observations","DB receipt times and actual reported counters, not producer stage start/end durations","eta_s","unmeasured=null"));
        return result;
    }
}
