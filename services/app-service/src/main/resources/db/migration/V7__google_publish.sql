-- S15P31E109-394: 구글(Blogger·YouTube) 자동 게시.
-- 연결마다 올릴 곳(블로그 ID·주소)을 함께 기억한다. 네이버 카페는 팀 카페 하나라 비워 둔다.
ALTER TABLE app_service.publish_link DROP CONSTRAINT publish_link_provider_check;
ALTER TABLE app_service.publish_link ADD CONSTRAINT publish_link_provider_check CHECK (provider IN ('naver', 'google'));
ALTER TABLE app_service.publish_link ADD COLUMN target_id text NOT NULL DEFAULT '';
ALTER TABLE app_service.publish_link ADD COLUMN target_url text NOT NULL DEFAULT '';

-- Blogger에는 사진 올리기 API가 없어, 글에 넣을 단계 사진을 서버가 보관하고 공개 주소로 보여 준다.
-- 주소는 추측할 수 없는 임의 ID이며, 계정 삭제 때 함께 지운다.
CREATE TABLE app_service.publish_media (
  id           text PRIMARY KEY,
  user_id      uuid NOT NULL REFERENCES app_service.app_user(id),
  content_type text NOT NULL,
  bytes        bytea NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX publish_media_user ON app_service.publish_media(user_id);
