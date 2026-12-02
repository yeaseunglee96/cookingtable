-- S15P31E109-554: 로그인하지 않은 사람도 영상 AI 단계 나누기를 쓸 수 있게 한다(비회원 판독).
--  1. 비회원 판독은 사용자(app_user) 없이 기록한다. user_id 대신 guest_key(앱이 만든 기기 ID의 SHA-256)와
--     guest_ip(접속 IP의 SHA-256)를 남긴다. 원래 값은 저장하지 않는다.
--  2. 한 행은 회원(user_id) 또는 비회원(guest_key) 중 하나여야 한다.
--  3. 하루 한도는 이 두 해시와 stage = 'read' 행 수로 센다(StepReader).
--  4. 기존 회원 행·계정 삭제(user_id 기준)·운영자 조회(app_user 조인)는 그대로다. 비회원 행은 조인에서 빠진다.

ALTER TABLE app_service.read_usage ALTER COLUMN user_id DROP NOT NULL;
ALTER TABLE app_service.read_usage ADD COLUMN guest_key text, ADD COLUMN guest_ip text;
ALTER TABLE app_service.read_usage ADD CONSTRAINT read_usage_who CHECK ((user_id IS NULL) <> (guest_key IS NULL));
CREATE INDEX read_usage_guest_day ON app_service.read_usage(guest_key, created_at) WHERE guest_key IS NOT NULL;
CREATE INDEX read_usage_guest_ip_day ON app_service.read_usage(guest_ip, created_at) WHERE guest_ip IS NOT NULL;

ALTER TABLE app_service.step_read ALTER COLUMN user_id DROP NOT NULL;
ALTER TABLE app_service.step_read ADD COLUMN guest_key text;
ALTER TABLE app_service.step_read ADD CONSTRAINT step_read_who CHECK ((user_id IS NULL) <> (guest_key IS NULL));
