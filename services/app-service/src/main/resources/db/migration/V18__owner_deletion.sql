-- S15P31E109-542 (V18, 549·537·558이 V15~V17을 먼저 씀): 계정 삭제의 앱 서버 몫(설계 S15P31E109-522, db/prototypes/account_deletion_v1).
-- 로그인 서버(조정자)가 먼저 모든 서비스에서 그 사람을 차단하고, 그다음 지운다. 차단 뒤에는 남은 접근 토큰(최대 1시간)으로
-- 요청해도 API가 410(account_deleted)으로 거절하고, DB도 같은 owner_id의 앱 사용자를 다시 만들지 못하게 막는다.
-- 그래서 지운 뒤에 데이터가 다시 생기지 않는다. 기존 V1~V17은 바꾸지 않는다.
CREATE TABLE app_service.owner_tombstone (
  owner_id    text PRIMARY KEY CHECK (char_length(owner_id) BETWEEN 1 AND 128),
  blocked_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  purged_at   timestamptz            -- 지우기가 끝난 시각(다시 불러도 처음 시각을 유지)
);

CREATE FUNCTION app_service.refuse_blocked_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM app_service.owner_tombstone WHERE owner_id = NEW.owner_id) THEN
    RAISE EXCEPTION 'account_deleted' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER app_user_not_blocked BEFORE INSERT ON app_service.app_user FOR EACH ROW EXECUTE FUNCTION app_service.refuse_blocked_owner();
