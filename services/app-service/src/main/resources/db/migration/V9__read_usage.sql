-- S15P31E109-457: 판독 단계 서빙(Claude API) 호출마다 실제 사용량을 남긴다. 비용 한도를 정하고 지키기 위한 기록.
CREATE TABLE app_service.read_usage (
  id            bigserial PRIMARY KEY,
  user_id       uuid NOT NULL REFERENCES app_service.app_user(id),
  record_id     text,
  stage         text NOT NULL,          -- read / recipe / ko
  model         text NOT NULL,          -- the API model id actually sent (e.g. claude-sonnet-5-5)
  effort        text NOT NULL,
  input_tokens  bigint NOT NULL DEFAULT 0,
  output_tokens bigint NOT NULL DEFAULT 0,
  cache_read    bigint NOT NULL DEFAULT 0,
  ms            integer NOT NULL DEFAULT 0,
  ok            boolean NOT NULL,
  error         text NOT NULL DEFAULT '',
  created_at    timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX read_usage_day ON app_service.read_usage(created_at);
CREATE INDEX read_usage_user_day ON app_service.read_usage(user_id, created_at);
