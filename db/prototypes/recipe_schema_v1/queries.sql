-- Read-only examples; all names qualified for the caller's default search_path.
SELECT s.id,s.kind,s.sealed,s.active_seconds,COUNT(a.id) AS label_count,COUNT(DISTINCT a.fact_id) AS distinct_facts
FROM recipe_pilot.annotation_set s LEFT JOIN recipe_pilot.annotation a ON a.set_id=s.id
GROUP BY s.id ORDER BY s.id;

SELECT a.id,a.term_code,a.track,a.start_lo_s,a.start_hi_s,a.end_lo_s,a.end_hi_s,
       o.description_ko,o.evidence_kind,f.uri,f.pts_s AS clip_presentation_time_s,
       f.native_pts,f.time_base_num,f.time_base_den,r.x_px,r.y_px,r.width_px,r.height_px
FROM recipe_pilot.annotation a
JOIN recipe_pilot.annotation_evidence e ON e.annotation_id=a.id
JOIN recipe_pilot.observation o ON o.id=e.observation_id
JOIN recipe_pilot.observation_sample os ON os.observation_id=o.id
JOIN recipe_pilot.frame_sample f ON f.id=os.sample_id
LEFT JOIN recipe_pilot.sample_roi r ON r.id=os.roi_id
WHERE a.set_id='proposal-fixture' ORDER BY a.start_estimate_s,a.id;

SELECT * FROM recipe_pilot.recipe_observed_occurrences ORDER BY step_id,occurrence_no;

-- These are interval envelope bounds, not active manipulation time across gaps.
SELECT step_id,occurrence_no,GREATEST(0,end_lo_s-start_hi_s) AS envelope_duration_lo_s,
       end_hi_s-start_lo_s AS envelope_duration_hi_s
FROM recipe_pilot.recipe_observed_occurrences WHERE set_id='proposal-fixture';

SELECT st.title_ko,st.requirement,j.applicability,j.performance_status,j.compliance_status,j.reason_code,j.reason
FROM recipe_pilot.recipe_step_assessment j
JOIN recipe_pilot.recipe_step st ON st.recipe_version_id=j.recipe_version_id AND st.id=j.step_id
ORDER BY st.id;

SELECT * FROM recipe_pilot.final_boundary_metrics;

-- Unmatched labels are retained. Lack of alignment alone does not prove an unexpected or missing action.
SELECT a.id,a.term_code,a.track,a.reason_summary FROM recipe_pilot.annotation a
WHERE a.set_id='proposal-fixture' AND a.observation_status='observed' AND NOT EXISTS(
  SELECT 1 FROM recipe_pilot.recipe_step_alignment x WHERE x.annotation_id=a.id AND x.match_status <> 'rejected'
);
