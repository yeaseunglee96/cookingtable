-- S15P31E109-401: 인스타그램 자동 게시. 연결된 인스타그램 계정 ID(target_id)와 @이름(target_url)을 함께 기억한다.
ALTER TABLE app_service.publish_link DROP CONSTRAINT publish_link_provider_check;
ALTER TABLE app_service.publish_link ADD CONSTRAINT publish_link_provider_check CHECK (provider IN ('naver', 'google', 'instagram'));
