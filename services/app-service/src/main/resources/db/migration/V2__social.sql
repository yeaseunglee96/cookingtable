-- V2 (S15P31E109-328): weekly ranking rewards, "따라 했어요" counts.
-- 주간 보상은 score_event의 새 kind 'weekly'로 남기고, 배지처럼 주간 랭킹 합계에서는 뺀다(보상이 다음 주 순위를 올리지 않게).
ALTER TABLE app_service.score_event DROP CONSTRAINT score_event_kind_check;
ALTER TABLE app_service.score_event ADD CONSTRAINT score_event_kind_check CHECK (kind IN ('record','fix','share_mark','mission','badge','weekly'));

CREATE OR REPLACE VIEW app_service.weekly_score AS
SELECT user_id,
       date_trunc('week', occurred_on)::date AS week_start,
       sum(points) AS score
FROM app_service.score_event
WHERE kind NOT IN ('badge', 'weekly')
GROUP BY user_id, date_trunc('week', occurred_on);

-- 누가 어떤 공개 영상(앱 둘러보기 카드 키)을 따라 찍었는지. 한 사람이 한 영상을 여러 번 따라 해도 한 번만 센다.
CREATE TABLE app_service.follow (
  user_id     uuid NOT NULL REFERENCES app_service.app_user(id),
  card_key    text NOT NULL CHECK (card_key ~ '^[A-Za-z0-9_-]{1,40}$'),
  created_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, card_key)
);
