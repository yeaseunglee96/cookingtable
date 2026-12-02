package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.time.OffsetDateTime;
import java.util.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Admin-only, time-bounded cohort discovery and per-reading pseudonymous review export. */
@RestController
@RequestMapping("/api/app/v1/admin/reviews")
class ReviewExportApi {
    private final JdbcTemplate db; private final JsonMapper json=JsonMapper.builder().build();
    ReviewExportApi(JdbcTemplate db){this.db=db;}
    static void period(OffsetDateTime from,OffsetDateTime until) {
        if(!from.isBefore(until) || until.isAfter(OffsetDateTime.now())) throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"use a completed [from,until) period");
    }
    @GetMapping("/cohorts")
    ResponseEntity<Map<String,Object>> cohorts(@Caller.Admin String admin,@RequestParam OffsetDateTime from,@RequestParam OffsetDateTime until) {
        period(from,until);
        var rows=db.queryForList("""
            SELECT r.id AS read_id,r.requested_model,r.model,r.prompt_version,r.prompt_sha256,r.build_id,
                   d.steps_sha256,d.postprocess_version,
                   count(*) FILTER (WHERE s.previous_review_id IS NULL) AS initial_sessions,
                   count(DISTINCT s.user_id) FILTER (WHERE s.previous_review_id IS NULL) AS initial_owners,
                   count(*) FILTER (WHERE s.previous_review_id IS NULL AND EXISTS
                     (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind IN ('accepted_unchanged','corrected','dissatisfied'))) AS answered_sessions,
                   count(*) FILTER (WHERE s.previous_review_id IS NOT NULL) AS followup_sessions
              FROM app_service.review_session s JOIN app_service.step_read r ON r.id=s.read_id
              JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE s.created_at>=? AND s.created_at<?
             GROUP BY r.id,d.steps_sha256,d.postprocess_version ORDER BY r.id LIMIT 501
            """,until,from,until);
        boolean truncated=rows.size()>500; if(truncated) rows=rows.subList(0,500);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("from",from,"until",until,"basis","server_received_sessions","truncated",truncated,"cohorts",rows));
    }
    @GetMapping("/export")
    ResponseEntity<Map<String,Object>> export(@Caller.Admin String admin,@RequestParam OffsetDateTime from,@RequestParam OffsetDateTime until,@RequestParam UUID read_id) throws Exception {
        period(from,until);
        var versions=db.queryForList("""
            SELECT r.id AS read_id,r.requested_model,r.model,r.prompt_version,r.prompt_sha256,r.build_id,
                   d.steps::text AS steps,d.steps_sha256,d.postprocess_version
              FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=?
            """,read_id);
        if(versions.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var version=new LinkedHashMap<String,Object>(versions.get(0));version.put("steps",json.readTree((String)version.get("steps")));
        var rows=db.queryForList("""
            SELECT s.id,s.user_id,s.previous_review_id,CASE WHEN coalesce(s.video_sha256,c.video_sha256) IS NULL THEN 'unknown' ELSE 'client_reported' END AS video_identity_source,
                   s.video_duration_s,s.client_observed_at,s.created_at,coalesce(s.video_sha256,c.video_sha256) AS video_sha256,coalesce(s.video_size_bytes,c.video_size_bytes) AS video_size_bytes
              FROM app_service.review_session s LEFT JOIN app_service.review_video_claim c ON c.review_id=s.id
             WHERE s.read_id=? AND s.created_at>=? AND s.created_at<? ORDER BY s.created_at,s.id LIMIT 501
            """,read_id,from,until);
        if(rows.size()>500) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE,"narrow the period");
        byte[] key=new byte[32];new SecureRandom().nextBytes(key);List<Map<String,Object>> sessions=new ArrayList<>();
        Map<String,Map<String,Object>> linkedVersions=new LinkedHashMap<>();
        for(var row:rows) {
            UUID id=(UUID)row.get("id"),user=(UUID)row.get("user_id");
            Map<String,Object> item=new LinkedHashMap<>();item.put("review_alias",alias(key,id));item.put("participant_alias",alias(key,user));
            item.put("previous_review_alias",row.get("previous_review_id")==null?null:alias(key,(UUID)row.get("previous_review_id")));
            for(String k:List.of("video_identity_source","video_duration_s","client_observed_at","created_at","video_sha256","video_size_bytes")) item.put(k,row.get(k));
            var events=db.queryForList("SELECT id,kind,payload::text AS payload,received_at FROM app_service.review_event WHERE session_id=? AND received_at<? ORDER BY received_at,id LIMIT 501",id,until);
            var revisions=db.queryForList("SELECT id,steps::text AS steps,parent_revision_id,changes::text AS changes,created_at FROM app_service.review_revision WHERE session_id=? AND created_at<? ORDER BY created_at,id LIMIT 501",id,until);
            if(events.size()>500 || revisions.size()>500) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE,"review history exceeds export limit");
            var safeEvents=new ArrayList<Map<String,Object>>(); var problemRanges=new ArrayList<ReviewFrameProbe.Range>();
            for(var e:events) {
                JsonNode payload=json.readTree((String)e.get("payload"));Map<String,Object> safe=new LinkedHashMap<>();
                if("dissatisfied".equals(e.get("kind")) && payload.path("problem_seconds").isArray())
                    for(var range:payload.path("problem_seconds")) problemRanges.add(new ReviewFrameProbe.Range(new java.math.BigDecimal(range.path("start_s").asString()),new java.math.BigDecimal(range.path("end_s").asString())));
                if("relabel_result".equals(e.get("kind")) && payload.hasNonNull("result_read_id")) {
                    UUID linkedRead=UUID.fromString(payload.path("result_read_id").asString());String linkedAlias=alias(key,linkedRead);
                    var linked=db.queryForList("""
                        SELECT r.requested_model,r.model,r.prompt_version,r.prompt_sha256,r.build_id,
                               d.steps::text AS steps,d.steps_sha256,d.postprocess_version
                          FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id
                         WHERE r.id=? AND r.user_id=?
                        """,linkedRead,user);
                    if(!linked.isEmpty()) {
                        var details=new LinkedHashMap<String,Object>(linked.get(0));details.put("steps",json.readTree((String)details.get("steps")));
                        details.put("read_alias",linkedAlias);details.put("video_match",payload.path("video_match").asString());linkedVersions.put(linkedAlias,details);
                    }
                }
                for(String k:List.of("revision","accepted_steps","problem_seconds","problem_frames","reported_frame_count","reasons","satisfaction","video_match")) if(payload.has(k)) safe.put(k,payload.get(k));
                for(String k:List.of("reference_event_id","result_read_id","review_revision_id","rating_id")) if(payload.hasNonNull(k)) safe.put(k.replace("_id","_alias"),alias(key,UUID.fromString(payload.get(k).asString())));
                safeEvents.add(Map.of("event_alias",alias(key,(UUID)e.get("id")),"kind",e.get("kind"),"received_at",e.get("received_at"),"payload",safe));
            }
            var safeRevisions=new ArrayList<Map<String,Object>>();
            for(var r:revisions) {
                Map<String,Object> revisionItem=new LinkedHashMap<>();
                revisionItem.put("revision_alias",alias(key,(UUID)r.get("id")));
                revisionItem.put("parent_revision_alias",r.get("parent_revision_id")==null?null:alias(key,(UUID)r.get("parent_revision_id")));
                revisionItem.put("steps",json.readTree((String)r.get("steps")));
                if(r.get("changes")==null) revisionItem.put("changes",null);
                else {
                    var changes=new ArrayList<Map<String,Object>>();
                    for(var change:json.readTree((String)r.get("changes")))
                        changes.add(Map.of("kind",change.path("kind"),"before",change.path("before"),"after",change.path("after"),"client_changed_at",change.path("client_changed_at")));
                    revisionItem.put("changes",changes);
                }
                revisionItem.put("created_at",r.get("created_at")); safeRevisions.add(revisionItem);
            }
            item.put("events",safeEvents);item.put("revisions",safeRevisions);
            var evidence=db.queryForList("""
                SELECT e.video_sha256,e.size_bytes,e.pts_sha256,e.time_base_num,e.time_base_den,e.original_pts::text AS original_pts,e.frame_count
                  FROM app_service.review_frame_evidence e JOIN app_service.record_video v ON v.upload_id=e.upload_id
                 WHERE e.review_id=? AND e.created_at<? AND v.superseded_at IS NULL AND v.purged_at IS NULL
                   AND coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id=e.record_id ORDER BY c.seq DESC LIMIT 1),false)
                 ORDER BY e.created_at DESC LIMIT 1
                """,id,until);
            if(evidence.isEmpty()) item.put("frame_evidence",null);
            else {
                var e=evidence.get(0);var pts=json.readValue((String)e.get("original_pts"),new tools.jackson.core.type.TypeReference<List<Long>>(){});
                var manifest=new ReviewFrameProbe.Evidence((String)e.get("video_sha256"),((Number)e.get("size_bytes")).longValue(),(String)e.get("pts_sha256"),((Number)e.get("time_base_num")).longValue(),((Number)e.get("time_base_den")).longValue(),pts);
                long n=ReviewFrameProbe.count(manifest,problemRanges);Map<String,Object> frame=new LinkedHashMap<>();
                frame.put("source_sha256",e.get("video_sha256"));frame.put("pts_sha256",e.get("pts_sha256"));frame.put("frame_count",e.get("frame_count"));frame.put("problem_frame_count",problemRanges.isEmpty()?null:n);
                frame.put("problem_frame_ratio",problemRanges.isEmpty()?null:java.math.BigDecimal.valueOf(n).divide(java.math.BigDecimal.valueOf(pts.size()),12,java.math.RoundingMode.HALF_UP));
                frame.put("mapping","decoded_pts_relative_to_first_frame_half_open");frame.put("review_video_binding","client_asserted");frame.put("verified_same_video_quality_ratio",null);
                item.put("frame_evidence",frame);
            }
            sessions.add(item);
        }
        var usage=db.queryForList("""
            SELECT model,stage,count(*) AS calls,count(*) FILTER (WHERE NOT ok) AS failed_calls,
                   sum(input_tokens) AS input_tokens,sum(output_tokens) AS output_tokens,sum(cache_read) AS cache_read_tokens,sum(ms) AS elapsed_ms
              FROM app_service.read_usage WHERE read_id=? AND created_at<? GROUP BY model,stage ORDER BY model,stage
            """,read_id,until);
        var denominators=db.queryForMap("""
            SELECT count(*) FILTER (WHERE s.previous_review_id IS NULL) AS initial_sessions,
                   count(DISTINCT s.user_id) FILTER (WHERE s.previous_review_id IS NULL) AS initial_owners,
                   count(*) FILTER (WHERE s.previous_review_id IS NULL AND EXISTS
                     (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind IN ('accepted_unchanged','corrected','dissatisfied'))) AS answered_sessions,
                   count(*) FILTER (WHERE s.previous_review_id IS NOT NULL) AS followup_sessions
              FROM app_service.review_session s WHERE s.read_id=? AND s.created_at>=? AND s.created_at<?
            """,until,read_id,from,until);
        Map<String,Object> out=new LinkedHashMap<>();out.put("from",from);out.put("until",until);out.put("cohort",version);out.put("denominators",denominators);out.put("sessions",sessions);out.put("read_usage",usage);out.put("cost",null);out.put("read_usage_scope","all_recorded_calls_for_read_before_until");
        out.put("exported_at",OffsetDateTime.now());out.put("usage_observed_at",OffsetDateTime.now());out.put("linked_result_versions",linkedVersions.values());
        out.put("privacy","pseudonymous_per_export_comments_omitted_labels_and_video_hash_can_identify");
        out.put("interpretation","user_feedback_not_reviewed_ground_truth; token_zero_may_be_default; unverified_video_links_are_not_comparisons; dissatisfaction_and_final_completion_can_overlap");
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(out);
    }
    private static String alias(byte[] key,UUID id) throws Exception {
        Mac mac=Mac.getInstance("HmacSHA256");mac.init(new SecretKeySpec(key,"HmacSHA256"));
        return HexFormat.of().formatHex(mac.doFinal(id.toString().getBytes(StandardCharsets.UTF_8))).substring(0,24);
    }
}
