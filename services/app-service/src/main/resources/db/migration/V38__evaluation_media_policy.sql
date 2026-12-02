-- 모집 평가는 학습 동의와 별개다. 기록 연결은 삭제 후 정리와 학습 제외를 위해 보존한다.
ALTER TABLE reward.campaign ADD COLUMN evaluation_expires_at timestamptz;
ALTER TABLE reward.campaign ADD CONSTRAINT evaluation_expiry_policy CHECK (
  evaluation_expires_at IS NULL OR (consent_basis = 'recruitment_only' AND evaluation_expires_at > ends_at));
CREATE FUNCTION reward.campaign_expiry_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.evaluation_expires_at IS DISTINCT FROM OLD.evaluation_expires_at THEN
    RAISE EXCEPTION 'campaign evaluation expiry is immutable' USING ERRCODE='check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER campaign_expiry_immutable BEFORE UPDATE OF evaluation_expires_at ON reward.campaign
  FOR EACH ROW EXECUTE FUNCTION reward.campaign_expiry_immutable();
CREATE TABLE app_service.evaluation_record (
  record_id uuid PRIMARY KEY,
  campaign_id text NOT NULL REFERENCES reward.campaign(id),
  source text NOT NULL DEFAULT 'recruitment' CHECK (source = 'recruitment'),
  personal_confirmation text NOT NULL DEFAULT 'unknown' CHECK (personal_confirmation = 'unknown'),
  registered_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
-- 등록 전 실패 세션도 서버가 소유권을 확인한 뒤 반복 정리한다.
CREATE TABLE app_service.evaluation_upload_cleanup (
  upload_id uuid PRIMARY KEY,
  record_id uuid,
  user_id uuid NOT NULL,
  requested_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE app_service.record_video ADD COLUMN purpose text NOT NULL DEFAULT 'training'
  CHECK (purpose IN ('training','evaluation'));
ALTER TABLE app_service.record_video ADD COLUMN campaign_id text REFERENCES reward.campaign(id);
ALTER TABLE app_service.record_video ADD CONSTRAINT record_video_purpose_campaign CHECK (
  (purpose='training' AND campaign_id IS NULL) OR (purpose='evaluation' AND campaign_id IS NOT NULL));
ALTER TABLE app_service.record_video DROP CONSTRAINT record_video_purge_reason_check;
ALTER TABLE app_service.record_video ADD CONSTRAINT record_video_purge_reason_check CHECK
  (purge_reason IN ('consent_off','record_deleted','account_deleted','delivered_30d','superseded','abandoned','evaluation_expired'));
DROP INDEX app_service.record_video_one_current;
CREATE UNIQUE INDEX record_video_one_current ON app_service.record_video(record_id,purpose)
  WHERE superseded_at IS NULL AND purged_at IS NULL;

CREATE OR REPLACE VIEW app_service.trainable_record AS
SELECT r.id AS record_id, c.seq AS consent_seq
  FROM app_service.record r
  JOIN app_service.app_user u ON u.id = r.user_id AND u.owner_id NOT LIKE 'deleted:%'
  JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = r.id ORDER BY e.seq DESC LIMIT 1) c ON c.train
 WHERE NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id=r.id);


CREATE OR REPLACE VIEW app_service.export_item_status AS
SELECT i.batch_id, i.record_id, i.item_ref, i.consent_seq, i.copy_state,
       CASE WHEN r.id IS NULL THEN 'record_deleted'
            WHEN u.owner_id LIKE 'deleted:%' THEN 'account_deleted'
            WHEN NOT coalesce(c.train, false) THEN 'consent_off'
            WHEN EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id=i.record_id) THEN 'evaluation_only'
            ELSE 'allowed' END AS now_state,
       c.seq AS latest_consent_seq
  FROM app_service.export_item i
  LEFT JOIN app_service.record r ON r.id = i.record_id
  LEFT JOIN app_service.app_user u ON u.id = r.user_id
  LEFT JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = i.record_id ORDER BY e.seq DESC LIMIT 1) c ON true;


CREATE OR REPLACE FUNCTION app_service.begin_video_export(p_batch uuid, p_purpose text, p_destination text, p_by text, p_again boolean DEFAULT false)
RETURNS TABLE (record_id uuid, item_ref text, consent_seq int) LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM app_service.record FOR SHARE;
  INSERT INTO app_service.export_batch(id, kind, purpose, destination, exported_by) VALUES (p_batch, 'candidate_video', p_purpose, p_destination, p_by);
  INSERT INTO app_service.export_item(batch_id, record_id, item_ref, consent_seq)
  SELECT p_batch, t.record_id, t.record_id || x.ext, t.consent_seq
    FROM app_service.trainable_record t
    JOIN app_service.record_video v ON v.record_id = t.record_id AND v.purpose = 'training' AND v.superseded_at IS NULL AND v.purged_at IS NULL
    CROSS JOIN (VALUES ('.csv'), ('.mp4')) AS x(ext)
   WHERE EXISTS (SELECT 1 FROM app_service.step_revision s WHERE s.record_id = t.record_id)
     AND (p_again OR NOT EXISTS (
           SELECT 1 FROM app_service.export_item e JOIN app_service.export_batch b ON b.id = e.batch_id
            WHERE e.record_id = t.record_id AND e.item_ref = t.record_id::text || '.mp4'
              AND b.kind = 'candidate_video' AND b.state = 'complete' AND b.exported_at >= v.registered_at));
  UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = p_batch) WHERE id = p_batch;
  RETURN QUERY SELECT i.record_id, i.item_ref, i.consent_seq FROM app_service.export_item i WHERE i.batch_id = p_batch ORDER BY i.item_ref;
END $$;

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
       l.ingredients           AS read_ingredients
  FROM app_service.result_rating r
  JOIN app_service.record rec ON rec.id = r.record_id
  LEFT JOIN app_service.step_revision s ON s.record_id = r.record_id AND s.revision = r.rated_revision
  LEFT JOIN app_service.step_read sr ON sr.id = r.read_id
  LEFT JOIN app_service.step_read_log l ON l.read_id = r.read_id
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false)
   AND NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id=r.record_id);

-- 결과물 피드백을 모델 개선 쪽에서 읽는 곳. 지금 학습 동의가 켜진 기록만 나온다. 단계 번호를 그 단계 버전의 초 구간으로 풀어 준다.
CREATE OR REPLACE VIEW app_service.content_feedback_export AS
SELECT f.id                    AS feedback_id,
       f.record_id,
       f.source,
       'user_feedback_not_reviewed_gt'::text AS label_trust,
       f.target, f.channel, f.verdict, f.reasons, f.comment, f.rated_at,
       f.step_revision, f.step_indexes,
       (SELECT coalesce(jsonb_agg(jsonb_build_object('index', i, 'start_s', s.steps -> i -> 'start_s', 'end_s', s.steps -> i -> 'end_s') ORDER BY i), '[]'::jsonb)
          FROM unnest(f.step_indexes) AS i) AS step_ranges,
       f.made_with, f.app_version,
       s.read_id,
       sr.build_id             AS read_build_id,
       l.seconds               AS read_log_seconds,
       l.ingredients           AS read_ingredients
  FROM app_service.content_feedback f
  LEFT JOIN app_service.step_revision s ON s.record_id = f.record_id AND s.revision = f.step_revision
  LEFT JOIN app_service.step_read sr ON sr.id = s.read_id
  LEFT JOIN app_service.step_read_log l ON l.read_id = s.read_id
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = f.record_id ORDER BY c.seq DESC LIMIT 1), false)
   AND NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id=f.record_id);
