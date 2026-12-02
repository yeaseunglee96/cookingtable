-- S15P31E109-972 (V57): 기록의 레시피 정보 한 벌(재료·인분·난이도·한 줄 소개·팁). 카드의 "레시피 정보"는 휴대폰에만 있어서, 로그아웃(휴대폰을 비움, S15P31E109-936) 뒤 같은 계정으로 다시 로그인하면
-- 되살린 기록의 카드가 비어 있었다(갤럭시 S22, 2026-11-20: 2인분·보통을 골라 저장했는데 인분·난이도가 빈 값으로 돌아옴). 서버에 둘 곳이 없었기 때문이다.
-- 앱이 기록을 서버에 보낸 뒤 이 정보를 따로 올리고(PUT /records/{clientId}/info), 기록을 되살릴 때(GET /records)의 `info`로 받는다.
-- 앱이 보낸 일곱 칸(ingr, serv, level, note, tip, serv_confirmed, level_confirmed)을 그대로 적는다. 앞뒤 공백·줄바꿈도 고치지 않는다. 정보를 모두 비운 것도 빈 칸으로 적어서,
-- 되살릴 때 사람이 지운 글이 옛 값으로 돌아오지 않게 한다. serv_confirmed·level_confirmed는 사람이 인분·난이도를 직접 골랐는지(기본 칩이 아닌지)를 뜻한다.
-- 재료·한 줄 소개·팁은 사람이 쓴 글이라 개인 자료다. 올린 사람만 받을 수 있고(GET /records는 자기 기록만 답한다), 기록을 지울 때(DELETE /records/{clientId})와
-- 계정을 지울 때(DELETE /me, 삭제 작업기의 purge) 함께 지운다. 리워드 때문에 사용자 행이 남는 계정도 이 글은 지운다.
-- 기록 행(app_service.record)에 이어 두지 않고 (사용자, 앱의 기록 id) 쌍으로 적는다(record_cover·record_tombstone과 같은 방식이라 지운 기록의 표시와 함께 다룬다).
-- 글자 수 한도는 앱 카드의 입력 칸(apps/cooking_app/src/lib/infosync.ts INFO_MAX)과 API 검사(RecordInfoApi.InfoIn)와 같고, 표도 같은 규칙을 한 번 더 지킨다. 기존 V1~V56은 바꾸지 않는다.
CREATE TABLE app_service.record_info (
  user_id          uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  client_id        text NOT NULL CHECK (client_id ~ '^[A-Za-z0-9_-]{1,64}$'),   -- 앱의 기록 id. PUT /records/{clientId}와 같은 규칙
  ingr             text NOT NULL CHECK (char_length(ingr) <= 300),              -- 재료
  serv             text NOT NULL CHECK (char_length(serv) <= 20),               -- 인분
  level            text NOT NULL CHECK (char_length(level) <= 20),              -- 난이도
  note             text NOT NULL CHECK (char_length(note) <= 60),               -- 한 줄 소개
  tip              text NOT NULL CHECK (char_length(tip) <= 120),               -- 나만의 팁
  serv_confirmed   boolean NOT NULL,                                            -- 인분을 사람이 직접 골랐다
  level_confirmed  boolean NOT NULL,                                            -- 난이도를 사람이 직접 골랐다
  updated_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, client_id)
);
