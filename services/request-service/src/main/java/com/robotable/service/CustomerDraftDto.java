package com.robotable.service;

import java.time.Instant;
import java.util.*;
import static com.robotable.service.ResearchDto.*;

/** Explicit public adapter; native source-pointer revision is the immutable RESEARCH import revision. */
final class CustomerDraftDto {
    static final String SCHEMA="robotable.customer-contextual-draft.v1",NATIVE="robotable.contextual-label-draft.v1";
    record Grant(String expected_input_ref,String expected_source_sha256) {}
    record Revoke() {}
    record Publish(UUID authorization_id,UUID request_id,String expected_source_input_ref,String expected_source_sha256,
        String expected_source_artifact_sha256,Long expected_source_revision,Long expected_publication_revision) {}
    record Source(String input_ref,String sha256,long size_bytes,double duration_s,double sampling_fps) {}
    record Provenance(String source_schema,String source_artifact_sha256,long source_revision) {}
    record Trust(boolean human_reviewed,boolean independent_quality_evaluated,String provider_actual_identity,String provider_usage) {}
    record Coverage(boolean sampling_complete,int expected_samples,int published_samples) {}
    record Sample(int sample_index,String frame_sha256,double target_time_s,Double original_pts_time_s,String label,String description) {}
    record PublicDraft(Source source,Provenance provenance,Trust trust,Coverage coverage,List<Sample> samples) {}
    record View(String schema_version,String kind,UUID request_id,String availability,String reason,
        UUID publication_id,Long revision,Instant published_at,PublicDraft draft) {}
    static void inputRef(String ref){if(ref==null||!ref.matches("media:[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"))throw new Problem(422,"invalid_draft_source");}
    static void validate(Grant g){if(g==null)throw new Problem(422,"invalid_draft_authorization");inputRef(g.expected_input_ref);hash(g.expected_source_sha256);privacy(g);}
    static void validate(Publish p){
        if(p==null||p.authorization_id==null||p.request_id==null||p.expected_source_revision==null||p.expected_source_revision<1||p.expected_publication_revision==null||p.expected_publication_revision<0)throw new Problem(422,"invalid_draft_publication");
        inputRef(p.expected_source_input_ref);hash(p.expected_source_sha256);hash(p.expected_source_artifact_sha256);privacy(p);
    }
    static String nativeSchema(Ref provenance){
        if(provenance==null)throw new Problem(409,"draft_source_provenance_required");
        // Explicit reviewed legacy producer adapter, never an alias for event-draft.v2.
        if(!List.of(NATIVE,"agy-contextual-label-v1").contains(provenance.kind()))throw new Problem(409,"draft_source_schema_not_supported");
        return NATIVE;
    }
    static void validate(View v){
        if(v==null||!SCHEMA.equals(v.schema_version)||!"contextual-ai-draft".equals(v.kind)||v.request_id==null||!"published".equals(v.availability)||v.reason!=null||v.publication_id==null||v.revision==null||v.revision<1||v.published_at==null||v.draft==null)throw new Problem(409,"invalid_draft_projection");
        PublicDraft d=v.draft;if(d.source==null||d.provenance==null||d.trust==null||d.coverage==null||d.samples==null)throw new Problem(409,"invalid_draft_projection");
        Source s=d.source;inputRef(s.input_ref);hash(s.sha256);if(s.size_bytes<=0||s.size_bytes>MediaInputs.MAX_BYTES||!Double.isFinite(s.duration_s)||s.duration_s<=0||s.duration_s>60||s.sampling_fps!=1)throw new Problem(409,"invalid_draft_projection");
        if(!NATIVE.equals(d.provenance.source_schema)||d.provenance.source_revision<1)throw new Problem(409,"invalid_draft_projection");hash(d.provenance.source_artifact_sha256);
        if(d.trust.human_reviewed||d.trust.independent_quality_evaluated||d.trust.provider_actual_identity!=null||d.trust.provider_usage!=null)throw new Problem(409,"invalid_draft_projection");
        int expected=(int)Math.ceil(s.duration_s);if(!d.coverage.sampling_complete||d.coverage.expected_samples!=expected||d.coverage.published_samples!=expected||d.samples.size()!=expected)throw new Problem(409,"invalid_draft_projection");
        for(int i=0;i<expected;i++){Sample sample=d.samples.get(i);if(sample==null||sample.sample_index!=i||sample.target_time_s!=i||!Double.isFinite(sample.target_time_s)||sample.original_pts_time_s!=null&&!Double.isFinite(sample.original_pts_time_s))throw new Problem(409,"invalid_draft_projection");hash(sample.frame_sha256);text(sample.label,200);text(sample.description,2000);}
        privacy(v);
    }
    static View empty(UUID request,String reason){return new View(SCHEMA,"contextual-ai-draft",request,"not_published",reason,null,null,null,null);}
}
