-- S15P31E109-539: 완성된 결과물 피드백. 앱이 만든 숏폼 영상·SNS 카드·블로그 글·카페 후기를 본 사람이 좋았는지, 아쉬웠다면
-- 무엇이(이유 코드) 어느 단계에서(단계 번호) 아쉬웠는지 남긴다(장효준 지시, 2026-11-10).
-- V12 result_rating은 「AI가 나눈 단계」에 대한 평가라 초안(draft_steps)이 꼭 있어야 한다. 결과물 피드백은 초안이 없고
-- 종류·이유가 달라 따로 둔다. 관리자 대시보드 요약(FeedbackExport)이 둘을 함께 읽는다.
-- 원칙
--  1. 덮어쓰지 않는다. 다시 답하면 새 행이 생긴다. 같은 답을 재전송하면(같은 client_feedback_id) 한 행만 남는다.
--  2. 출처는 앱 사용자 한 명의 의견이다. 사람이 검수한 정답이 아니다(source = 'app_user_feedback').
--  3. 답한 시점의 학습 동의를 서버가 남긴다. 꺼내 쓸 때는 그때의 최신 동의를 다시 본다.
--  4. 사람 식별 값은 user_id뿐이며 계정 삭제(AppApi DELETE /me) 때 함께 지운다.
-- 기존 V1~V23은 바꾸지 않는다.
CREATE TABLE app_service.content_feedback (
  id                  uuid PRIMARY KEY,
  user_id             uuid NOT NULL REFERENCES app_service.app_user(id),
  record_id           uuid NOT NULL REFERENCES app_service.record(id),
  client_feedback_id  text NOT NULL CHECK (client_feedback_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),   -- 앱이 만든 id(재전송 안전)
  source              text NOT NULL DEFAULT 'app_user_feedback' CHECK (source = 'app_user_feedback'),
  -- 무엇에 대한 답인가: 결과물 종류와 앱 화면의 탭
  target              text NOT NULL CHECK (target IN ('shorts', 'cards', 'post')),       -- 숏폼 영상 / SNS 카드 / 글
  channel             text NOT NULL CHECK (channel IN ('video', 'sns', 'blog', 'cafe')), -- 공유 화면의 탭
  CHECK ((target = 'shorts') = (channel = 'video') AND (target = 'cards') = (channel = 'sns')),
  -- 답
  verdict             text NOT NULL CHECK (verdict IN ('good', 'bad')),
  reasons             text[] NOT NULL DEFAULT '{}' CHECK (cardinality(reasons) <= 10),       -- 아쉬운 이유 코드(앱이 정함)
  step_indexes        int[]  NOT NULL DEFAULT '{}' CHECK (cardinality(step_indexes) <= 100), -- 아쉬웠던 단계(0부터, 아래 단계 버전 기준)
  comment             text CHECK (char_length(comment) <= 1000),
  rated_at            timestamptz NOT NULL,                                -- 앱에서 누른 시각
  received_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
  -- 그 결과물을 만든 조건. 모르면 NULL
  step_revision       int,                                                 -- 결과물을 만든 단계 버전(step_revision.revision)
  made_with           jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(made_with) = 'object'),   -- {tone, theme, voice}: 말투·카드 테마·목소리
  app_version         text CHECK (char_length(app_version) <= 20),
  train_consent_at_feedback boolean NOT NULL,                              -- 서버가 consent_event 최신 행에서 채움(없으면 false)
  UNIQUE (user_id, client_feedback_id),
  CHECK (step_revision IS NULL OR step_revision > 0),
  CHECK (verdict = 'bad' OR (cardinality(reasons) = 0 AND cardinality(step_indexes) = 0)),   -- 좋았다는 답에는 이유가 없다
  FOREIGN KEY (record_id, step_revision) REFERENCES app_service.step_revision(record_id, revision)
);
CREATE INDEX content_feedback_record ON app_service.content_feedback(record_id, received_at);
CREATE INDEX content_feedback_time ON app_service.content_feedback(rated_at);

-- 원본은 고칠 수 없다. 지우는 것은 계정 삭제뿐이다.
CREATE FUNCTION app_service.content_feedback_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'content_feedback rows are kept as given' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER content_feedback_keep BEFORE UPDATE ON app_service.content_feedback FOR EACH ROW EXECUTE FUNCTION app_service.content_feedback_no_update();
