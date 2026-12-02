-- S15P31E109-391: 네이버 카페 자동 게시. 게시용 토큰은 서버에만, AES-GCM으로 암호화해 보관한다(앱에는 보내지 않음).
CREATE TABLE app_service.publish_link (
  user_id      uuid NOT NULL REFERENCES app_service.app_user(id),
  provider     text NOT NULL CHECK (provider IN ('naver')),
  access_enc   text NOT NULL,
  refresh_enc  text NOT NULL,
  expires_at   timestamptz NOT NULL,
  linked_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, provider)
);

-- 무엇을 어디에 올렸는지(올라간 글 주소). 계정 삭제 때 함께 지운다.
CREATE TABLE app_service.publish_post (
  id               bigserial PRIMARY KEY,
  user_id          uuid NOT NULL REFERENCES app_service.app_user(id),
  record_client_id text,
  provider         text NOT NULL,
  target_url       text NOT NULL,
  created_at       timestamptz NOT NULL DEFAULT clock_timestamp()
);
