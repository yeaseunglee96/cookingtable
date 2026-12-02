package com.robotable.app;

import java.time.OffsetDateTime;
import java.util.*;
import java.math.BigDecimal;
import java.math.RoundingMode;
import tools.jackson.databind.json.JsonMapper;
import org.springframework.http.HttpStatus;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/** Aggregate initial reviews by known pipeline version, keeping video deduplication explicitly provisional. */
@RestController
@RequestMapping("/api/app/v1/admin/reviews")
class ReviewCohortApi {
    private final JdbcTemplate db;
    private final JsonMapper json=JsonMapper.builder().build();
    ReviewCohortApi(JdbcTemplate db) { this.db=db; }

    @GetMapping("/model-cohorts")
    @Transactional(readOnly=true,isolation=Isolation.REPEATABLE_READ)
    ResponseEntity<Map<String,Object>> endpoint(@Caller.Admin String admin, @RequestParam OffsetDateTime from, @RequestParam OffsetDateTime until) throws Exception {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(cohorts(from,until));
    }
    Map<String,Object> cohorts(OffsetDateTime from, OffsetDateTime until) throws Exception {
        if (!from.isBefore(until) || until.isAfter(OffsetDateTime.now()))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"use a completed [from,until) period");
        var rows=db.queryForList("""
            WITH candidates AS (
              SELECT s.id,s.user_id,s.read_id,s.created_at,r.requested_model,r.model,r.effort,r.prompt_version,
                     r.prompt_sha256,r.build_id,r.adapter,r.frame_width_px,r.every_s,d.postprocess_version,d.steps_sha256,
                     coalesce(s.video_sha256,c.video_sha256) video_sha,
                     EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind IN ('accepted_unchanged','corrected','dissatisfied')) answered,
                     EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='accepted_unchanged') accepted,
                     EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='corrected') corrected,
                     EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='dissatisfied') dissatisfied
                FROM app_service.review_session s JOIN app_service.step_read r ON r.id=s.read_id
                JOIN app_service.step_read_draft d ON d.read_id=s.read_id
                LEFT JOIN app_service.review_video_claim c ON c.review_id=s.id AND c.received_at<?
               WHERE s.previous_review_id IS NULL AND s.created_at>=? AND s.created_at<?
                 AND NOT EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.kind='relabel_result' AND e.result_read_id=s.read_id AND e.received_at<?)
            ), ranked AS (
              SELECT *,row_number() OVER (PARTITION BY user_id,video_sha ORDER BY created_at,id) video_rank FROM candidates
            )
            SELECT requested_model,model,effort,prompt_version,prompt_sha256,build_id,adapter,frame_width_px,every_s,postprocess_version,
                   array_agg(id::text || ':' || CASE WHEN video_sha IS NOT NULL AND video_rank=1 THEN '1' ELSE '0' END) frame_candidates,
                   count(*) sessions,count(DISTINCT user_id) owners,count(*) FILTER (WHERE answered) answered_sessions,
                   count(DISTINCT user_id) FILTER (WHERE answered) answered_owners,count(*) FILTER (WHERE NOT answered) unanswered_sessions,
                   count(*) FILTER (WHERE accepted) accepted_unchanged_sessions,count(*) FILTER (WHERE corrected) corrected_sessions,
                   count(*) FILTER (WHERE dissatisfied) ever_dissatisfied_sessions,
                   count(*) FILTER (WHERE video_sha IS NULL) video_identity_unknown_sessions,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank>1) claimed_video_duplicate_sessions,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1) claimed_video_deduplicated_sessions,
                   count(DISTINCT user_id) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1) claimed_video_deduplicated_owners,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1 AND answered) claimed_video_deduplicated_answered,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1 AND accepted) claimed_video_deduplicated_accepted,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1 AND corrected) claimed_video_deduplicated_corrected,
                   count(*) FILTER (WHERE video_sha IS NOT NULL AND video_rank=1 AND dissatisfied) claimed_video_deduplicated_dissatisfied
              FROM ranked
             GROUP BY requested_model,model,effort,prompt_version,prompt_sha256,build_id,adapter,frame_width_px,every_s,postprocess_version
             ORDER BY requested_model,model,prompt_version,postprocess_version,build_id
            """,until,until,until,until,until,from,until,until);
        var known=new ArrayList<Map<String,Object>>(); long unknown=0;
        for (var row:rows) {
            String[] candidates=(String[])((java.sql.Array)row.remove("frame_candidates")).getArray();
            if (List.of("model","requested_model","effort","prompt_version","prompt_sha256","build_id","adapter","frame_width_px","every_s","postprocess_version").stream().anyMatch(k -> row.get(k)==null || row.get(k).toString().isBlank() || row.get(k).toString().equalsIgnoreCase("unknown"))) {
                unknown+=((Number)row.get("sessions")).longValue(); continue;
            }
            long measured=0, frames=0, problem=0, dedupMeasured=0, dedupFrames=0, dedupProblem=0;
            for(String candidate:candidates) {
                String[] pieces=candidate.split(":");
                long[] sample=frameSample(UUID.fromString(pieces[0]),until);
                if(sample==null) continue;
                measured++;frames+=sample[0];problem+=sample[1];
                if(pieces[1].equals("1")){dedupMeasured++;dedupFrames+=sample[0];dedupProblem+=sample[1];}
            }
            row.put("dissatisfaction_interval_frame_measured_sessions",measured); row.put("frame_unmeasured_sessions",candidates.length-measured);
            row.put("decoded_frames",frames); row.put("problem_decoded_frames",problem);
            row.put("measured_dissatisfaction_interval_frame_ratio",ratio(problem,frames));
            row.put("claimed_video_deduplicated_dissatisfaction_interval_frame_measured_sessions",dedupMeasured);
            row.put("claimed_video_deduplicated_decoded_frames",dedupFrames);
            row.put("claimed_video_deduplicated_problem_decoded_frames",dedupProblem);
            row.put("claimed_video_deduplicated_measured_dissatisfaction_interval_frame_ratio",ratio(dedupProblem,dedupFrames));
            row.put("quality_counts_may_overlap",true);
            row.put("verified_same_video_quality_ratio",null);
            known.add(row);
        }
        Map<String,Object> result=new LinkedHashMap<>();
        result.put("from",from); result.put("until",until); result.put("cohorts",known); result.put("unknown_pipeline_sessions",unknown);
        result.putAll(db.queryForMap("""
            WITH initial AS (
              SELECT s.user_id,s.read_id,r.model,r.requested_model,r.effort,r.prompt_version,r.prompt_sha256,r.build_id,
                     r.adapter,r.frame_width_px,r.every_s,d.postprocess_version,
                     EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.kind='relabel_result' AND e.result_read_id=s.read_id AND e.received_at<?) linked
                FROM app_service.review_session s JOIN app_service.step_read r ON r.id=s.read_id
                JOIN app_service.step_read_draft d ON d.read_id=s.read_id
               WHERE s.previous_review_id IS NULL AND s.created_at>=? AND s.created_at<?
            )
            SELECT count(*) FILTER (WHERE linked) AS relabel_result_excluded_sessions,
                   count(DISTINCT user_id) FILTER (WHERE linked) AS relabel_result_excluded_owners,
                   count(DISTINCT user_id) FILTER (WHERE NOT linked AND
                     (model IS NULL OR btrim(model)='' OR lower(model)='unknown' OR
                      btrim(requested_model)='' OR lower(requested_model)='unknown' OR
                      btrim(effort)='' OR lower(effort)='unknown' OR
                      btrim(prompt_version)='' OR lower(prompt_version)='unknown' OR
                      prompt_sha256 IS NULL OR build_id IS NULL OR adapter IS NULL OR btrim(adapter)='' OR lower(adapter)='unknown' OR
                      frame_width_px IS NULL OR every_s IS NULL OR btrim(postprocess_version)='' OR lower(postprocess_version)='unknown')) AS unknown_pipeline_owners
              FROM initial
            """,until,from,until));
        result.put("basis","initial server-received sessions; relabel result reads excluded when linked before until");
        result.put("video_deduplication","client-reported SHA per owner; not proof of model input identity");
        result.put("frame_basis","only dissatisfaction sessions with explicit second ranges and decoded retained original PTS; overlapping ranges unioned; no range, unanswered or unverified frame indices are unmeasured; not an all-video ratio");
        return result;
    }

    private static BigDecimal ratio(long n,long d) {return d==0?null:BigDecimal.valueOf(n).divide(BigDecimal.valueOf(d),12,RoundingMode.HALF_UP);}

    private long[] frameSample(UUID session,OffsetDateTime until) throws Exception {
        var evidence=db.queryForList("""
            SELECT e.video_sha256,e.size_bytes,e.pts_sha256,e.time_base_num,e.time_base_den,e.original_pts::text AS pts,e.frame_count
              FROM app_service.review_frame_evidence e JOIN app_service.record_video v ON v.upload_id=e.upload_id
             WHERE e.review_id=? AND e.created_at<? AND v.superseded_at IS NULL AND v.purged_at IS NULL
               AND coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id=e.record_id ORDER BY c.seq DESC LIMIT 1),false)
             ORDER BY e.created_at DESC LIMIT 1
            """,session,until);
        if(evidence.isEmpty()) return null;
        var events=db.queryForList("SELECT payload::text FROM app_service.review_event WHERE session_id=? AND kind='dissatisfied' AND received_at<?",String.class,session,until);
        var ranges=new ArrayList<ReviewFrameProbe.Range>();
        for(String raw:events){
            var payload=json.readTree(raw);
            if(payload.path("problem_frames").isArray() && !payload.path("problem_frames").isEmpty()) return null;
            if(payload.path("problem_seconds").isArray()) for(var range:payload.path("problem_seconds"))
                ranges.add(new ReviewFrameProbe.Range(new BigDecimal(range.path("start_s").asString()),new BigDecimal(range.path("end_s").asString())));
        }
        if(ranges.isEmpty()) return null;
        var e=evidence.get(0); var pts=json.readValue((String)e.get("pts"),new tools.jackson.core.type.TypeReference<List<Long>>(){});
        var manifest=new ReviewFrameProbe.Evidence((String)e.get("video_sha256"),((Number)e.get("size_bytes")).longValue(),(String)e.get("pts_sha256"),((Number)e.get("time_base_num")).longValue(),((Number)e.get("time_base_den")).longValue(),pts);
        return new long[]{pts.size(),ReviewFrameProbe.count(manifest,ranges)};
    }
}
