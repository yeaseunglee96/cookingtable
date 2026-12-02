-- S15P31E109-516: 앱 평가 모달 결과. 사용자가 영상의 구간 나누기·라벨 결과를 보고 맘에 드는지 평가한 것을 원본 그대로 남기고,
-- 나중에 모델 개선 파이프라인이 꺼내 쓸 수 있게 한다(장효준 요청, 2026-11-09). 자동 개선 방식은 아직 정하지 않았다.
-- 원칙
--  1. 덮어쓰지 않는다. 평가를 다시 하면 새 행이 생긴다. 같은 평가를 재전송하면(같은 client_rating_id) 한 행만 남는다.
--  2. "고치기 전 초안"은 다른 곳에 저장되지 않으므로(S15P31E109-465) 평가 시점에 화면에 보였던 초안을 그대로 같이 남긴다.
--     "고친 뒤 결과"는 이미 step_revision에 버전으로 쌓이므로, 평가가 가리키는 버전 번호만 남긴다.
--  3. 사용자 평가는 사람이 확인한 정답(Dataset reviewed: true)과 다른 출처다. source는 'app_user_rating' 하나뿐이다.
--  4. 평가 시점의 학습 동의(consent_event 최신 행)를 서버가 남긴다. 내보낼 때는 그때의 최신 동의를 다시 본다(rating_export).
-- 기존 V1~V11은 바꾸지 않는다.
CREATE TABLE app_service.result_rating (
  id                uuid PRIMARY KEY,
  user_id           uuid NOT NULL REFERENCES app_service.app_user(id),
  record_id         uuid NOT NULL REFERENCES app_service.record(id),
  client_rating_id  text NOT NULL CHECK (client_rating_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),   -- 앱이 만든 평가 id(재전송 안전)
  source            text NOT NULL DEFAULT 'app_user_rating' CHECK (source = 'app_user_rating'),
  -- 평가
  score             smallint NOT NULL,
  scale             smallint NOT NULL CHECK (scale IN (2, 3, 5)),          -- 2 = 좋아요/별로, 3 = 3단계, 5 = 별점
  reasons           text[] NOT NULL DEFAULT '{}' CHECK (cardinality(reasons) <= 10),   -- 아쉬운 이유 코드(모달이 정함)
  comment           text CHECK (char_length(comment) <= 1000),
  rated_at          timestamptz NOT NULL,                                -- 앱에서 누른 시각
  received_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
  -- 무엇을 평가했나: 고치기 전 초안(그대로)과 고친 뒤 결과(단계 버전), 사용자가 한 일
  rated_revision    int,                                                  -- 평가 시점에 확정돼 있던 step_revision.revision(없으면 NULL)
  draft_steps       jsonb NOT NULL CHECK (jsonb_typeof(draft_steps) = 'array'),   -- 화면에 처음 보였던 결과 [{label,start_s,end_s}]
  edits             jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(edits) = 'array'),   -- [{op: rename|move|split|merge|delete|add, ...}]
  edits_version     text NOT NULL DEFAULT 'v1' CHECK (char_length(edits_version) <= 20),
  -- 그 결과를 만든 조건. 모르면 NULL(모름과 없음을 섞지 않는다)
  analyzer          text CHECK (char_length(analyzer) <= 80),            -- 예: app-placeholder, s1s4:<버전>, read:claude
  model             text CHECK (char_length(model) <= 120),              -- 실제로 답한 모델(요청한 모델이 아님)
  prompt_version    text CHECK (char_length(prompt_version) <= 80),
  pipeline_version  text CHECK (char_length(pipeline_version) <= 80),
  request_id        uuid,                                                -- request-service 요청(값만, 서비스 경계)
  artifact_id       text CHECK (char_length(artifact_id) <= 80),
  app_version       text CHECK (char_length(app_version) <= 20),
  -- 평가 시점의 학습 동의(서버가 consent_event 최신 행에서 채움. 행이 없으면 false)
  train_consent_at_rating boolean NOT NULL,
  UNIQUE (user_id, client_rating_id),
  CHECK (score >= 1 AND score <= scale),
  CHECK (rated_revision IS NULL OR rated_revision > 0),
  FOREIGN KEY (record_id, rated_revision) REFERENCES app_service.step_revision(record_id, revision)
);
CREATE INDEX result_rating_record ON app_service.result_rating(record_id, received_at);

-- 원본은 고칠 수 없다. 지우는 것은 계정 삭제(AppApi DELETE /me)뿐이다.
CREATE FUNCTION app_service.result_rating_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'result_rating rows are kept as given' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER result_rating_keep BEFORE UPDATE ON app_service.result_rating FOR EACH ROW EXECUTE FUNCTION app_service.result_rating_no_update();

-- 모델 개선 파이프라인이 읽는 곳. 지금(내보내는 순간) 학습 동의가 켜져 있는 기록의 평가만 나온다.
-- 동의를 끄면 다음 내보내기부터 빠진다. 닉네임·owner_id 같은 사람 식별 값은 내보내지 않는다.
-- label_trust는 이 행들이 사람 검수 정답이 아님을 내보낸 파일에도 남기기 위한 칸이다.
CREATE VIEW app_service.rating_export AS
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
       rec.duration_s
  FROM app_service.result_rating r
  JOIN app_service.record rec ON rec.id = r.record_id
  LEFT JOIN app_service.step_revision s ON s.record_id = r.record_id AND s.revision = r.rated_revision
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false);
