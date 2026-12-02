-- 요리 기록 앱 서비스 DB 설계 초안 (S15P31E109-263). 실행용 마이그레이션이 아니라 검토용이다.
-- 장효준 request-service와 같은 PostgreSQL을 쓰되 스키마를 나눈다(robotable_service와 섞지 않음).
-- 원칙: 사용자 단계 수정과 동의는 덮어쓰지 않고 이력으로 쌓는다(사람 검수 후보 데이터의 출처 보존).
--       점수는 이벤트로 쌓고 랭킹은 집계한다(같은 이벤트 중복 지급은 키로 막는다).

CREATE SCHEMA app_service;

-- 앱 사용자. owner_id는 request-service의 owner_id와 같은 값을 쓴다(인증 방식은 협의 필요).
CREATE TABLE app_service.app_user (
  id          uuid PRIMARY KEY,
  owner_id    text NOT NULL UNIQUE,
  nickname    text NOT NULL UNIQUE CHECK (char_length(nickname) BETWEEN 2 AND 20),
  created_at  timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- 앱에서 저장한 요리 기록의 메타데이터. 영상 파일은 request-service(media_input/request)가 갖고 request_id로 잇는다.
CREATE TABLE app_service.record (
  id           uuid PRIMARY KEY,
  user_id      uuid NOT NULL REFERENCES app_service.app_user(id),
  client_id    text NOT NULL,                 -- 앱의 기록 id (예: r1a2b3c). 재전송해도 같은 행
  dish         text NOT NULL CHECK (char_length(dish) BETWEEN 1 AND 60),
  recorded_on  date NOT NULL,                 -- 앱 기록 날짜(주간 미션·랭킹 기준)
  duration_s   numeric(9,3) NOT NULL CHECK (duration_s > 0),
  share_mark   boolean NOT NULL DEFAULT true,
  request_id   uuid,                          -- request-service 요청(업로드한 경우만)
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (user_id, client_id)
);

-- 학습 활용 동의 이력. 최신 행이 현재 상태. 철회도 행으로 남긴다.
CREATE TABLE app_service.consent_event (
  record_id   uuid NOT NULL REFERENCES app_service.record(id),
  seq         int  NOT NULL CHECK (seq > 0),
  train       boolean NOT NULL,
  changed_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (record_id, seq)
);

-- 사용자가 결과 화면에서 확정한 단계 목록(버전마다 한 행, 덮어쓰지 않음).
-- 사람 검수 "후보"다. Dataset의 labels_<작성자>.csv나 팀 합의본으로 자동 승격하지 않는다.
CREATE TABLE app_service.step_revision (
  record_id     uuid NOT NULL REFERENCES app_service.record(id),
  revision      int  NOT NULL CHECK (revision > 0),
  analyzer      text NOT NULL,                -- 처음 단계를 만든 쪽: 'example-split' | 's1s4:<version>'
  steps         jsonb NOT NULL,               -- [{label,start_s,end_s,wrong,edited}] 시작 순, 겹침 없음(서버 검증)
  fixed_count   int  NOT NULL CHECK (fixed_count >= 0),
  submitted_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (record_id, revision)
);

-- 주간 미션(운영자가 바꿀 수 있게 DB에 둔다). 앱의 src/lib/missions.ts 목록이 첫 데이터.
CREATE TABLE app_service.mission (
  week_start  date NOT NULL CHECK (extract(isodow FROM week_start) = 1),  -- 월요일
  id          text NOT NULL,
  title       text NOT NULL,
  hint        text NOT NULL,
  dish_regex  text NOT NULL,
  goal        int  NOT NULL CHECK (goal > 0),
  points      int  NOT NULL CHECK (points >= 0),
  PRIMARY KEY (week_start, id)
);

-- 점수 이벤트. 랭킹은 이 표를 주 단위로 합산한다. dedupe_key로 같은 보상을 두 번 주지 않는다.
CREATE TABLE app_service.score_event (
  id           bigserial PRIMARY KEY,
  user_id      uuid NOT NULL REFERENCES app_service.app_user(id),
  kind         text NOT NULL CHECK (kind IN ('record','fix','share_mark','mission','badge')),
  points       int  NOT NULL CHECK (points >= 0),
  record_id    uuid REFERENCES app_service.record(id),
  dedupe_key   text NOT NULL,                 -- 예: 'record:<record_id>', 'mission:2026-10-26:egg', 'badge:streak3'
  occurred_on  date NOT NULL,                 -- 주간 집계 기준 날짜
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (user_id, dedupe_key)
);

-- 주간 랭킹(배지 점수는 누적 보상이라 제외; 앱 src/lib/ranking.ts와 같은 규칙).
CREATE VIEW app_service.weekly_score AS
SELECT user_id,
       date_trunc('week', occurred_on)::date AS week_start,
       sum(points) AS score
FROM app_service.score_event
WHERE kind <> 'badge'
GROUP BY user_id, date_trunc('week', occurred_on);
