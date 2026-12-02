package com.robotable.service;

import static com.robotable.service.CustomerDraftDto.*;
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

/** Explicit owner permission precedes publication. A research hash or identity alone grants nothing. */
@Service @DependsOn("serviceMigrations")
public class CustomerDrafts {
    final JdbcTemplate db;final TransactionTemplate tx;final MediaInputs inputs;
    CustomerDrafts(DataSource ds,PlatformTransactionManager manager,MediaInputs inputs){db=new JdbcTemplate(ds);tx=new TransactionTemplate(manager);this.inputs=inputs;}
    /** Closed OPS metadata only. Customer labels and authorization state never enter this record. */
    public record OpsPublication(String schema_version,String availability,UUID publication_id,Long publication_revision,
        Instant published_at,Long source_draft_revision,String source_artifact_sha256,String source_input_sha256,
        Integer sample_count,String projection_sha256,Integer projection_size_bytes,String source_kind,Boolean human_reviewed) {}
    private OpsPublication emptyObservation(String availability){return new OpsPublication("robotable.ops-contextual-publication.v1",availability,null,null,null,null,null,null,null,null,null,null,null);}
    public OpsPublication observe(UUID request){
        var owners=db.queryForList("SELECT owner_id FROM robotable_service.request WHERE id=?",String.class,request);
        if(owners.isEmpty())return emptyObservation("unavailable");
        // Reuse the byte hash, recursive schema, canonical round-trip and lineage fence.
        // Internal owner resolution is not customer impersonation or an HTTP credential.
        byte[] bytes=read(owners.get(0),request);View view=ResearchDto.parse(bytes,View.class);
        if(!"published".equals(view.availability()))return emptyObservation("unavailable".equals(view.availability())?"unavailable":"not_published");
        return new OpsPublication("robotable.ops-contextual-publication.v1","published",view.publication_id(),view.revision(),view.published_at(),
            view.draft().provenance().source_revision(),view.draft().provenance().source_artifact_sha256(),view.draft().source().sha256(),
            view.draft().samples().size(),ArtifactStore.sha(bytes),bytes.length,"existing_research_draft",view.draft().trust().human_reviewed());
    }
    private Map<String,Object> owned(String owner,UUID request,boolean lock){
        var rows=db.queryForList("SELECT id,owner_id,input_id,input_ref,state FROM robotable_service.request WHERE id=?"+(lock?" FOR UPDATE":""),request);
        if(rows.isEmpty()||!owner.equals(rows.get(0).get("owner_id")))throw new Problem(404,"not_found");return rows.get(0);
    }
    private MediaInputs.Input source(Map<String,Object> request){
        if(request.get("input_id")==null||!"succeeded".equals(request.get("state")))throw new Problem(409,"draft_request_not_succeeded");
        var input=inputs.get((UUID)request.get("input_id"),false);
        if(!input.owner().equals(request.get("owner_id"))||!"finalized".equals(input.state())||!request.get("input_ref").equals("media:"+input.id())||input.bytes()<=0||input.bytes()>MediaInputs.MAX_BYTES)throw new Problem(409,"draft_source_mismatch");
        double duration=duration(input);if(!Double.isFinite(duration)||duration<=0||duration>60)throw new Problem(409,"draft_source_mismatch");
        return input; // Acquisition expiry never becomes a new worker lease or TTL extension.
    }
    private double duration(MediaInputs.Input input){try{return MediaInputs.JSON.readTree(input.media()).path("duration_s").asDouble(Double.NaN);}catch(Exception e){throw new Problem(409,"draft_source_mismatch");}}
    private Map<String,Object> grantReply(Map<String,Object> row,boolean replay){return Map.of("authorization_id",row.get("id"),"expires_at",((Timestamp)row.get("expires_at")).toInstant(),"scope","contextual-draft-publication-only","replayed",replay);}
    public Map<String,Object> authorize(String owner,UUID request,String key,Grant body){
        ResearchRegistry.key(key);CustomerDraftDto.validate(body);String digest=ResearchRegistry.sha(ResearchDto.json(body));
        return tx.execute(t->{
            db.queryForObject("SELECT pg_advisory_xact_lock(221)",Object.class);
            var row=owned(owner,request,true);var old=db.queryForList("SELECT id,payload_sha256,expires_at FROM robotable_service.draft_authorization WHERE owner_id=? AND request_id=? AND idempotency_key=?",owner,request,key);
            if(!old.isEmpty()){if(!digest.equals(old.get(0).get("payload_sha256")))throw new Problem(409,"idempotency_conflict");return grantReply(old.get(0),true);}
            var input=source(row);if(!body.expected_input_ref().equals(row.get("input_ref"))||!body.expected_source_sha256().equals(input.sha()))throw new Problem(409,"draft_source_mismatch");inputs.verify(input);
            if(db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization",Long.class)>=256||db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization WHERE request_id=?",Long.class,request)>=16)throw new Problem(413,"draft_publication_capacity");
            UUID id=UUID.randomUUID();db.update("INSERT INTO robotable_service.draft_authorization(id,request_id,input_id,owner_id,publisher_id,source_sha256,idempotency_key,payload_sha256,expires_at) VALUES (?,?,?,?,'researcher',?,?,?,clock_timestamp()+interval '15 minutes')",id,request,input.id(),owner,input.sha(),key,digest);
            return grantReply(db.queryForMap("SELECT id,expires_at FROM robotable_service.draft_authorization WHERE id=?",id),false);
        });
    }
    private Map<String,Object> publicationReply(Map<String,Object> row,boolean replay){return Map.of("publication_id",row.get("id"),"request_id",row.get("request_id"),"revision",row.get("revision"),"published_at",((Timestamp)row.get("published_at")).toInstant(),"projection_sha256",row.get("projection_sha256"),"projection_bytes",row.get("projection_bytes"),"replayed",replay);}
    private Map<String,Object> revocationReply(Map<String,Object> row,boolean replay){return Map.of("request_id",row.get("request_id"),"scope","future-publications-only","revoked_at",((Timestamp)row.get("revoked_at")).toInstant(),"revoked_authorization_count",row.get("revoked_authorization_count"),"existing_publication_affected",false,"replayed",replay);}
    public Map<String,Object> revoke(String owner,UUID request,String key,Revoke body){
        ResearchRegistry.key(key);if(body==null)throw new Problem(422,"invalid_draft_revocation");
        return tx.execute(t->{
            // Same lock order as grant/publication: a committed permission revocation wins over later publication.
            db.queryForObject("SELECT pg_advisory_xact_lock(221)",Object.class);owned(owner,request,true);
            var prior=db.queryForList("SELECT request_id,revoked_at,revoked_authorization_count FROM robotable_service.draft_authorization_revocation WHERE owner_id=? AND request_id=? AND idempotency_key=?",owner,request,key);
            if(!prior.isEmpty())return revocationReply(prior.get(0),true);
            if(db.queryForObject("SELECT count(*) FROM robotable_service.draft_authorization_revocation",Long.class)>=4096)throw new Problem(413,"draft_revocation_capacity");
            Timestamp at=db.queryForObject("SELECT clock_timestamp()",Timestamp.class);
            int count=db.update("UPDATE robotable_service.draft_authorization SET revoked_at=? WHERE owner_id=? AND request_id=? AND revoked_at IS NULL AND expires_at>?",at,owner,request,at);
            UUID id=UUID.randomUUID();db.update("INSERT INTO robotable_service.draft_authorization_revocation(id,request_id,owner_id,idempotency_key,revoked_at,revoked_authorization_count) VALUES (?,?,?,?,?,?)",id,request,owner,key,at,count);
            return revocationReply(db.queryForMap("SELECT request_id,revoked_at,revoked_authorization_count FROM robotable_service.draft_authorization_revocation WHERE id=?",id),false);
        });
    }
    public Map<String,Object> publish(String actor,UUID draftId,String key,Publish body){
        ResearchRegistry.key(key);CustomerDraftDto.validate(body);String operation=ResearchRegistry.sha(draftId+":"+ResearchDto.json(body));
        return tx.execute(t->{
            db.queryForObject("SELECT pg_advisory_xact_lock(221)",Object.class);
            var prior=db.queryForList("SELECT * FROM robotable_service.draft_publication WHERE publisher_id=? AND idempotency_key=?",actor,key);
            if(!prior.isEmpty()){if(!operation.equals(prior.get(0).get("operation_sha256")))throw new Problem(409,"idempotency_conflict");return publicationReply(prior.get(0),true);}
            var grants=db.queryForList("SELECT *,expires_at<=clock_timestamp() AS expired FROM robotable_service.draft_authorization WHERE id=? AND publisher_id=?",body.authorization_id(),actor);
            if(grants.isEmpty())throw new Problem(404,"not_found");var grant=grants.get(0);
            if(!body.request_id().equals(grant.get("request_id")))throw new Problem(409,"draft_authorization_mismatch");
            var request=owned((String)grant.get("owner_id"),body.request_id(),true);
            if(Boolean.TRUE.equals(grant.get("expired"))||grant.get("revoked_at")!=null)throw new Problem(410,"draft_authorization_expired");
            var input=source(request);
            if(!input.id().equals(grant.get("input_id"))||!input.sha().equals(grant.get("source_sha256"))||!input.sha().equals(body.expected_source_sha256())||!request.get("input_ref").equals(body.expected_source_input_ref()))throw new Problem(409,"draft_source_mismatch");
            var drafts=db.queryForList("SELECT * FROM robotable_service.research_draft WHERE id=? AND owner_id=?",draftId,actor);if(drafts.isEmpty())throw new Problem(404,"not_found");var stored=drafts.get(0);String payload=(String)stored.get("payload_json");
            if(!ResearchRegistry.sha(payload).equals(stored.get("payload_sha256")))throw new Problem(409,"draft_source_integrity_error");
            ResearchDto.Draft draft=ResearchDto.parse(payload.getBytes(StandardCharsets.UTF_8),ResearchDto.Draft.class);ResearchDto.validate(draft);
            long sourceRevision=((Number)stored.get("revision")).longValue();String nativeSchema=CustomerDraftDto.nativeSchema(draft.provenance());
            if(sourceRevision!=body.expected_source_revision()||!input.sha().equals(draft.source_sha256())||!draft.provenance().sha256().equals(body.expected_source_artifact_sha256())||Math.abs(duration(input)-draft.duration_s())>0.001)throw new Problem(409,"draft_source_mismatch");
            if(!"complete".equals(draft.draft_state()))throw new Problem(409,"draft_source_partial");
            var heads=db.queryForList("SELECT revision FROM robotable_service.draft_publication_head WHERE request_id=?",Long.class,body.request_id());long current=heads.isEmpty()?0:heads.get(0);
            if(body.expected_publication_revision()!=current)throw new Problem(409,"draft_publication_revision_conflict");
            if(db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication",Long.class)>=256||db.queryForObject("SELECT count(*) FROM robotable_service.draft_publication WHERE request_id=?",Long.class,body.request_id())>=50)throw new Problem(413,"draft_publication_capacity");
            inputs.verify(input); // Existing retained owner bytes, no decode or model invocation.
            UUID id=UUID.randomUUID();long revision=current+1;Instant at=db.queryForObject("SELECT clock_timestamp()",Timestamp.class).toInstant();
            var samples=draft.frames().stream().map(f->new Sample(f.sample_index(),f.frame_sha256(),f.target_time_s(),f.original_pts_time_s(),f.label(),f.description())).toList();
            var publicDraft=new PublicDraft(new Source((String)request.get("input_ref"),input.sha(),input.bytes(),duration(input),1),new Provenance(nativeSchema,draft.provenance().sha256(),sourceRevision),new Trust(false,false,null,null),new Coverage(true,samples.size(),samples.size()),samples);
            var view=new View(SCHEMA,"contextual-ai-draft",body.request_id(),"published",null,id,revision,at,publicDraft);CustomerDraftDto.validate(view);String json=ResearchDto.json(view);byte[] bytes=json.getBytes(StandardCharsets.UTF_8);if(bytes.length>262144)throw new Problem(413,"draft_projection_too_large");String sha=ArtifactStore.sha(bytes);
            db.update("INSERT INTO robotable_service.draft_publication(id,request_id,authorization_id,owner_id,input_id,source_sha256,research_draft_id,source_revision,source_artifact_sha256,publisher_id,idempotency_key,operation_sha256,revision,published_at,payload_json,projection_sha256,projection_bytes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",id,body.request_id(),body.authorization_id(),grant.get("owner_id"),input.id(),input.sha(),draftId,sourceRevision,draft.provenance().sha256(),actor,key,operation,revision,Timestamp.from(at),json,sha,bytes.length);
            // Final DB-clock permission fence, including time spent hashing the source. Failure rolls back payload too.
            int changed=db.update("INSERT INTO robotable_service.draft_publication_head(request_id,publication_id,revision) SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM robotable_service.draft_authorization WHERE id=? AND expires_at>clock_timestamp() AND revoked_at IS NULL) ON CONFLICT(request_id) DO UPDATE SET publication_id=EXCLUDED.publication_id,revision=EXCLUDED.revision",body.request_id(),id,revision,body.authorization_id());
            if(changed!=1)throw new Problem(410,"draft_authorization_expired");
            return publicationReply(db.queryForMap("SELECT id,request_id,revision,published_at,projection_sha256,projection_bytes FROM robotable_service.draft_publication WHERE id=?",id),false);
        });
    }
    public byte[] read(String owner,UUID id){return tx.execute(t->{
        var request=owned(owner,id,false);var publications=db.queryForList("SELECT p.* FROM robotable_service.draft_publication_head h JOIN robotable_service.draft_publication p ON p.id=h.publication_id AND p.request_id=h.request_id AND p.revision=h.revision WHERE h.request_id=?",id);
        if(publications.isEmpty()){
            boolean pending=db.queryForObject("SELECT EXISTS(SELECT 1 FROM robotable_service.draft_authorization WHERE request_id=? AND owner_id=? AND expires_at>clock_timestamp() AND revoked_at IS NULL)",Boolean.class,id,owner);
            return ResearchDto.json(CustomerDraftDto.empty(id,pending?"awaiting_publication":"not_bound")).getBytes(StandardCharsets.UTF_8);
        }
        var row=publications.get(0);byte[] bytes=((String)row.get("payload_json")).getBytes(StandardCharsets.UTF_8);
        try{
            if(!owner.equals(row.get("owner_id"))||!Objects.equals(request.get("input_id"),row.get("input_id"))||bytes.length>262144||bytes.length!=((Number)row.get("projection_bytes")).intValue()||!ArtifactStore.sha(bytes).equals(row.get("projection_sha256")))throw new Problem(409,"invalid_draft_projection");
            View value=ResearchDto.parse(bytes,View.class);CustomerDraftDto.validate(value);
            // Missing primitive fields must not silently become false/zero when returning the original bytes.
            if(!Arrays.equals(bytes,ResearchDto.json(value).getBytes(StandardCharsets.UTF_8))||!value.published_at().equals(((Timestamp)row.get("published_at")).toInstant()))throw new Problem(409,"invalid_draft_projection");
            if(!id.equals(value.request_id())||!row.get("id").equals(value.publication_id())||((Number)row.get("revision")).longValue()!=value.revision()||!request.get("input_ref").equals(value.draft().source().input_ref())||!row.get("source_sha256").equals(value.draft().source().sha256())||!row.get("source_artifact_sha256").equals(value.draft().provenance().source_artifact_sha256())||((Number)row.get("source_revision")).longValue()!=value.draft().provenance().source_revision())throw new Problem(409,"invalid_draft_projection");
            return bytes;
        }catch(Problem invalid){return ResearchDto.json(new View(SCHEMA,"contextual-ai-draft",id,"unavailable","artifact_unavailable",(UUID)row.get("id"),((Number)row.get("revision")).longValue(),((Timestamp)row.get("published_at")).toInstant(),null)).getBytes(StandardCharsets.UTF_8);}
    });}
}
