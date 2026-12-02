-- S15P31E109-539 후속(실험 나무 마디 4-0): 사용자 피드백을 나중에 모델 개선에 쓰려면, 분석 결과마다 어떤 판으로 만들었는지와
-- 구간별 중간 결과가 남고, 피드백이 몇 번째 단계·몇 초를 가리키는지 이어져야 한다(장효준 지시, 2026-11-11).
-- 전부 더하기만 한다. 기존 행과 기존 열은 그대로이고, 새 열은 비어 있어도 된다. 기존 V1~V24는 바꾸지 않는다.
-- 원칙
--  1. 판: 판독 한 번이 어떤 조건으로 돌았는지 값 하나(build_id)로 묶는다. 옛 행은 NULL(모름)이다.
--  2. 판독 기록: 모델의 초별 판독과 단계 답은 그동안 앱에 돌려주고 버렸다. 회원 판독만 남긴다(비회원은 학습 동의를 받을 기록이 없다).
--     꺼낼 때는 rating_export·content_feedback_export가 그때의 최신 동의를 다시 본다. 계정 삭제(AppApi DELETE /me) 때 함께 지운다.
--  3. 재료 목록: 지금 판독 지시문은 영상별 재료 목록을 만들지 않는다. 칸만 두고 NULL(아직 안 만듦)로 둔다.
--  4. 평가가 가리키는 단계: 앱이 고른 단계의 번호와 그때의 초 구간을 그대로 남긴다. NULL은 고르지 않았거나 옛 행이다.

ALTER TABLE app_service.step_read
  ADD COLUMN adapter        text CHECK (char_length(adapter) <= 120),   -- 모델에 덧붙인 학습 파일. 'none'은 없음, NULL은 모름
  ADD COLUMN frame_width_px int  CHECK (frame_width_px > 0),            -- 모델에 준 사진 한 칸의 가로 픽셀
  ADD COLUMN build_id       char(16) CHECK (build_id ~ '^[0-9a-f]{16}$'); -- 판 번호: 요청 모델·effort·adapter·지시문 해시·사진 크기의 해시 앞 16자

CREATE TABLE app_service.step_read_log (
  read_id            uuid PRIMARY KEY REFERENCES app_service.step_read(id),
  seconds            jsonb NOT NULL CHECK (jsonb_typeof(seconds) = 'array'),   -- [{t, verb, object, desc}] 초별 (동작, 대상) 판독
  recipe             jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(recipe) = 'array'),   -- [{start, end, step}] 단계로 묶은 답
  ko                 jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(ko) = 'array'),       -- 단계 이름의 한국어 답
  ingredients        jsonb CHECK (ingredients IS NULL OR jsonb_typeof(ingredients) = 'array'),   -- 영상별 재료 목록. NULL은 아직 안 만듦
  ingredients_source text CHECK (char_length(ingredients_source) <= 120),      -- 재료 목록을 만든 쪽
  created_at         timestamptz NOT NULL DEFAULT clock_timestamp()
);
-- 원본은 고칠 수 없다. 지우는 것은 계정 삭제뿐이다.
CREATE FUNCTION app_service.step_read_log_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'step_read_log rows are kept as given' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER step_read_log_keep BEFORE UPDATE ON app_service.step_read_log FOR EACH ROW EXECUTE FUNCTION app_service.step_read_log_no_update();

-- 평가 행은 UPDATE를 막아 두었지만(V12) 열을 더하는 것은 행을 고치지 않는다.
ALTER TABLE app_service.result_rating
  ADD COLUMN problem_steps jsonb CHECK (problem_steps IS NULL OR jsonb_typeof(problem_steps) = 'array');   -- [{index, start_s, end_s}] index는 0부터

-- 기존 열과 순서는 그대로 두고 맨 뒤에 붙인다(CREATE OR REPLACE VIEW의 규칙).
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
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false);

-- 결과물 피드백을 모델 개선 쪽에서 읽는 곳. 지금 학습 동의가 켜진 기록만 나온다. 단계 번호를 그 단계 버전의 초 구간으로 풀어 준다.
CREATE VIEW app_service.content_feedback_export AS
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
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = f.record_id ORDER BY c.seq DESC LIMIT 1), false);
