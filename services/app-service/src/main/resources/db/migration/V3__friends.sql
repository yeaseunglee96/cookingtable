-- V3 (S15P31E109-329): 친구 랭킹. 사람마다 초대 코드 하나, 코드를 입력하면 양쪽 모두 친구가 된다.
CREATE TABLE app_service.friend_code (
  user_id  uuid PRIMARY KEY REFERENCES app_service.app_user(id),
  code     text NOT NULL UNIQUE CHECK (code ~ '^[A-Z2-9]{6}$')
);

CREATE TABLE app_service.friendship (
  user_id    uuid NOT NULL REFERENCES app_service.app_user(id),
  friend_id  uuid NOT NULL REFERENCES app_service.app_user(id),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, friend_id),
  CHECK (user_id <> friend_id)
);
