-- S15P31E109-549: 내 목소리로 숏폼 해설. 사용자가 올린 짧은 녹음(동의 문장을 읽은 것)을 참고해 GPU 작업기가 해설 문장을 그 목소리로 만든다.
-- 목소리는 민감한 개인정보: 본인이 지우면(DELETE /publish/voice/mine) 바로 지우고, 계정 삭제 때도 지운다(AppApi.deleteMe).
-- 작업기(GPT-SoVITS, GPU)는 서버 밖에 있어 작업을 가져가고(poll) 결과를 돌려준다. 결과 음성은 숏폼이 쓰면 남길 필요가 없어 작업과 함께 지운다.

CREATE TABLE app_service.my_voice (
  user_id       uuid PRIMARY KEY REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  ref_wav       bytea NOT NULL,                                        -- 32 kHz 모노 16비트, 3~15초
  seconds       real NOT NULL CHECK (seconds BETWEEN 3 AND 15),
  prompt_text   text NOT NULL CHECK (char_length(prompt_text) BETWEEN 1 AND 300),   -- 녹음에서 읽은 문장(작업기가 참고 문장으로 씀)
  consent_text  text NOT NULL CHECK (char_length(consent_text) BETWEEN 1 AND 300),  -- 화면에 보여 준 동의 문구 그대로
  consent_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
  created_at    timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE app_service.voice_job (
  id          bigserial PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  texts       jsonb NOT NULL,                                          -- 칸마다 한 문장(빈 문자열 = 말 없음)
  state       text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'working', 'done', 'failed', 'expired')),
  error       text,
  created_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  picked_at   timestamptz,
  done_at     timestamptz
);
CREATE INDEX voice_job_queue ON app_service.voice_job (state, created_at);

CREATE TABLE app_service.voice_take (
  job_id  bigint NOT NULL REFERENCES app_service.voice_job(id) ON DELETE CASCADE,
  slot    int NOT NULL CHECK (slot >= 0),
  wav     bytea NOT NULL,
  PRIMARY KEY (job_id, slot)
);
