-- S15P31E109-930: 모집 영상 리워드 지급 기록 (장효준 결정 2026-11-17).
-- AI가 요리로 보고 구간 판독까지 끝낸 모집 참여자의 영상은 신청 없이 "지급 대기"가 되고, 운영자가 대시보드에서 지급·보류·거절하며,
-- 네이버페이로 직접 보낸 뒤 "보냄"을 기록한다. 1편 10,000원, 1인 최대 3편. 지급하면 바로 받을 수 있는 금액이 된다(보류 기간 없음).
-- 리워드 장부(reward.*)는 운영에서 쓰이지 않아(캠페인 0건) 따로 둔다. 지급 기록이 없는 대상 영상이 "지급 대기"다.

-- 영상마다 지금 상태 하나. 바뀔 때마다 아래 이력 표에 한 줄씩 남는다.
CREATE TABLE app_service.participation_payout (
  record_id     uuid PRIMARY KEY REFERENCES app_service.record(id),
  user_id       uuid NOT NULL REFERENCES app_service.app_user(id),
  campaign_id   text NOT NULL,
  state         text NOT NULL CHECK (state IN ('held', 'rejected', 'paid', 'sent')),
  amount_won    int  NOT NULL CHECK (amount_won BETWEEN 0 AND 100000),
  note          text CHECK (note IS NULL OR char_length(note) BETWEEN 1 AND 200),
  decided_by    text NOT NULL,                  -- 'dashboard-basic:<Basic 사용자>'
  decided_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
  sent_by       text,
  sent_at       timestamptz,
  sent_method   text CHECK (sent_method IS NULL OR sent_method IN ('naverpay', 'bank', 'other')),
  CHECK ((state = 'sent') = (sent_at IS NOT NULL))
);
CREATE INDEX participation_payout_user ON app_service.participation_payout(user_id, state);

-- 누가 언제 무엇을 했는지. 지우거나 고치지 않는다.
CREATE TABLE app_service.participation_payout_event (
  id           bigserial PRIMARY KEY,
  record_id    uuid NOT NULL REFERENCES app_service.record(id),
  action       text NOT NULL CHECK (action IN ('pay', 'hold', 'reject', 'reopen', 'sent')),
  from_state   text NOT NULL,                   -- 'queue' = 지급 기록이 없던 상태
  to_state     text NOT NULL,
  amount_won   int,
  note         text,
  actor        text NOT NULL,
  at           timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX participation_payout_event_record ON app_service.participation_payout_event(record_id, id);
