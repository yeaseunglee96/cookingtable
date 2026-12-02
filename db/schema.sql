-- Draft PostgreSQL schema for S1-S4 and optional recipe comparison.
-- Creates a new namespace; fails if it already exists. No DROP or existing data edits.
BEGIN;
CREATE SCHEMA recipe_pilot;
SET LOCAL search_path = recipe_pilot, public;

CREATE TABLE vocabulary_version (
  id text PRIMARY KEY, version text NOT NULL, approval_state text NOT NULL CHECK (approval_state IN ('draft','company_approved')),
  approval_uri text, sealed boolean NOT NULL DEFAULT false,
  CHECK (approval_state <> 'company_approved' OR approval_uri IS NOT NULL)
);
CREATE TABLE vocabulary_term (
  vocabulary_id text NOT NULL REFERENCES vocabulary_version(id), code text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('action','state','ingredient')), label_ko text NOT NULL, label_en text NOT NULL,
  definition text NOT NULL, include_rule text NOT NULL, exclude_rule text NOT NULL, boundary_rule text NOT NULL,
  PRIMARY KEY (vocabulary_id,code)
);
CREATE TABLE vocabulary_alias (
  vocabulary_id text NOT NULL, term_code text NOT NULL, language_code text NOT NULL, alias text NOT NULL,
  PRIMARY KEY (vocabulary_id,language_code,alias), FOREIGN KEY (vocabulary_id,term_code) REFERENCES vocabulary_term(vocabulary_id,code)
);
CREATE TABLE vocabulary_track (
  vocabulary_id text NOT NULL, term_code text NOT NULL, track text NOT NULL CHECK (track IN ('segment','event','state')),
  PRIMARY KEY(vocabulary_id,term_code,track), FOREIGN KEY(vocabulary_id,term_code) REFERENCES vocabulary_term(vocabulary_id,code)
);
CREATE TABLE recipe_version (
  id text PRIMARY KEY, recipe_name text NOT NULL, version text NOT NULL,
  vocabulary_id text NOT NULL REFERENCES vocabulary_version(id), approval_state text NOT NULL CHECK(approval_state IN ('draft','company_approved')),
  source_uri text NOT NULL, sealed boolean NOT NULL DEFAULT false, UNIQUE(id,vocabulary_id)
);
CREATE TABLE recipe_step (
  recipe_version_id text NOT NULL, id text NOT NULL, vocabulary_id text NOT NULL, expected_term_code text NOT NULL,
  title_ko text NOT NULL, requirement text NOT NULL CHECK(requirement IN ('required','optional','conditional')),
  condition_note text, min_occurrences integer NOT NULL DEFAULT 1 CHECK(min_occurrences >= 1), max_occurrences integer,
  repeat_stop_note text, min_duration_s numeric(12,6), max_duration_s numeric(12,6),
  PRIMARY KEY(recipe_version_id,id), UNIQUE(recipe_version_id,id,vocabulary_id),
  FOREIGN KEY(recipe_version_id,vocabulary_id) REFERENCES recipe_version(id,vocabulary_id),
  FOREIGN KEY(vocabulary_id,expected_term_code) REFERENCES vocabulary_term(vocabulary_id,code),
  CHECK(max_occurrences IS NULL OR max_occurrences >= min_occurrences),
  CHECK(max_occurrences IS NOT NULL OR repeat_stop_note IS NOT NULL),
  CHECK((requirement='conditional') = (condition_note IS NOT NULL)),
  CHECK(min_duration_s IS NULL OR min_duration_s >= 0), CHECK(max_duration_s IS NULL OR (max_duration_s >= 0 AND (min_duration_s IS NULL OR max_duration_s >= min_duration_s)))
);
CREATE TABLE recipe_step_relation (
  recipe_version_id text NOT NULL, from_step_id text NOT NULL, to_step_id text NOT NULL,
  relation text NOT NULL CHECK(relation IN ('precedes','parallel_allowed')),
  PRIMARY KEY(recipe_version_id,from_step_id,to_step_id,relation),
  FOREIGN KEY(recipe_version_id,from_step_id) REFERENCES recipe_step(recipe_version_id,id),
  FOREIGN KEY(recipe_version_id,to_step_id) REFERENCES recipe_step(recipe_version_id,id), CHECK(from_step_id <> to_step_id)
);
CREATE TABLE video (
  id text PRIMARY KEY, uri text NOT NULL, sha256 text NOT NULL CHECK(sha256 ~ '^[a-f0-9]{64}$'),
  duration_s numeric(12,6) NOT NULL CHECK(duration_s > 0), width_px integer NOT NULL CHECK(width_px > 0), height_px integer NOT NULL CHECK(height_px > 0),
  nominal_fps numeric(10,4) CHECK(nominal_fps > 0), source_offset_s numeric(12,6) NOT NULL DEFAULT 0 CHECK(source_offset_s >= 0),
  recipe_version_id text REFERENCES recipe_version(id), dataset_split text NOT NULL CHECK(dataset_split IN ('development','validation','test','unassigned')),
  development_exposed boolean NOT NULL DEFAULT false, is_fixture boolean NOT NULL DEFAULT false,
  CHECK(dataset_split <> 'test' OR NOT development_exposed)
);
CREATE TABLE pipeline_run (
  id text PRIMARY KEY, video_id text NOT NULL REFERENCES video(id), vocabulary_id text NOT NULL REFERENCES vocabulary_version(id),
  stage text NOT NULL CHECK(stage IN ('S1','S2','S3','S4','recipe_compare','human_import')),
  parent_run_id text, producer text NOT NULL, model_id text, model_version text, code_revision text,
  prompt_sha256 text CHECK(prompt_sha256 ~ '^[a-f0-9]{64}$'), config_snapshot jsonb NOT NULL CHECK(jsonb_typeof(config_snapshot)='object'),
  started_at timestamptz NOT NULL, completed_at timestamptz NOT NULL, elapsed_ms numeric(15,3) NOT NULL CHECK(elapsed_ms >= 0),
  selected_frame_count integer NOT NULL DEFAULT 0 CHECK(selected_frame_count >= 0), vlm_calls integer NOT NULL DEFAULT 0 CHECK(vlm_calls >= 0),
  input_tokens integer CHECK(input_tokens >= 0), output_tokens integer CHECK(output_tokens >= 0),
  api_cost numeric(15,6) CHECK(api_cost >= 0), cost_currency text, sealed boolean NOT NULL DEFAULT false, UNIQUE(id,video_id,vocabulary_id), UNIQUE(id,video_id),
  FOREIGN KEY(parent_run_id,video_id,vocabulary_id) REFERENCES pipeline_run(id,video_id,vocabulary_id),
  CHECK(completed_at >= started_at), CHECK((api_cost IS NULL) = (cost_currency IS NULL))
);
CREATE TABLE frame_sample (
  id text PRIMARY KEY, video_id text NOT NULL REFERENCES video(id), pts_s numeric(12,6) NOT NULL CHECK(pts_s >= 0),
  decode_index bigint CHECK(decode_index >= 0), uri text NOT NULL, sha256 text CHECK(sha256 ~ '^[a-f0-9]{64}$'),
  output_width_px integer NOT NULL CHECK(output_width_px > 0), output_height_px integer NOT NULL CHECK(output_height_px > 0),
  resize_method text NOT NULL, color_space text NOT NULL, UNIQUE(id,video_id),
  native_pts bigint, time_base_num integer, time_base_den integer,
  CHECK((native_pts IS NULL AND time_base_num IS NULL AND time_base_den IS NULL) OR (native_pts IS NOT NULL AND time_base_num IS NOT NULL AND time_base_den IS NOT NULL AND time_base_num > 0 AND time_base_den > 0))
);
CREATE TABLE sample_roi (
  id text PRIMARY KEY, sample_id text NOT NULL, video_id text NOT NULL, x_px integer NOT NULL CHECK(x_px >= 0), y_px integer NOT NULL CHECK(y_px >= 0),
  width_px integer NOT NULL CHECK(width_px > 0), height_px integer NOT NULL CHECK(height_px > 0),
  uri text NOT NULL, FOREIGN KEY(sample_id,video_id) REFERENCES frame_sample(id,video_id), UNIQUE(id,video_id), UNIQUE(id,sample_id,video_id)
);
CREATE TABLE scan_signal (
  run_id text NOT NULL, sample_id text NOT NULL, video_id text NOT NULL, metric text NOT NULL,
  value numeric(20,8) NOT NULL, unit text NOT NULL,
  PRIMARY KEY(run_id,sample_id,metric), FOREIGN KEY(run_id,video_id) REFERENCES pipeline_run(id,video_id), FOREIGN KEY(sample_id,video_id) REFERENCES frame_sample(id,video_id)
);
CREATE TABLE transition_candidate (
  id text PRIMARY KEY, run_id text NOT NULL, video_id text NOT NULL, pts_s numeric(12,6) NOT NULL CHECK(pts_s >= 0),
  rank integer NOT NULL CHECK(rank > 0), score numeric(20,8), signal_metric text NOT NULL,
  UNIQUE(run_id,rank), FOREIGN KEY(run_id,video_id) REFERENCES pipeline_run(id,video_id)
);
CREATE TABLE selected_sample (
  run_id text NOT NULL, sample_id text NOT NULL, video_id text NOT NULL, sampling_reason text NOT NULL CHECK(sampling_reason IN ('sparse_grid','candidate_dense','review_request','human_reference')),
  PRIMARY KEY(run_id,sample_id), FOREIGN KEY(run_id,video_id) REFERENCES pipeline_run(id,video_id), FOREIGN KEY(sample_id,video_id) REFERENCES frame_sample(id,video_id)
);
CREATE TABLE model_response (
  id text PRIMARY KEY, run_id text NOT NULL, video_id text NOT NULL, response_snapshot jsonb NOT NULL,
  FOREIGN KEY(run_id,video_id) REFERENCES pipeline_run(id,video_id)
);
CREATE TABLE observation (
  id text PRIMARY KEY, video_id text NOT NULL REFERENCES video(id), vocabulary_id text NOT NULL REFERENCES vocabulary_version(id),
  source_kind text NOT NULL CHECK(source_kind IN ('cv','model','human','draft_import')),
  run_id text, observer_id text, description_ko text NOT NULL,
  evidence_kind text NOT NULL CHECK(evidence_kind IN ('direct_visible','before_after','cv_signal')),
  from_s numeric(12,6) NOT NULL CHECK(from_s >= 0), to_s numeric(12,6) NOT NULL CHECK(to_s >= from_s),
  ingredient_term_code text, quantity_value numeric(15,6), quantity_unit text, temperature_c numeric(8,3),
  attribute_basis text NOT NULL DEFAULT 'unknown' CHECK(attribute_basis IN ('unknown','visible','instrument','inferred')),
  UNIQUE(id,video_id,vocabulary_id), UNIQUE(id,video_id),
  FOREIGN KEY(run_id,video_id,vocabulary_id) REFERENCES pipeline_run(id,video_id,vocabulary_id),
  FOREIGN KEY(vocabulary_id,ingredient_term_code) REFERENCES vocabulary_term(vocabulary_id,code),
  CHECK((quantity_value IS NULL) = (quantity_unit IS NULL)), CHECK(quantity_value IS NULL OR quantity_value >= 0),
  CHECK(attribute_basis <> 'unknown' OR (ingredient_term_code IS NULL AND quantity_value IS NULL AND temperature_c IS NULL)),
  CHECK(source_kind NOT IN ('cv','model') OR run_id IS NOT NULL), CHECK(source_kind <> 'human' OR observer_id IS NOT NULL),
  CHECK(source_kind <> 'cv' OR evidence_kind='cv_signal')
);
CREATE TABLE observation_sample (
  observation_id text NOT NULL, sample_id text NOT NULL, video_id text NOT NULL, roi_id text,
  PRIMARY KEY(observation_id,sample_id), FOREIGN KEY(observation_id,video_id) REFERENCES observation(id,video_id),
  FOREIGN KEY(sample_id,video_id) REFERENCES frame_sample(id,video_id), FOREIGN KEY(roi_id,sample_id,video_id) REFERENCES sample_roi(id,sample_id,video_id)
);
CREATE TABLE annotation_set (
  id text PRIMARY KEY, video_id text NOT NULL REFERENCES video(id), vocabulary_id text NOT NULL REFERENCES vocabulary_version(id),
  kind text NOT NULL CHECK(kind IN ('proposal','independent_human','review_correction','adjudicated_reference')),
  parent_set_id text, creator_id text NOT NULL, reviewed_full_video boolean NOT NULL DEFAULT false,
  sealed boolean NOT NULL DEFAULT false, active_seconds numeric(15,3) CHECK(active_seconds >= 0),
  UNIQUE(id,video_id,vocabulary_id), UNIQUE(id,video_id),
  FOREIGN KEY(parent_set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  CHECK(kind <> 'independent_human' OR parent_set_id IS NULL), CHECK(kind <> 'review_correction' OR parent_set_id IS NOT NULL),
  CHECK(NOT sealed OR kind NOT IN ('independent_human','adjudicated_reference') OR reviewed_full_video)
);
CREATE TABLE annotation_fact (
  set_id text NOT NULL, id text NOT NULL, video_id text NOT NULL,
  PRIMARY KEY(set_id,id), UNIQUE(set_id,id,video_id), FOREIGN KEY(set_id,video_id) REFERENCES annotation_set(id,video_id)
);
CREATE TABLE adjudication_source (
  adjudicated_set_id text NOT NULL, source_set_id text NOT NULL, video_id text NOT NULL, vocabulary_id text NOT NULL,
  PRIMARY KEY(adjudicated_set_id,source_set_id),
  FOREIGN KEY(adjudicated_set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  FOREIGN KEY(source_set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  CHECK(adjudicated_set_id <> source_set_id)
);
CREATE TABLE annotation (
  id text PRIMARY KEY, set_id text NOT NULL, fact_id text NOT NULL, video_id text NOT NULL, vocabulary_id text NOT NULL,
  term_code text, track text NOT NULL CHECK(track IN ('segment','event','state')), subject_id text NOT NULL,
  observation_status text NOT NULL CHECK(observation_status IN ('observed','unknown','unobservable')),
  unknown_reason text CHECK(unknown_reason IN ('occluded','outside_frame','not_sampled','ambiguous','insufficient_resolution')),
  start_lo_s numeric(12,6) NOT NULL CHECK(start_lo_s >= 0), start_estimate_s numeric(12,6) NOT NULL, start_hi_s numeric(12,6) NOT NULL,
  end_lo_s numeric(12,6) NOT NULL, end_estimate_s numeric(12,6) NOT NULL, end_hi_s numeric(12,6) NOT NULL,
  start_truncated boolean NOT NULL DEFAULT false, end_truncated boolean NOT NULL DEFAULT false,
  confidence text NOT NULL CHECK(confidence IN ('high','medium','low','unassessed')), reason_summary text NOT NULL,
  run_id text, supersedes_annotation_id text,
  UNIQUE(id,set_id,video_id,vocabulary_id), UNIQUE(id,set_id,video_id), UNIQUE(id,video_id,vocabulary_id),
  UNIQUE(set_id,fact_id,track),
  FOREIGN KEY(set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  FOREIGN KEY(set_id,fact_id,video_id) REFERENCES annotation_fact(set_id,id,video_id),
  FOREIGN KEY(vocabulary_id,term_code,track) REFERENCES vocabulary_track(vocabulary_id,term_code,track),
  FOREIGN KEY(run_id,video_id,vocabulary_id) REFERENCES pipeline_run(id,video_id,vocabulary_id),
  FOREIGN KEY(supersedes_annotation_id,video_id,vocabulary_id) REFERENCES annotation(id,video_id,vocabulary_id),
  CHECK(start_lo_s <= start_estimate_s AND start_estimate_s <= start_hi_s),
  CHECK(end_lo_s <= end_estimate_s AND end_estimate_s <= end_hi_s),
  CHECK(start_estimate_s <= end_estimate_s AND start_lo_s <= end_lo_s AND start_hi_s <= end_hi_s),
  CHECK((observation_status='observed' AND term_code IS NOT NULL AND unknown_reason IS NULL) OR (observation_status <> 'observed' AND term_code IS NULL AND unknown_reason IS NOT NULL))
);
CREATE TABLE annotation_evidence (
  annotation_id text NOT NULL, observation_id text NOT NULL, video_id text NOT NULL, vocabulary_id text NOT NULL,
  PRIMARY KEY(annotation_id,observation_id), FOREIGN KEY(annotation_id,video_id,vocabulary_id) REFERENCES annotation(id,video_id,vocabulary_id),
  FOREIGN KEY(observation_id,video_id,vocabulary_id) REFERENCES observation(id,video_id,vocabulary_id)
);
CREATE TABLE coverage_interval (
  id text PRIMARY KEY, set_id text NOT NULL, video_id text NOT NULL,
  from_s numeric(12,6) NOT NULL CHECK(from_s >= 0), to_s numeric(12,6) NOT NULL CHECK(to_s > from_s),
  review_mode text NOT NULL CHECK(review_mode IN ('sparse_samples','continuous_video')),
  visibility text NOT NULL CHECK(visibility IN ('visible','occluded','outside_frame','unknown')),
  reviewer_id text NOT NULL, FOREIGN KEY(set_id,video_id) REFERENCES annotation_set(id,video_id)
);
CREATE TABLE review_decision (
  id text PRIMARY KEY, annotation_id text NOT NULL, set_id text NOT NULL, video_id text NOT NULL,
  -- The reviewer chooses only accept/reject. The application supplies identity,
  -- timing and proposal context; no reason text or label editing is required.
  reviewer_id text NOT NULL, decision text NOT NULL CHECK(decision IN ('accept','reject')),
  reason text NOT NULL DEFAULT '',
  active_seconds numeric(15,3) NOT NULL DEFAULT 0 CHECK(active_seconds >= 0), created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(annotation_id,set_id,video_id) REFERENCES annotation(id,set_id,video_id)
);
CREATE TABLE recipe_step_alignment (
  id text PRIMARY KEY, recipe_version_id text NOT NULL, step_id text NOT NULL, vocabulary_id text NOT NULL,
  set_id text NOT NULL, video_id text NOT NULL, annotation_id text NOT NULL, occurrence_no integer NOT NULL CHECK(occurrence_no > 0),
  match_status text NOT NULL CHECK(match_status IN ('proposed','confirmed','rejected')), reason text NOT NULL,
  FOREIGN KEY(recipe_version_id,step_id,vocabulary_id) REFERENCES recipe_step(recipe_version_id,id,vocabulary_id),
  FOREIGN KEY(annotation_id,set_id,video_id,vocabulary_id) REFERENCES annotation(id,set_id,video_id,vocabulary_id),
  UNIQUE(recipe_version_id,step_id,set_id,occurrence_no,annotation_id)
);
CREATE TABLE recipe_step_assessment (
  id text PRIMARY KEY, recipe_version_id text NOT NULL, step_id text NOT NULL, vocabulary_id text NOT NULL,
  set_id text NOT NULL, video_id text NOT NULL, opportunity_from_s numeric(12,6) NOT NULL CHECK(opportunity_from_s >= 0),
  opportunity_to_s numeric(12,6) NOT NULL CHECK(opportunity_to_s > opportunity_from_s),
  applicability text NOT NULL CHECK(applicability IN ('expected','not_expected','unknown')),
  performance_status text NOT NULL CHECK(performance_status IN ('performed','not_performed','indeterminate','not_applicable')),
  compliance_status text NOT NULL CHECK(compliance_status IN ('meets','violates','uncertain','not_assessed')),
  reason_code text NOT NULL CHECK(reason_code IN ('aligned','confirmed_absence','not_sampled','occluded','condition_unknown','optional_not_taken','prerequisite_unmet','duration_mismatch','repeat_mismatch','order_mismatch','partial')),
  reviewer_confirmed boolean NOT NULL DEFAULT false, reviewer_id text, reason text NOT NULL,
  FOREIGN KEY(recipe_version_id,step_id,vocabulary_id) REFERENCES recipe_step(recipe_version_id,id,vocabulary_id),
  FOREIGN KEY(set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  CHECK(performance_status <> 'not_performed' OR (applicability='expected' AND reviewer_confirmed AND reviewer_id IS NOT NULL)),
  CHECK(performance_status <> 'not_applicable' OR applicability='not_expected'),
  CHECK(NOT reviewer_confirmed OR reviewer_id IS NOT NULL)
);
CREATE TABLE evaluation_result (
  id text PRIMARY KEY, proposal_set_id text NOT NULL, reference_set_id text NOT NULL, video_id text NOT NULL, vocabulary_id text NOT NULL,
  scope text NOT NULL CHECK(scope IN ('final_boundary','human_boundary_agreement','semantic_segment','semantic_event','recipe_comparison')),
  protocol_version text NOT NULL, tolerance_s numeric(12,6) NOT NULL CHECK(tolerance_s >= 0), matching_policy text NOT NULL,
  matched integer NOT NULL CHECK(matched >= 0), predicted integer NOT NULL CHECK(predicted >= matched), reference_count integer NOT NULL CHECK(reference_count >= matched),
  matched_mae_s numeric(12,6) CHECK(matched_mae_s >= 0), selected_frame_count integer NOT NULL CHECK(selected_frame_count >= 0),
  created_at timestamptz NOT NULL, FOREIGN KEY(proposal_set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id),
  FOREIGN KEY(reference_set_id,video_id,vocabulary_id) REFERENCES annotation_set(id,video_id,vocabulary_id), CHECK(proposal_set_id <> reference_set_id),
  CHECK((matched=0 AND matched_mae_s IS NULL) OR (matched>0 AND matched_mae_s IS NOT NULL)),
  CHECK(scope NOT IN ('final_boundary','human_boundary_agreement') OR matched_mae_s IS NULL OR matched_mae_s <= tolerance_s)
);
CREATE TABLE training_export (
  id text PRIMARY KEY, set_id text NOT NULL, video_id text NOT NULL, vocabulary_id text NOT NULL, target_annotation_id text NOT NULL,
  input_cutoff_s numeric(12,6) NOT NULL CHECK(input_cutoff_s >= 0), label_target text NOT NULL CHECK(label_target IN ('interval_dataset','next_action')),
  uri text NOT NULL, sha256 text NOT NULL CHECK(sha256 ~ '^[a-f0-9]{64}$'), created_at timestamptz NOT NULL,
  FOREIGN KEY(target_annotation_id,set_id,video_id,vocabulary_id) REFERENCES annotation(id,set_id,video_id,vocabulary_id), UNIQUE(id,video_id)
);
CREATE TABLE training_input_sample (
  export_id text NOT NULL, sample_id text NOT NULL, video_id text NOT NULL,
  PRIMARY KEY(export_id,sample_id), FOREIGN KEY(export_id,video_id) REFERENCES training_export(id,video_id), FOREIGN KEY(sample_id,video_id) REFERENCES frame_sample(id,video_id)
);

-- Cross-row facts use triggers, not CHECK functions that query other tables.
CREATE FUNCTION reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only; create a new version or result', TG_TABLE_NAME; END $$;
CREATE FUNCTION seal_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP='DELETE' OR OLD.sealed OR NOT NEW.sealed OR (to_jsonb(NEW)-'sealed') <> (to_jsonb(OLD)-'sealed') THEN
    RAISE EXCEPTION '% only permits false-to-true sealing; other changes need a new version',TG_TABLE_NAME;
  END IF; RETURN NEW;
END $$;
CREATE FUNCTION guard_dictionary_child() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT sealed FROM vocabulary_version WHERE id=NEW.vocabulary_id FOR SHARE) THEN RAISE EXCEPTION 'Vocabulary is sealed'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_recipe_child() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT sealed FROM recipe_version WHERE id=NEW.recipe_version_id FOR UPDATE) THEN RAISE EXCEPTION 'Recipe is sealed'; END IF;
  IF TG_TABLE_NAME='recipe_step_relation' THEN
  IF NEW.relation='precedes' AND EXISTS (
    WITH RECURSIVE reachable(step_id) AS (
      SELECT NEW.to_step_id UNION SELECT r.to_step_id FROM recipe_step_relation r JOIN reachable p ON r.from_step_id=p.step_id
      WHERE r.recipe_version_id=NEW.recipe_version_id AND r.relation='precedes'
    ) SELECT 1 FROM reachable WHERE step_id=NEW.from_step_id
  ) THEN RAISE EXCEPTION 'Recipe precedence cycle'; END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_video() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.recipe_version_id IS NOT NULL AND NOT (SELECT sealed FROM recipe_version WHERE id=NEW.recipe_version_id) THEN RAISE EXCEPTION 'Bind a sealed recipe version'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_asset_bounds() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v video%ROWTYPE;
BEGIN
  SELECT * INTO v FROM video WHERE id=NEW.video_id;
  IF TG_TABLE_NAME='sample_roi' THEN
    IF NEW.x_px::bigint+NEW.width_px > v.width_px OR NEW.y_px::bigint+NEW.height_px > v.height_px THEN RAISE EXCEPTION 'ROI exceeds original frame bounds'; END IF;
  ELSIF TG_TABLE_NAME IN ('frame_sample','transition_candidate') THEN
    IF NEW.pts_s >= v.duration_s THEN RAISE EXCEPTION 'Sample/candidate PTS exceeds clip'; END IF;
  ELSIF TG_TABLE_NAME='annotation' THEN
    IF NEW.end_hi_s > v.duration_s THEN RAISE EXCEPTION 'Annotation uncertainty exceeds clip'; END IF;
    IF NEW.start_truncated AND (NEW.start_lo_s <> 0 OR NEW.start_estimate_s <> 0 OR NEW.start_hi_s <> 0) THEN RAISE EXCEPTION 'Truncated start must be the clip-start edge'; END IF;
    IF NEW.end_truncated AND (NEW.end_lo_s <> v.duration_s OR NEW.end_estimate_s <> v.duration_s OR NEW.end_hi_s <> v.duration_s) THEN RAISE EXCEPTION 'Truncated end must be the clip-end edge'; END IF;
  ELSIF TG_TABLE_NAME='recipe_step_assessment' THEN
    IF NEW.opportunity_to_s > v.duration_s THEN RAISE EXCEPTION 'Assessment window exceeds clip'; END IF;
  ELSE
    IF NEW.to_s > v.duration_s THEN RAISE EXCEPTION 'Observation/review interval exceeds clip'; END IF;
  END IF; RETURN NEW;
END $$;
CREATE FUNCTION guard_set() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP='INSERT' THEN
    IF NEW.sealed THEN RAISE EXCEPTION 'Insert open annotation set, populate evidence, then seal'; END IF;
    IF NOT (SELECT sealed FROM vocabulary_version WHERE id=NEW.vocabulary_id FOR SHARE) THEN RAISE EXCEPTION 'Use a sealed vocabulary snapshot'; END IF;
    IF NEW.parent_set_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM annotation_set WHERE id=NEW.parent_set_id) THEN RAISE EXCEPTION 'Parent set must already exist; self/cyclic lineage is invalid'; END IF;
    IF NEW.kind='adjudicated_reference' AND NEW.parent_set_id IS NOT NULL AND (SELECT kind FROM annotation_set WHERE id=NEW.parent_set_id) NOT IN ('independent_human','adjudicated_reference') THEN RAISE EXCEPTION 'Adjudication cannot inherit model proposals'; END IF;
    RETURN NEW;
  END IF;
  IF TG_OP='DELETE' OR OLD.sealed OR NOT NEW.sealed OR (to_jsonb(NEW)-'sealed') <> (to_jsonb(OLD)-'sealed') THEN RAISE EXCEPTION 'Set only supports sealing; corrections require a new set'; END IF;
  IF EXISTS(SELECT 1 FROM annotation a WHERE a.set_id=NEW.id AND a.observation_status='observed' AND NOT EXISTS(SELECT 1 FROM annotation_evidence e JOIN observation_sample os ON os.observation_id=e.observation_id WHERE e.annotation_id=a.id)) THEN RAISE EXCEPTION 'Observed labels require frame evidence before sealing'; END IF;
  IF NEW.kind IN ('independent_human','adjudicated_reference') AND EXISTS(SELECT 1 FROM annotation a LEFT JOIN annotation_evidence e ON e.annotation_id=a.id LEFT JOIN observation o ON o.id=e.observation_id WHERE a.set_id=NEW.id AND (a.run_id IS NOT NULL OR o.source_kind IN ('model','cv','draft_import'))) THEN RAISE EXCEPTION 'Independent references cannot use machine-produced labels/evidence'; END IF;
  IF EXISTS(SELECT 1 FROM annotation a WHERE a.set_id=NEW.id AND a.observation_status='observed' AND NOT EXISTS(SELECT 1 FROM annotation_evidence e JOIN observation o ON o.id=e.observation_id WHERE e.annotation_id=a.id AND o.evidence_kind <> 'cv_signal')) THEN RAISE EXCEPTION 'CV motion alone cannot support a semantic label'; END IF;
  IF EXISTS(SELECT 1 FROM annotation a JOIN pipeline_run r ON r.id=a.run_id WHERE a.set_id=NEW.id AND NOT r.sealed) THEN RAISE EXCEPTION 'Seal producing runs before sealing annotation set'; END IF;
  IF EXISTS(SELECT 1 FROM annotation a JOIN annotation_evidence e ON e.annotation_id=a.id JOIN observation o ON o.id=e.observation_id JOIN pipeline_run r ON r.id=o.run_id WHERE a.set_id=NEW.id AND NOT r.sealed) THEN RAISE EXCEPTION 'Seal observation source runs before sealing annotation set'; END IF;
  IF NEW.parent_set_id IS NOT NULL AND NOT (SELECT sealed FROM annotation_set WHERE id=NEW.parent_set_id) THEN RAISE EXCEPTION 'Seal parent set before its correction'; END IF;
  IF NEW.kind='independent_human' AND EXISTS(SELECT 1 FROM annotation a JOIN annotation_evidence e ON e.annotation_id=a.id JOIN observation o ON o.id=e.observation_id WHERE a.set_id=NEW.id AND o.observer_id IS DISTINCT FROM NEW.creator_id) THEN RAISE EXCEPTION 'Independent reference evidence must come from its own human reviewer'; END IF;
  IF NEW.kind='adjudicated_reference' AND (SELECT COUNT(DISTINCT s.creator_id) FROM adjudication_source x JOIN annotation_set s ON s.id=x.source_set_id WHERE x.adjudicated_set_id=NEW.id) < 2 THEN RAISE EXCEPTION 'Adjudication needs at least two independent human reviewers'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_set_child() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid text;
BEGIN
  sid := NEW.set_id;
  IF (SELECT sealed FROM annotation_set WHERE id=sid FOR SHARE) THEN RAISE EXCEPTION 'Set is sealed; create a new annotation set'; END IF;
  IF TG_TABLE_NAME='annotation' THEN
    IF (SELECT kind FROM annotation_set WHERE id=sid)='proposal' AND NEW.run_id IS NULL THEN RAISE EXCEPTION 'Proposal needs a producing run'; END IF;
    IF EXISTS(SELECT 1 FROM annotation WHERE set_id=sid AND fact_id=NEW.fact_id AND (term_code IS DISTINCT FROM NEW.term_code OR subject_id <> NEW.subject_id)) THEN RAISE EXCEPTION 'Same fact must keep semantic term and subject across tracks'; END IF;
    IF NEW.supersedes_annotation_id IS NOT NULL AND (SELECT set_id FROM annotation WHERE id=NEW.supersedes_annotation_id) IS DISTINCT FROM (SELECT parent_set_id FROM annotation_set WHERE id=sid) THEN RAISE EXCEPTION 'Correction must supersede an annotation in its parent set'; END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid text;
BEGIN
  SELECT set_id INTO sid FROM annotation WHERE id=NEW.annotation_id;
  IF (SELECT sealed FROM annotation_set WHERE id=sid FOR SHARE) THEN RAISE EXCEPTION 'Evidence cannot be attached to a sealed set'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_recipe_comparison() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE vid video%ROWTYPE;
BEGIN
  PERFORM 1 FROM annotation_set WHERE id=NEW.set_id FOR UPDATE;
  SELECT * INTO vid FROM video WHERE id=NEW.video_id;
  IF NEW.recipe_version_id IS DISTINCT FROM vid.recipe_version_id THEN RAISE EXCEPTION 'Recipe comparison must use video-bound recipe version'; END IF;
  IF NOT (SELECT sealed FROM annotation_set WHERE id=NEW.set_id) THEN RAISE EXCEPTION 'Compare a sealed annotation set'; END IF;
  IF TG_TABLE_NAME='recipe_step_alignment' THEN
    IF (SELECT observation_status FROM annotation WHERE id=NEW.annotation_id) <> 'observed' THEN RAISE EXCEPTION 'Unknown labels cannot prove recipe steps'; END IF;
    IF NEW.match_status='confirmed' AND (SELECT term_code FROM annotation WHERE id=NEW.annotation_id) IS DISTINCT FROM (SELECT expected_term_code FROM recipe_step WHERE recipe_version_id=NEW.recipe_version_id AND id=NEW.step_id) THEN RAISE EXCEPTION 'Confirmed alignment must match the canonical expected term'; END IF;
    IF NEW.match_status <> 'rejected' AND EXISTS(SELECT 1 FROM recipe_step_assessment WHERE set_id=NEW.set_id AND recipe_version_id=NEW.recipe_version_id AND step_id=NEW.step_id AND performance_status='not_performed') THEN RAISE EXCEPTION 'Alignment conflicts with a prior absence assessment'; END IF;
    IF EXISTS(SELECT 1 FROM recipe_step_alignment x JOIN annotation a ON a.id=x.annotation_id JOIN annotation incoming ON incoming.id=NEW.annotation_id WHERE x.set_id=NEW.set_id AND x.recipe_version_id=NEW.recipe_version_id AND x.step_id=NEW.step_id AND a.fact_id=incoming.fact_id AND x.occurrence_no <> NEW.occurrence_no AND x.match_status <> 'rejected' AND NEW.match_status <> 'rejected') THEN RAISE EXCEPTION 'Same fact cannot become another occurrence of the same step'; END IF;
  ELSE
    IF NEW.performance_status='performed' AND NOT EXISTS(SELECT 1 FROM recipe_step_alignment WHERE set_id=NEW.set_id AND recipe_version_id=NEW.recipe_version_id AND step_id=NEW.step_id AND match_status IN ('proposed','confirmed')) THEN RAISE EXCEPTION 'Performed assessment needs observed alignment'; END IF;
    IF NEW.performance_status='not_performed' AND NOT EXISTS(SELECT 1 FROM coverage_interval WHERE set_id=NEW.set_id AND review_mode='continuous_video' AND visibility='visible' AND from_s <= NEW.opportunity_from_s AND to_s >= NEW.opportunity_to_s) THEN RAISE EXCEPTION 'Absence needs continuous visible coverage of the entire opportunity window'; END IF;
    IF NEW.performance_status='not_performed' AND EXISTS(SELECT 1 FROM recipe_step_alignment WHERE set_id=NEW.set_id AND recipe_version_id=NEW.recipe_version_id AND step_id=NEW.step_id AND match_status <> 'rejected') THEN RAISE EXCEPTION 'Absence conflicts with aligned observations'; END IF;
  END IF; RETURN NEW;
END $$;
CREATE FUNCTION guard_observation_sample() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS(SELECT 1 FROM annotation_evidence e JOIN annotation a ON a.id=e.annotation_id JOIN annotation_set s ON s.id=a.set_id WHERE e.observation_id=NEW.observation_id AND s.sealed) THEN RAISE EXCEPTION 'Observation evidence is frozen by a sealed set'; END IF;
  IF EXISTS(SELECT 1 FROM observation o JOIN pipeline_run r ON r.id=o.run_id WHERE o.id=NEW.observation_id AND r.sealed) THEN RAISE EXCEPTION 'Observation source run is sealed'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_run_vocabulary() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN
    IF TG_OP='DELETE' OR OLD.sealed OR NOT NEW.sealed OR (to_jsonb(NEW)-'sealed') <> (to_jsonb(OLD)-'sealed') THEN RAISE EXCEPTION 'append-only run permits only false-to-true sealing'; END IF;
    RETURN NEW;
  END IF;
  IF NEW.sealed THEN RAISE EXCEPTION 'Insert an open run, populate outputs, then seal'; END IF;
  IF NOT (SELECT sealed FROM vocabulary_version WHERE id=NEW.vocabulary_id FOR SHARE) THEN RAISE EXCEPTION 'Run requires sealed vocabulary'; END IF;
  IF NEW.parent_run_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM pipeline_run WHERE id=NEW.parent_run_id) THEN RAISE EXCEPTION 'Parent run must already exist; self/cyclic lineage is invalid'; END IF;
  IF NEW.parent_run_id IS NOT NULL AND NOT (SELECT sealed FROM pipeline_run WHERE id=NEW.parent_run_id) THEN RAISE EXCEPTION 'Parent run must be sealed'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_run_child() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.run_id IS NOT NULL AND (SELECT sealed FROM pipeline_run WHERE id=NEW.run_id FOR SHARE) THEN RAISE EXCEPTION 'Run input/output snapshot is sealed'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_evaluation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p annotation_set%ROWTYPE; r annotation_set%ROWTYPE;
BEGIN
  SELECT * INTO p FROM annotation_set WHERE id=NEW.proposal_set_id; SELECT * INTO r FROM annotation_set WHERE id=NEW.reference_set_id;
  IF NOT p.sealed OR NOT r.sealed OR r.kind NOT IN ('independent_human','adjudicated_reference') OR NOT r.reviewed_full_video THEN RAISE EXCEPTION 'Evaluation needs sealed prediction and independent full-video reference'; END IF;
  IF NEW.scope='human_boundary_agreement' THEN
    IF p.kind <> 'independent_human' OR r.kind <> 'independent_human' OR NOT p.reviewed_full_video OR p.creator_id=r.creator_id THEN RAISE EXCEPTION 'Human agreement requires two independent full-video human reviewers'; END IF;
  ELSIF p.kind NOT IN ('proposal','review_correction') THEN RAISE EXCEPTION 'Prediction must be a proposal or correction set'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_adjudication_source() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT sealed FROM annotation_set WHERE id=NEW.adjudicated_set_id FOR SHARE) THEN RAISE EXCEPTION 'Adjudication is sealed'; END IF;
  IF (SELECT kind FROM annotation_set WHERE id=NEW.adjudicated_set_id) <> 'adjudicated_reference' OR NOT EXISTS(SELECT 1 FROM annotation_set WHERE id=NEW.source_set_id AND kind='independent_human' AND sealed AND reviewed_full_video) THEN RAISE EXCEPTION 'Adjudication source must be an independent sealed full-video reference'; END IF;
  RETURN NEW;
END $$;
CREATE FUNCTION guard_training_sample() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE cutoff numeric; pts numeric;
BEGIN
  SELECT input_cutoff_s INTO cutoff FROM training_export WHERE id=NEW.export_id;
  SELECT pts_s INTO pts FROM frame_sample WHERE id=NEW.sample_id;
  IF pts > cutoff THEN RAISE EXCEPTION 'Training input is after cutoff; future information leakage'; END IF; RETURN NEW;
END $$;
CREATE FUNCTION guard_training_export() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a annotation%ROWTYPE; s annotation_set%ROWTYPE; v video%ROWTYPE;
BEGIN
  SELECT * INTO a FROM annotation WHERE id=NEW.target_annotation_id; SELECT * INTO s FROM annotation_set WHERE id=NEW.set_id; SELECT * INTO v FROM video WHERE id=NEW.video_id;
  IF NOT s.sealed THEN RAISE EXCEPTION 'Training export requires a sealed annotation set'; END IF;
  IF (SELECT decision FROM review_decision WHERE annotation_id=NEW.target_annotation_id ORDER BY created_at DESC,id DESC LIMIT 1) IS DISTINCT FROM 'accept' THEN
    RAISE EXCEPTION 'Training export requires an explicit accept decision for this annotation version';
  END IF;
  IF NEW.input_cutoff_s > v.duration_s OR (NEW.label_target='next_action' AND NEW.input_cutoff_s >= a.start_lo_s) THEN RAISE EXCEPTION 'Next action cutoff must precede earliest possible action start'; END IF;
  IF NEW.label_target='next_action' AND (a.observation_status <> 'observed' OR a.start_truncated OR (SELECT kind FROM vocabulary_term WHERE vocabulary_id=a.vocabulary_id AND code=a.term_code) IS DISTINCT FROM 'action') THEN RAISE EXCEPTION 'Next action target must be an observed upcoming action'; END IF; RETURN NEW;
END $$;

CREATE FUNCTION guard_review_decision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT (SELECT sealed FROM annotation_set WHERE id=NEW.set_id) THEN
    RAISE EXCEPTION 'Review a sealed proposal; revisions require a new annotation version';
  END IF;
  RETURN NEW;
END $$;

-- PostgreSQL numeric permits NaN; ordinary >= checks alone do not reject it.
DO $$ DECLARE col record; BEGIN
  FOR col IN SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='recipe_pilot' AND data_type IN ('numeric','timestamp with time zone') LOOP
    IF col.data_type='numeric' THEN
      EXECUTE format('ALTER TABLE recipe_pilot.%I ADD CONSTRAINT %I CHECK (%I NOT IN (''NaN''::numeric,''Infinity''::numeric,''-Infinity''::numeric))',col.table_name,'finite_'||col.column_name,col.column_name);
    ELSE
      EXECUTE format('ALTER TABLE recipe_pilot.%I ADD CONSTRAINT %I CHECK (isfinite(%I))',col.table_name,'finite_'||col.column_name,col.column_name);
    END IF;
  END LOOP;
END $$;

-- Trigger functions resolve their own namespace even with the caller's default search_path.
DO $$ DECLARE fn record; BEGIN
  FOR fn IN SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='recipe_pilot' LOOP
    EXECUTE format('ALTER FUNCTION recipe_pilot.%I() SET search_path = recipe_pilot, pg_catalog',fn.proname);
  END LOOP;
END $$;

CREATE TRIGGER vocabulary_seal BEFORE UPDATE OR DELETE ON vocabulary_version FOR EACH ROW EXECUTE FUNCTION seal_only();
CREATE TRIGGER recipe_seal BEFORE UPDATE OR DELETE ON recipe_version FOR EACH ROW EXECUTE FUNCTION seal_only();
CREATE TRIGGER video_guard BEFORE INSERT ON video FOR EACH ROW EXECUTE FUNCTION guard_video();
CREATE TRIGGER annotation_set_guard BEFORE INSERT OR UPDATE OR DELETE ON annotation_set FOR EACH ROW EXECUTE FUNCTION guard_set();
CREATE TRIGGER evidence_guard BEFORE INSERT ON annotation_evidence FOR EACH ROW EXECUTE FUNCTION guard_evidence();
CREATE TRIGGER alignment_guard BEFORE INSERT ON recipe_step_alignment FOR EACH ROW EXECUTE FUNCTION guard_recipe_comparison();
CREATE TRIGGER assessment_guard BEFORE INSERT ON recipe_step_assessment FOR EACH ROW EXECUTE FUNCTION guard_recipe_comparison();
CREATE TRIGGER evaluation_guard BEFORE INSERT ON evaluation_result FOR EACH ROW EXECUTE FUNCTION guard_evaluation();
CREATE TRIGGER training_export_guard BEFORE INSERT ON training_export FOR EACH ROW EXECUTE FUNCTION guard_training_export();
CREATE TRIGGER review_decision_guard BEFORE INSERT ON review_decision FOR EACH ROW EXECUTE FUNCTION guard_review_decision();
CREATE TRIGGER training_sample_guard BEFORE INSERT ON training_input_sample FOR EACH ROW EXECUTE FUNCTION guard_training_sample();
CREATE TRIGGER observation_sample_guard BEFORE INSERT ON observation_sample FOR EACH ROW EXECUTE FUNCTION guard_observation_sample();
CREATE TRIGGER adjudication_source_guard BEFORE INSERT ON adjudication_source FOR EACH ROW EXECUTE FUNCTION guard_adjudication_source();
CREATE TRIGGER run_vocabulary_guard BEFORE INSERT OR UPDATE OR DELETE ON pipeline_run FOR EACH ROW EXECUTE FUNCTION guard_run_vocabulary();
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['vocabulary_term','vocabulary_alias','vocabulary_track'] LOOP EXECUTE format('CREATE TRIGGER vocabulary_child_guard BEFORE INSERT ON %I FOR EACH ROW EXECUTE FUNCTION guard_dictionary_child()',t); END LOOP;
  FOREACH t IN ARRAY ARRAY['recipe_step','recipe_step_relation'] LOOP EXECUTE format('CREATE TRIGGER recipe_child_guard BEFORE INSERT ON %I FOR EACH ROW EXECUTE FUNCTION guard_recipe_child()',t); END LOOP;
  FOREACH t IN ARRAY ARRAY['frame_sample','sample_roi','transition_candidate','observation','annotation','coverage_interval','recipe_step_assessment'] LOOP EXECUTE format('CREATE TRIGGER asset_bounds_guard BEFORE INSERT ON %I FOR EACH ROW EXECUTE FUNCTION guard_asset_bounds()',t); END LOOP;
  FOREACH t IN ARRAY ARRAY['annotation_fact','annotation','coverage_interval'] LOOP EXECUTE format('CREATE TRIGGER set_child_guard BEFORE INSERT ON %I FOR EACH ROW EXECUTE FUNCTION guard_set_child()',t); END LOOP;
  FOREACH t IN ARRAY ARRAY['scan_signal','transition_candidate','selected_sample','model_response','observation','annotation'] LOOP EXECUTE format('CREATE TRIGGER run_child_guard BEFORE INSERT ON %I FOR EACH ROW EXECUTE FUNCTION guard_run_child()',t); END LOOP;
  FOREACH t IN ARRAY ARRAY['vocabulary_term','vocabulary_alias','vocabulary_track','recipe_step','recipe_step_relation','video','frame_sample','sample_roi','scan_signal','transition_candidate','selected_sample','model_response','observation','observation_sample','annotation_fact','adjudication_source','annotation','annotation_evidence','coverage_interval','review_decision','recipe_step_alignment','recipe_step_assessment','evaluation_result','training_export','training_input_sample'] LOOP EXECUTE format('CREATE TRIGGER immutable_row BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION reject_change()',t); END LOOP;
END $$;

CREATE INDEX frame_video_pts ON frame_sample(video_id,pts_s);
CREATE INDEX annotation_set_time ON annotation(set_id,start_estimate_s,end_estimate_s);
CREATE INDEX evidence_observation ON annotation_evidence(observation_id);
CREATE INDEX coverage_set_window ON coverage_interval(set_id,from_s,to_s);
CREATE INDEX alignment_step_occurrence ON recipe_step_alignment(set_id,recipe_version_id,step_id,occurrence_no);
CREATE INDEX observation_video_time ON observation(video_id,from_s,to_s);
CREATE UNIQUE INDEX annotation_exact_duplicate ON annotation(set_id,track,subject_id,COALESCE(term_code,''),observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s);

CREATE VIEW final_boundary_metrics AS
SELECT id, scope, matched, predicted, reference_count,
  matched::numeric / NULLIF(predicted,0) AS precision,
  matched::numeric / NULLIF(reference_count,0) AS recall,
  2.0*matched / NULLIF(predicted+reference_count,0) AS f1,
  matched_mae_s, predicted-matched AS false_proposals, reference_count-matched AS missed,
  selected_frame_count FROM evaluation_result;
CREATE VIEW recipe_observed_occurrences AS
SELECT x.set_id,x.recipe_version_id,x.step_id,x.occurrence_no, COUNT(DISTINCT a.fact_id) AS distinct_facts,
  MIN(a.start_lo_s) AS start_lo_s, MIN(a.start_hi_s) AS start_hi_s, MAX(a.end_lo_s) AS end_lo_s, MAX(a.end_hi_s) AS end_hi_s
FROM recipe_step_alignment x JOIN annotation a ON a.id=x.annotation_id WHERE x.match_status <> 'rejected'
GROUP BY x.set_id,x.recipe_version_id,x.step_id,x.occurrence_no;

-- Per-attempt usage ledger (migration 001).
SET LOCAL search_path=recipe_pilot,public;
CREATE TABLE IF NOT EXISTS model_call_usage (
  id text PRIMARY KEY,
  experiment_key text NOT NULL,
  condition_key text NOT NULL,
  repeat_index integer NOT NULL DEFAULT 0 CHECK(repeat_index >= 0),
  batch_index integer NOT NULL DEFAULT 0 CHECK(batch_index >= 0),
  attempt_index integer NOT NULL DEFAULT 0 CHECK(attempt_index >= 0),
  run_id text REFERENCES pipeline_run(id),
  video_ref text,
  model_id text NOT NULL,
  usage_source text NOT NULL CHECK(usage_source IN ('cli_receipt','provider_receipt','pipeline_run_aggregate')),
  usage_status text NOT NULL CHECK(usage_status IN ('measured','unavailable')),
  outcome text NOT NULL CHECK(outcome IN ('valid','invalid','failed','unknown')),
  input_tokens bigint CHECK(input_tokens >= 0),
  cached_input_tokens bigint CHECK(cached_input_tokens >= 0),
  cache_write_input_tokens bigint CHECK(cache_write_input_tokens >= 0),
  output_tokens bigint CHECK(output_tokens >= 0),
  reasoning_output_tokens bigint CHECK(reasoning_output_tokens >= 0),
  total_tokens bigint GENERATED ALWAYS AS (input_tokens + output_tokens) STORED,
  elapsed_ms numeric(18,3) CHECK(elapsed_ms >= 0),
  completed_at timestamptz,
  source_path text NOT NULL,
  payload_sha256 text NOT NULL CHECK(payload_sha256 ~ '^[a-f0-9]{64}$'),
  raw_usage_snapshot jsonb NOT NULL CHECK(jsonb_typeof(raw_usage_snapshot)='object'),
  metadata_snapshot jsonb NOT NULL CHECK(jsonb_typeof(metadata_snapshot)='object'),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  CHECK(cached_input_tokens IS NULL OR (input_tokens IS NOT NULL AND cached_input_tokens <= input_tokens)),
  CHECK(reasoning_output_tokens IS NULL OR (output_tokens IS NOT NULL AND reasoning_output_tokens <= output_tokens)),
  CHECK((usage_status='measured' AND input_tokens IS NOT NULL AND output_tokens IS NOT NULL)
     OR (usage_status='unavailable' AND input_tokens IS NULL AND output_tokens IS NULL
         AND cached_input_tokens IS NULL AND reasoning_output_tokens IS NULL AND cache_write_input_tokens IS NULL)),
  UNIQUE(experiment_key,condition_key,repeat_index,batch_index,attempt_index,usage_source)
);
CREATE INDEX IF NOT EXISTS model_call_usage_run_idx ON model_call_usage(run_id);
CREATE INDEX IF NOT EXISTS model_call_usage_round_idx ON model_call_usage(experiment_key,condition_key,repeat_index);
COMMENT ON TABLE model_call_usage IS 'Append-only token receipts per actual call attempt. Reused results do not create another charged call. Aggregate historical runs remain explicitly marked.';
COMMENT ON COLUMN model_call_usage.cached_input_tokens IS 'Subset of input_tokens; never add cached tokens to total_tokens.';
COMMENT ON COLUMN model_call_usage.total_tokens IS 'input_tokens + output_tokens; NULL when usage is unavailable. Monetary cost is not inferred.';
CREATE OR REPLACE FUNCTION guard_model_call_usage_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'model_call_usage is append-only; preserve original receipts'; END $$;
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='model_call_usage'::regclass AND tgname='model_call_usage_append_only') THEN
  CREATE TRIGGER model_call_usage_append_only BEFORE UPDATE OR DELETE ON model_call_usage FOR EACH ROW EXECUTE FUNCTION guard_model_call_usage_append_only();
 END IF;
END $$;
CREATE OR REPLACE VIEW model_usage_by_round AS
SELECT experiment_key,condition_key,repeat_index,model_id,usage_source,
 count(*) AS recorded_attempts,
 count(*) FILTER(WHERE usage_status='measured') AS measured_attempts,
 count(*) FILTER(WHERE usage_status='unavailable') AS unavailable_attempts,
 count(*) FILTER(WHERE outcome='valid') AS valid_attempts,
 count(*) FILTER(WHERE outcome IN ('invalid','failed')) AS unsuccessful_attempts,
 sum(input_tokens) AS measured_input_tokens,
 sum(cached_input_tokens) AS measured_cached_input_tokens,
 sum(output_tokens) AS measured_output_tokens,
 sum(total_tokens) AS measured_total_tokens,
 CASE WHEN count(*) FILTER(WHERE usage_status='unavailable')=0 THEN sum(total_tokens) END AS complete_total_tokens,
 sum(elapsed_ms) AS sum_attempt_elapsed_ms
FROM model_call_usage u
WHERE NOT EXISTS(SELECT 1 FROM model_call_usage newer WHERE newer.metadata_snapshot->>'supersedes_usage_id'=u.id)
GROUP BY experiment_key,condition_key,repeat_index,model_id,usage_source;
COMMIT;
