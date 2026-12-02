-- S15P31E109-639 (V26): 기록 지우기. 한 휴대폰에서 지운 기록이 같은 계정의 다른 휴대폰에서 되살아나지 않도록, 서버가 "이 기록은 지웠다"를 기억한다.
-- 앱에는 지금까지 기록 하나를 지우는 호출이 없어서, 지운 기록이 기록 되살리기(GET /records)로 다시 내려왔다(S15P31E109-351, 557).
-- 기록 행(app_service.record)과 점수·미션·배지는 그대로 둔다(지워도 이미 받은 점수는 내려가지 않는다). 지운 기록의 id만 따로 적는다.
--  1. 목록에서 뺀다: GET /records는 지운 기록을 돌려주지 않고, 지운 id 목록(deleted)을 함께 준다. 아직 그 기록을 가진 다른 휴대폰은 그 목록으로 자기 사본을 지운다.
--  2. 다시 만들지 못하게 한다: 같은 id로 PUT /records/{id}를 하면 410(record_deleted)이다. 보내는 도중에 지운 기록은 서버에 한 번도 올라오지 않았을 수 있어서,
--     기록 행이 아니라 (사용자, 앱의 기록 id) 쌍으로 적는다.
-- 지우는 일은 되돌리지 않는다(행을 지우지 않는다). 계정 삭제(AppApi DELETE /me)가 이 표도 함께 지운다. 기존 V1~V25는 바꾸지 않는다.
CREATE TABLE app_service.record_tombstone (
  user_id     uuid NOT NULL REFERENCES app_service.app_user(id),
  client_id   text NOT NULL CHECK (client_id ~ '^[A-Za-z0-9_-]{1,64}$'),   -- 앱의 기록 id. PUT /records/{clientId}와 같은 규칙
  deleted_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, client_id)
);
