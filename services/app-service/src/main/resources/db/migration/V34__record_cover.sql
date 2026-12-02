-- S15P31E109-692 (V34): 기록의 대표 사진 한 장. 새로 설치한 앱이나 다른 휴대폰에서 기록을 되살리면(GET /records) 단계 목록만 내려와 사진이 비어 있었다(S15P31E109-351).
-- 앱이 기록을 서버에 보낸 뒤 작은 JPEG(가로 480px 안팎, 보통 수십 KB) 한 장을 올리고(PUT /records/{clientId}/cover), 되살리기 때 받아(GET) 기록장·홈·카드에 보여 준다.
-- 영상의 한 장면이라 개인 자료다. 올린 사람만 받을 수 있고, 기록을 지울 때(DELETE /records/{clientId})와 계정을 지울 때(DELETE /me, 삭제 작업기의 purge) 함께 지운다.
-- 기록 행(app_service.record)에 이어 두지 않고 (사용자, 앱의 기록 id) 쌍으로 적는다. record_tombstone과 같은 쌍이라, 지운 기록의 표시와 함께 다룰 수 있다.
-- 크기와 JPEG 첫 바이트(FF D8 FF)는 API가 먼저 검사해 413·422로 답하고, 표도 같은 규칙을 한 번 더 지킨다. 기존 V1~V33은 바꾸지 않는다.
CREATE TABLE app_service.record_cover (
  user_id     uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  client_id   text NOT NULL CHECK (client_id ~ '^[A-Za-z0-9_-]{1,64}$'),   -- 앱의 기록 id. PUT /records/{clientId}와 같은 규칙
  jpeg        bytea NOT NULL CHECK (octet_length(jpeg) BETWEEN 4 AND 307200 AND substring(jpeg FROM 1 FOR 3) = decode('ffd8ff', 'hex')),   -- 300 KB 이하 JPEG
  updated_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, client_id)
);
-- JPEG는 이미 압축돼 있어 다시 압축해도 줄지 않는다: 저장할 때 압축을 시도하지 않는다
ALTER TABLE app_service.record_cover ALTER COLUMN jpeg SET STORAGE EXTERNAL;
