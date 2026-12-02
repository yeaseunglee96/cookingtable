-- S15P31E109-534: 숏폼 음성 멘트(Google Cloud TTS)에 보내는 글자 수를 남긴다. 비용 한도(하루 전체·사람당)를 정하고 지키기 위한 기록.
-- 보낸 글은 저장하지 않고 글자 수·목소리·시간만 둔다. 계정을 지우면 함께 지워진다.
CREATE TABLE app_service.tts_usage (
  id         bigserial PRIMARY KEY,
  user_id    uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  style      text NOT NULL,           -- speed / vlog / info / meme / diet / story
  voice      text NOT NULL,           -- the Chirp3-HD voice name actually asked for (e.g. Aoede)
  chars      integer NOT NULL,        -- characters reserved before the calls (counted even when a call fails: the safe side)
  calls      integer NOT NULL DEFAULT 0,
  ms         integer NOT NULL DEFAULT 0,
  ok         boolean NOT NULL DEFAULT false,
  error      text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX tts_usage_day ON app_service.tts_usage(created_at);
CREATE INDEX tts_usage_user_day ON app_service.tts_usage(user_id, created_at);
