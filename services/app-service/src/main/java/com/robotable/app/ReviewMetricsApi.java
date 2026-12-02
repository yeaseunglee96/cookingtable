package com.robotable.app;

import java.time.OffsetDateTime;
import java.util.*;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/** Counts server-received sessions, never the planned recruitment target. */
@RestController
@RequestMapping("/api/app/v1/admin/reviews")
class ReviewMetricsApi {
    private final JdbcTemplate db;
    ReviewMetricsApi(JdbcTemplate db) { this.db=db; }
    @GetMapping("/summary")
    Map<String,Object> summary(@Caller.Admin String admin,@RequestParam OffsetDateTime from,@RequestParam OffsetDateTime until,
                               @RequestParam(required=false) UUID read_id,@RequestParam(required=false) String build_id) {
        if(!from.isBefore(until) || until.isAfter(OffsetDateTime.now()) || (build_id!=null && !build_id.matches("[0-9a-f]{16}")))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"use a completed [from,until) period and valid build id");
        var result=new LinkedHashMap<String,Object>(db.queryForMap("""
            WITH cohort AS (
              SELECT s.id,s.user_id,s.previous_review_id,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind IN ('accepted_unchanged','corrected','dissatisfied')) answered,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='accepted_unchanged') accepted,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='corrected') corrected,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='dissatisfied') dissatisfied,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='abandoned') abandoned,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='relabel_requested') relabel_requested,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='relabel_result' AND e.payload->>'video_match'='unverified') relabel_result_unverified,
                EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='followup_satisfaction') followup_satisfaction,
                (SELECT count(*) FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='dissatisfied') dissatisfaction_events,
                (SELECT count(*) FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='followup_satisfaction' AND e.payload->>'satisfaction'='satisfied') followup_satisfied,
                (SELECT count(*) FROM app_service.review_event e WHERE e.session_id=s.id AND e.received_at<? AND e.kind='followup_satisfaction' AND e.payload->>'satisfaction'='dissatisfied') followup_dissatisfied
              FROM app_service.review_session s JOIN app_service.step_read sr ON sr.id=s.read_id
              WHERE s.created_at>=? AND s.created_at<? AND (?::uuid IS NULL OR s.read_id=?::uuid)
                AND (?::text IS NULL OR sr.build_id=?::text)
            )
            SELECT count(*) FILTER (WHERE previous_review_id IS NULL) AS eligible_sessions,
                   count(DISTINCT user_id) FILTER (WHERE previous_review_id IS NULL) AS eligible_owners,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND answered) AS answered_sessions,
                   count(DISTINCT user_id) FILTER (WHERE previous_review_id IS NULL AND answered) AS answered_owners,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND NOT answered) AS unanswered_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND accepted) AS accepted_unchanged_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND corrected) AS corrected_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND dissatisfied) AS dissatisfied_sessions,
                   coalesce(sum(dissatisfaction_events) FILTER (WHERE previous_review_id IS NULL),0) AS dissatisfaction_event_total,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND abandoned) AS sessions_with_abandonment,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND relabel_requested) AS relabel_requested_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND relabel_result_unverified) AS relabel_result_unverified_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND followup_satisfaction) AS followup_satisfaction_sessions,
                   coalesce(sum(followup_satisfied) FILTER (WHERE previous_review_id IS NULL),0) AS followup_explicit_satisfied_events,
                   coalesce(sum(followup_dissatisfied) FILTER (WHERE previous_review_id IS NULL),0) AS followup_explicit_dissatisfied_events,
                   count(*) FILTER (WHERE previous_review_id IS NOT NULL) AS followup_review_sessions,
                   count(*) FILTER (WHERE previous_review_id IS NULL AND answered)::numeric / nullif(count(*) FILTER (WHERE previous_review_id IS NULL),0) AS session_response_rate
              FROM cohort
            """,until,until,until,until,until,until,until,until,until,until,until,from,until,read_id,read_id,build_id,build_id));
        result.put("from",from); result.put("until",until); result.put("read_id",read_id); result.put("build_id",build_id);
        result.put("cohort_basis","server_received_initial_review_sessions");
        result.put("quality_counts_may_overlap",true);
        result.put("dissatisfied_definition","ever_dissatisfied_within_period; completion_counts_are_final_explicit_decisions");
        if(read_id==null) {
            for(String key:List.of("accepted_unchanged_sessions","corrected_sessions","dissatisfied_sessions","dissatisfaction_event_total",
                    "relabel_requested_sessions","relabel_result_unverified_sessions","followup_satisfaction_sessions","followup_explicit_satisfied_events","followup_explicit_dissatisfied_events")) result.put(key,null);
            result.put("quality_cohort",null);
        } else {
            var cohort=db.queryForList("""
                SELECT r.id AS read_id,r.requested_model,r.model,r.prompt_version,r.prompt_sha256,r.build_id,
                       d.steps_sha256,d.postprocess_version
                  FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=?
                """,read_id);
            result.put("quality_cohort",cohort.isEmpty()?null:cohort.get(0));
        }
        result.put("relabel_same_video_verified_sessions",null); // verification is unavailable, not an observed zero
        result.put("cost",null);
        return result;
    }
}
