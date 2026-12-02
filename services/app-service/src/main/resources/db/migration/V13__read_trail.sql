-- S15P31E109-526: 판독 1회 ID. 어떤 AI 판독 결과를 사용자가 고치고 평가했는지 잇는다(장효준 요청, 2026-11-09).
-- 원칙
--  1. 판독 한 번(POST /read/steps)마다 step_read 한 줄. 실패해도 남긴다. 요청한 모델과 실제로 답한 모델을 따로 둔다.
--  2. 모델 답을 단계로 바꾸는 후처리는 앱(lib/readsteps.ts)이 하므로, 화면에 처음 보인 초안은 앱이 한 번 보내고(step_read_draft)
--     고칠 수 없다. 이것이 "고치기 전 초안"의 원본이다.
--  3. 단계 버전·평가·사용량은 read_id로 이 판독을 가리킨다. 단계 버전과 평가는 초안이 등록된 판독만 가리킬 수 있다.
--  4. 사람 식별 값은 user_id뿐이며 계정 삭제(AppApi DELETE /me) 때 함께 지운다.
-- 기존 V1~V12는 바꾸지 않는다.
CREATE TABLE app_service.step_read (
  id                uuid PRIMARY KEY,
  user_id           uuid NOT NULL REFERENCES app_service.app_user(id),
  record_client_id  text CHECK (char_length(record_client_id) <= 80),   -- 판독 때 앱이 보낸 기록 id(없을 수 있음)
  requested_model   text NOT NULL CHECK (char_length(requested_model) <= 120),
  model             text CHECK (char_length(model) <= 120),             -- 실제로 답한 모델(API 응답). 아무 답도 없었으면 NULL
  effort            text NOT NULL CHECK (char_length(effort) <= 20),
  prompt_version    text NOT NULL CHECK (char_length(prompt_version) <= 80),
  prompt_sha256     char(64) NOT NULL CHECK (prompt_sha256 ~ '^[0-9a-f]{64}$'),   -- 실제로 보낸 지시문 파일들의 해시
  seconds           int NOT NULL CHECK (seconds > 0),
  frames            int NOT NULL CHECK (frames > 0),
  every_s           int NOT NULL CHECK (every_s IN (3, 6, 9, 12)),
  state             text NOT NULL DEFAULT 'running' CHECK (state IN ('running', 'ok', 'unread', 'empty')),
  read_at           timestamptz NOT NULL DEFAULT clock_timestamp(),
  finished_at       timestamptz,
  CHECK ((state = 'running') = (finished_at IS NULL))
);
CREATE INDEX step_read_user ON app_service.step_read(user_id, read_at);

CREATE TABLE app_service.step_read_draft (
  read_id              uuid PRIMARY KEY REFERENCES app_service.step_read(id),
  steps                jsonb NOT NULL CHECK (jsonb_typeof(steps) = 'array' AND jsonb_array_length(steps) BETWEEN 1 AND 100),
  steps_sha256         char(64) NOT NULL CHECK (steps_sha256 ~ '^[0-9a-f]{64}$'),
  postprocess_version  text NOT NULL CHECK (char_length(postprocess_version) BETWEEN 1 AND 40),
  record_client_id     text CHECK (char_length(record_client_id) <= 80),
  shown_at             timestamptz,
  registered_at        timestamptz NOT NULL DEFAULT clock_timestamp()
);
-- 초안 원본은 고칠 수 없다. 지우는 것은 계정 삭제뿐이다.
CREATE FUNCTION app_service.step_read_draft_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'step_read_draft rows are kept as given' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER step_read_draft_keep BEFORE UPDATE ON app_service.step_read_draft FOR EACH ROW EXECUTE FUNCTION app_service.step_read_draft_no_update();

ALTER TABLE app_service.read_usage ADD COLUMN read_id uuid REFERENCES app_service.step_read(id);
ALTER TABLE app_service.step_revision ADD COLUMN read_id uuid REFERENCES app_service.step_read_draft(read_id);
ALTER TABLE app_service.result_rating ADD COLUMN read_id uuid REFERENCES app_service.step_read_draft(read_id);
CREATE INDEX step_revision_read ON app_service.step_revision(read_id) WHERE read_id IS NOT NULL;
CREATE INDEX result_rating_read ON app_service.result_rating(read_id) WHERE read_id IS NOT NULL;

-- 모델 개선 내보내기(V12 rating_export)에 read_id를 더한다. 기존 열과 순서는 그대로 두고 맨 뒤에 붙인다.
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
       r.read_id
  FROM app_service.result_rating r
  JOIN app_service.record rec ON rec.id = r.record_id
  LEFT JOIN app_service.step_revision s ON s.record_id = r.record_id AND s.revision = r.rated_revision
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false);
