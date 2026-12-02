-- S15P31E109-573: 두 축 별점을 원본 그대로 보존하고 기존 단일점수와 구분한다.
-- 기존 참여등록 V41 다음 번호를 사용한다. 기존 평가 행을 UPDATE하지 않는다.
ALTER TABLE app_service.result_rating
  ALTER COLUMN score DROP NOT NULL,
  ADD COLUMN segment_score smallint,
  ADD COLUMN label_score smallint,
  ADD COLUMN rating_schema text NOT NULL DEFAULT 'legacy_single_v1',
  ADD COLUMN request_payload jsonb,
  ADD CONSTRAINT result_rating_axes CHECK (
    (rating_schema='legacy_single_v1' AND score IS NOT NULL AND segment_score IS NULL AND label_score IS NULL)
    OR (rating_schema='segment_label_v1' AND score IS NULL AND scale=5 AND read_id IS NOT NULL
        AND segment_score IS NOT NULL AND segment_score BETWEEN 1 AND 5
        AND label_score IS NOT NULL AND label_score BETWEEN 1 AND 5)),
  ADD CONSTRAINT result_rating_payload_object CHECK (request_payload IS NULL OR jsonb_typeof(request_payload)='object');

CREATE OR REPLACE VIEW app_service.rating_export AS
SELECT r.id                    AS rating_id,
       r.record_id,
       r.request_id,
       r.source,
       'user_rating_not_reviewed_gt'::text AS label_trust,
       r.score, r.scale, r.reasons, r.comment, r.rated_at,
       r.draft_steps,
       s.steps                 AS final_steps,
       s.confirm_mode          AS final_confirm_mode,
       r.rated_revision,
       r.edits, r.edits_version,
       r.analyzer, r.model, r.prompt_version, r.pipeline_version, r.artifact_id, r.app_version,
       rec.duration_s,
       r.read_id,
       sr.requested_model      AS read_requested_model,
       sr.effort               AS read_effort,
       sr.seconds              AS read_seconds,
       sr.frames               AS read_frames,
       sr.every_s              AS read_every_s,
       sr.prompt_sha256        AS read_prompt_sha256,
       sr.state                AS read_state,
       (SELECT max(x.revision) FROM app_service.step_revision x WHERE x.record_id = r.record_id) AS latest_revision,
       r.problem_steps,
       sr.adapter              AS read_adapter,
       sr.frame_width_px       AS read_frame_width_px,
       sr.build_id             AS read_build_id,
       l.seconds               AS read_log_seconds,
       l.recipe                AS read_log_recipe,
       l.ingredients           AS read_ingredients,
       r.segment_score, r.label_score, r.rating_schema
  FROM app_service.result_rating r
  JOIN app_service.record rec ON rec.id = r.record_id
  LEFT JOIN app_service.step_revision s ON s.record_id = r.record_id AND s.revision = r.rated_revision
  LEFT JOIN app_service.step_read sr ON sr.id = r.read_id
  LEFT JOIN app_service.step_read_log l ON l.read_id = r.read_id
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false);

