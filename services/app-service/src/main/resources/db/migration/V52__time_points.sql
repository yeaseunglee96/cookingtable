-- S15P31E109-839: 영상 길이에 비례하는 포인트(시간 비례 포인트). 사용자(장효준) 결정 2026-11-16.
--
-- 왜: 라벨링 영상은 시장에서 1시간 단위로 거래된다. 그래서 다음 캠페인부터는 "영상 한 편에 얼마(원)" 대신
--     "영상 1시간 = 1,000p"로 초 단위 비례해 포인트를 쌓는다(21분 = 350p). 포인트의 원화 환산 비율은 데이터 판매가
--     시작되면 정하며 지금은 정해져 있지 않다. 그래서 이 포인트는 원화 장부(reward.account·reward.ledger·출금)와
--     완전히 다른 표에 둔다. 출금·환전·선물·결제 기능은 없다(LEGAL_TAX.md 2절, 선불전자지급수단 규제 위험).
--
-- 기존 동작은 그대로다:
--   - 기존 캠페인은 모두 reward_unit = 'won_per_video'(편당 금액, 1P = 1원)로 남는다. 진행 중인 모집(1편 1만 원, 최대 3편)의
--     약속·금액·장부는 바뀌지 않는다. 아래 함수는 시간 비례 캠페인일 때만 새 갈래로 간다.
--   - 자동 관문 G0~G5(reward.submit)와 운영자 승인·거절·회수·보류 해제 순서는 두 방식이 같다.
--
-- 시간 비례 캠페인(reward_unit = 'points_per_hour')의 칸 뜻:
--   points_per_hour  영상 1시간에 줄 포인트(기본 1000). 승인 때 duration_s / 3600 * points_per_hour 를 소수 6자리까지 저장한다.
--   budget           이 캠페인에서 쌓일 수 있는 포인트 상한(p). 원이 아니다.
--   spent            올림(points_spent). 다른 화면·API가 쓰는 "spent < budget 이면 열린 캠페인" 조건이 그대로 맞게 한다.
--   points_spent     실제로 쌓인 포인트 합계(소수 포함).
--   base_points, step_bonus  0 고정. 원화가 이 캠페인에서 움직이지 않는다는 것을 DB가 보장한다.

ALTER TABLE reward.campaign
  ADD COLUMN reward_unit text NOT NULL DEFAULT 'won_per_video' CHECK (reward_unit IN ('won_per_video','points_per_hour')),
  ADD COLUMN points_per_hour numeric(10,3),
  ADD COLUMN points_spent numeric(18,6) NOT NULL DEFAULT 0 CHECK (points_spent >= 0);

-- V11의 base_points > 0 은 편당 금액 캠페인에만 맞다. 이름은 PostgreSQL이 붙인 것을 찾아 지운다.
DO $$
DECLARE n text;
BEGIN
  FOR n IN SELECT conname FROM pg_constraint
            WHERE conrelid = 'reward.campaign'::regclass AND contype = 'c'
              AND pg_get_constraintdef(oid) ~ '^CHECK \(\(base_points > 0\)\)$' LOOP
    EXECUTE format('ALTER TABLE reward.campaign DROP CONSTRAINT %I', n);
  END LOOP;
END $$;

ALTER TABLE reward.campaign
  ADD CONSTRAINT campaign_unit_amounts CHECK (CASE reward_unit
    WHEN 'won_per_video'   THEN base_points > 0 AND points_per_hour IS NULL AND points_spent = 0
    WHEN 'points_per_hour' THEN base_points = 0 AND step_bonus = 0 AND points_per_hour > 0 AND points_per_hour <= 100000
                                AND points_spent <= budget AND spent = ceil(points_spent)
  END);

-- 금액 기준은 한 번 만들면 바꾸지 않는다(기준을 바꾸면 새 캠페인). V37·V38·V39와 같은 방식.
CREATE FUNCTION reward.campaign_unit_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.reward_unit IS DISTINCT FROM OLD.reward_unit OR NEW.points_per_hour IS DISTINCT FROM OLD.points_per_hour THEN
    RAISE EXCEPTION 'campaign reward unit is immutable' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER campaign_unit_immutable BEFORE UPDATE OF reward_unit, points_per_hour ON reward.campaign
  FOR EACH ROW EXECUTE FUNCTION reward.campaign_unit_immutable();

-- 제출 한 건의 시간 비례 포인트. 원화 points 와 동시에 차지 않는다.
ALTER TABLE reward.submission ADD COLUMN time_points numeric(16,6) CHECK (time_points > 0);
DO $$
DECLARE n text;
BEGIN
  FOR n IN SELECT conname FROM pg_constraint
            WHERE conrelid = 'reward.submission'::regclass AND contype = 'c'
              AND pg_get_constraintdef(oid) LIKE '%(points IS NOT NULL)%'
              AND pg_get_constraintdef(oid) NOT LIKE '%time_points%' LOOP
    EXECUTE format('ALTER TABLE reward.submission DROP CONSTRAINT %I', n);
  END LOOP;
END $$;
ALTER TABLE reward.submission
  ADD CONSTRAINT submission_amount_by_state CHECK ((state IN ('approved','revoked','released')) = (points IS NOT NULL OR time_points IS NOT NULL)),
  ADD CONSTRAINT submission_one_unit CHECK (points IS NULL OR time_points IS NULL);

-- ---------- 시간 비례 포인트 장부: 원화 장부와 다른 표 ----------
-- pending   승인됐지만 보류 기간(hold_days)이 안 지난 포인트. 이 동안 학습 동의를 철회하면 회수된다.
-- confirmed 보류 기간이 지나 확정된 포인트. 출금·이전 기능은 없다.
CREATE TABLE reward.point_account (
  user_id   uuid PRIMARY KEY REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  pending   numeric(18,6) NOT NULL DEFAULT 0 CHECK (pending >= 0),
  confirmed numeric(18,6) NOT NULL DEFAULT 0 CHECK (confirmed >= 0)
);

CREATE TABLE reward.point_ledger (
  id              bigserial PRIMARY KEY,
  user_id         uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  bucket          text NOT NULL CHECK (bucket IN ('pending','confirmed')),
  delta           numeric(16,6) NOT NULL CHECK (delta <> 0),
  kind            text NOT NULL CHECK (kind IN ('accrue','clawback','release')),
  submission_id   uuid NOT NULL REFERENCES reward.submission(id),
  duration_s      numeric(9,3) NOT NULL CHECK (duration_s > 0),     -- 계산에 쓴 영상 길이(초)
  points_per_hour numeric(10,3) NOT NULL CHECK (points_per_hour > 0), -- 계산에 쓴 비율
  dedupe_key      text NOT NULL,
  created_by      text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (user_id, dedupe_key),
  CHECK (CASE kind
    WHEN 'accrue'   THEN bucket = 'pending' AND delta > 0
    WHEN 'clawback' THEN bucket = 'pending' AND delta < 0
    WHEN 'release'  THEN (bucket = 'pending' AND delta < 0) OR (bucket = 'confirmed' AND delta > 0)
  END)
);
CREATE INDEX point_ledger_user ON reward.point_ledger(user_id, id);
CREATE TRIGGER point_ledger_no_update BEFORE UPDATE OR DELETE ON reward.point_ledger FOR EACH ROW EXECUTE FUNCTION reward.ledger_append_only();

-- 영상 길이 → 포인트. 초 단위 비례, 소수 6자리(1초 = 0.277778p).
CREATE FUNCTION reward.time_points(p_duration numeric, p_per_hour numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE AS $$ SELECT round(p_duration * p_per_hour / 3600, 6) $$;

CREATE FUNCTION reward._book_time(p_user uuid, p_bucket text, p_delta numeric, p_kind text, p_sub uuid, p_duration numeric, p_rate numeric, p_key text, p_by text)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n int;
BEGIN
  INSERT INTO reward.point_ledger(user_id, bucket, delta, kind, submission_id, duration_s, points_per_hour, dedupe_key, created_by)
  VALUES (p_user, p_bucket, p_delta, p_kind, p_sub, p_duration, p_rate, p_key, p_by) ON CONFLICT (user_id, dedupe_key) DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n = 0 THEN RETURN false; END IF;
  IF p_bucket = 'pending' THEN UPDATE reward.point_account SET pending = pending + p_delta WHERE user_id = p_user;
  ELSE UPDATE reward.point_account SET confirmed = confirmed + p_delta WHERE user_id = p_user; END IF;
  RETURN true;
END $$;

-- ---------- 승인: 시간 비례 캠페인이면 포인트 장부에, 아니면 V11 그대로 원화 장부에 ----------
-- 반환값은 원화 포인트다. 시간 비례 캠페인은 원화가 없으므로 NULL을 돌려주고, 포인트는 submission.time_points 에 있다.
CREATE OR REPLACE FUNCTION reward.approve(p_sub uuid, p_admin text, p_now timestamptz DEFAULT clock_timestamp())
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE s reward.submission; c reward.campaign; mode text; pts bigint; tp numeric;
BEGIN
  SELECT * INTO s FROM reward.submission WHERE id = p_sub FOR UPDATE;
  IF s.state IN ('approved','released') THEN RETURN s.points; END IF;           -- 다시 눌러도 한 번
  IF s.state <> 'in_review' THEN RAISE EXCEPTION 'cannot approve %', s.state; END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = s.campaign_id FOR UPDATE;    -- 잠금 순서: campaign → account
  IF c.reward_unit = 'points_per_hour' THEN
    tp := reward.time_points(s.duration_s, c.points_per_hour);
    IF tp <= 0 THEN RAISE EXCEPTION 'cannot approve zero points' USING ERRCODE = 'check_violation'; END IF;
    IF c.points_spent + tp > c.budget THEN RAISE EXCEPTION 'budget exhausted' USING ERRCODE = 'check_violation'; END IF;
    UPDATE reward.campaign SET points_spent = points_spent + tp, spent = ceil(points_spent + tp) WHERE id = c.id;
    INSERT INTO reward.point_account(user_id) VALUES (s.user_id) ON CONFLICT DO NOTHING;
    PERFORM 1 FROM reward.point_account WHERE user_id = s.user_id FOR UPDATE;
    PERFORM reward._book_time(s.user_id, 'pending', tp, 'accrue', s.id, s.duration_s, c.points_per_hour, 'accrue:' || s.id, p_admin);
    UPDATE reward.submission SET state = 'approved', time_points = tp, decided_by = p_admin, decided_at = p_now,
           release_after = p_now + make_interval(days => c.hold_days) WHERE id = p_sub;
    INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'approve', p_sub::text, 'time_points=' || tp);
    RETURN NULL;
  END IF;
  SELECT confirm_mode INTO mode FROM app_service.step_revision WHERE record_id = s.record_id AND revision = s.step_revision;
  pts := c.base_points + CASE WHEN mode = 'step' THEN c.step_bonus ELSE 0 END;
  IF c.spent + pts > c.budget THEN RAISE EXCEPTION 'budget exhausted' USING ERRCODE = 'check_violation'; END IF;
  UPDATE reward.campaign SET spent = spent + pts WHERE id = c.id;
  INSERT INTO reward.account(user_id) VALUES (s.user_id) ON CONFLICT DO NOTHING;
  PERFORM 1 FROM reward.account WHERE user_id = s.user_id FOR UPDATE;
  PERFORM reward._book(s.user_id, 'pending', pts, 'accrue', s.id, NULL, 'accrue:' || s.id, p_admin);
  UPDATE reward.submission SET state = 'approved', points = pts, decided_by = p_admin, decided_at = p_now,
         release_after = p_now + make_interval(days => c.hold_days) WHERE id = p_sub;
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'approve', p_sub::text, 'points=' || pts);
  RETURN pts;
END $$;

-- 보류 중에만 회수한다. 캠페인 사용량도 돌려놓는다.
CREATE OR REPLACE FUNCTION reward.revoke(p_sub uuid, p_actor text, p_reason text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE s reward.submission; c reward.campaign;
BEGIN
  SELECT * INTO s FROM reward.submission WHERE id = p_sub FOR UPDATE;
  IF s.state = 'revoked' THEN RETURN; END IF;
  IF s.state <> 'approved' THEN RAISE EXCEPTION 'cannot revoke %', s.state; END IF;
  IF s.time_points IS NOT NULL THEN
    SELECT * INTO c FROM reward.campaign WHERE id = s.campaign_id;
    UPDATE reward.campaign SET points_spent = points_spent - s.time_points, spent = ceil(points_spent - s.time_points) WHERE id = s.campaign_id;
    PERFORM 1 FROM reward.point_account WHERE user_id = s.user_id FOR UPDATE;
    PERFORM reward._book_time(s.user_id, 'pending', -s.time_points, 'clawback', s.id, s.duration_s, c.points_per_hour, 'clawback:' || s.id, p_actor);
  ELSE
    UPDATE reward.campaign SET spent = spent - s.points WHERE id = s.campaign_id;
    PERFORM 1 FROM reward.account WHERE user_id = s.user_id FOR UPDATE;
    PERFORM reward._book(s.user_id, 'pending', -s.points, 'clawback', s.id, NULL, 'clawback:' || s.id, p_actor);
  END IF;
  UPDATE reward.submission SET state = 'revoked', reason = p_reason WHERE id = p_sub;
  INSERT INTO reward.admin_action(actor, action, target, reason)
    SELECT p_actor, 'revoke', p_sub::text, p_reason WHERE p_actor LIKE 'admin:%';
END $$;

-- V37 본문에 시간 비례 갈래만 더한다: 보류가 끝나면 원화 대신 포인트 장부에서 pending → confirmed.
CREATE OR REPLACE FUNCTION reward.release_due(p_now timestamptz DEFAULT clock_timestamp())
RETURNS TABLE(released int, revoked int) LANGUAGE plpgsql AS $$
DECLARE s reward.submission; b reward.bonus; train boolean; r int := 0; v int := 0; rate numeric;
BEGIN
  -- 560: 승인과 같은 잠금 순서(campaign → account)로 맞춘다.
  PERFORM 1 FROM reward.campaign
   WHERE id IN (SELECT campaign_id FROM reward.submission WHERE state = 'approved' AND release_after <= p_now)
   ORDER BY id FOR UPDATE;
  FOR s IN SELECT * FROM reward.submission WHERE state = 'approved' AND release_after <= p_now ORDER BY id FOR UPDATE SKIP LOCKED LOOP
    SELECT ce.train INTO train FROM app_service.consent_event ce WHERE ce.record_id = s.record_id ORDER BY seq DESC LIMIT 1;
    IF (SELECT consent_basis FROM reward.campaign WHERE id = s.campaign_id) = 'legacy_train' AND NOT coalesce(train, false) THEN
      PERFORM reward.revoke(s.id, 'system', 'consent withdrawn before release'); v := v + 1; CONTINUE;
    END IF;
    IF s.time_points IS NOT NULL THEN
      SELECT points_per_hour INTO rate FROM reward.campaign WHERE id = s.campaign_id;
      PERFORM 1 FROM reward.point_account WHERE user_id = s.user_id FOR UPDATE;
      PERFORM reward._book_time(s.user_id, 'pending',  -s.time_points, 'release', s.id, s.duration_s, rate, 'release-out:' || s.id, 'system');
      PERFORM reward._book_time(s.user_id, 'confirmed', s.time_points, 'release', s.id, s.duration_s, rate, 'release-in:'  || s.id, 'system');
    ELSE
      PERFORM 1 FROM reward.account WHERE user_id = s.user_id FOR UPDATE;
      PERFORM reward._book(s.user_id, 'pending',  -s.points, 'release', s.id, NULL, 'release-out:' || s.id, 'system');
      PERFORM reward._book(s.user_id, 'available', s.points, 'release', s.id, NULL, 'release-in:'  || s.id, 'system');
    END IF;
    UPDATE reward.submission SET state = 'released', released_at = p_now WHERE id = s.id;
    r := r + 1;
  END LOOP;
  -- 추가 리워드: 운영자가 근거를 보고 준 것이라 동의 재확인 없이 보류 기간만 지나면 해제한다
  FOR b IN SELECT * FROM reward.bonus WHERE state = 'approved' AND release_after <= p_now ORDER BY id FOR UPDATE SKIP LOCKED LOOP
    PERFORM 1 FROM reward.account WHERE user_id = b.user_id FOR UPDATE;
    PERFORM reward._book2(b.user_id, 'pending',  -b.points, 'release', NULL, b.id, 'bonus-release-out:' || b.id, 'system');
    PERFORM reward._book2(b.user_id, 'available', b.points, 'release', NULL, b.id, 'bonus-release-in:'  || b.id, 'system');
    UPDATE reward.bonus SET state = 'released', released_at = p_now WHERE id = b.id;
    r := r + 1;
  END LOOP;
  RETURN QUERY SELECT r, v;
END $$;

-- 추가 리워드(원화)는 원화 캠페인 예산에서만 나간다. 시간 비례 캠페인의 budget 은 포인트 상한이라 섞지 않는다.
-- V21 본문 앞에 확인 하나만 더한다.
CREATE OR REPLACE FUNCTION reward.grant_bonus(p_id uuid, p_campaign text, p_user uuid, p_kind text, p_key text, p_record uuid,
                                   p_url text, p_metric bigint, p_note text, p_points bigint, p_admin text,
                                   p_now timestamptz DEFAULT clock_timestamp())
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE c reward.campaign; prev reward.bonus;
BEGIN
  SELECT * INTO prev FROM reward.bonus WHERE id = p_id;
  IF FOUND THEN RETURN prev.points; END IF;
  IF p_admin NOT LIKE 'admin:%' THEN RAISE EXCEPTION 'operator only' USING ERRCODE = 'insufficient_privilege'; END IF;
  IF p_points IS NULL OR p_points <= 0 OR p_points > 50000 THEN RAISE EXCEPTION 'bonus points out of range' USING ERRCODE = 'check_violation'; END IF;
  IF EXISTS (SELECT 1 FROM reward.campaign WHERE id = p_campaign AND reward_unit = 'points_per_hour') THEN
    RAISE EXCEPTION 'bonus needs a won campaign' USING ERRCODE = 'check_violation';
  END IF;
  IF p_record IS NOT NULL AND NOT EXISTS (SELECT 1 FROM app_service.record WHERE id = p_record AND user_id = p_user) THEN
    RAISE EXCEPTION 'record not owned' USING ERRCODE = 'check_violation';
  END IF;
  IF EXISTS (SELECT 1 FROM reward.bonus WHERE user_id = p_user AND kind = p_kind AND achievement_key = p_key) THEN
    SELECT * INTO prev FROM reward.bonus WHERE id = p_id;
    IF FOUND THEN RETURN prev.points; END IF;
    RAISE EXCEPTION 'bonus already granted' USING ERRCODE = 'unique_violation';
  END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = p_campaign FOR UPDATE;   -- 잠금 순서: campaign → account
  IF NOT FOUND THEN RAISE EXCEPTION 'no campaign %', p_campaign; END IF;
  IF c.spent + p_points > c.budget THEN RAISE EXCEPTION 'budget exhausted' USING ERRCODE = 'check_violation'; END IF;
  BEGIN
    UPDATE reward.campaign SET spent = spent + p_points WHERE id = c.id;
    INSERT INTO reward.bonus(id, campaign_id, user_id, kind, achievement_key, record_id, evidence_url, evidence_metric, evidence_note,
                             points, state, decided_by, decided_at, release_after)
    VALUES (p_id, c.id, p_user, p_kind, p_key, p_record, p_url, p_metric, p_note, p_points, 'approved', p_admin, p_now,
            p_now + make_interval(days => c.hold_days));
  EXCEPTION WHEN unique_violation THEN
    SELECT * INTO prev FROM reward.bonus WHERE id = p_id;
    IF FOUND THEN RETURN prev.points; END IF;
    RAISE EXCEPTION 'bonus already granted' USING ERRCODE = 'unique_violation';
  END;
  INSERT INTO reward.account(user_id) VALUES (p_user) ON CONFLICT DO NOTHING;
  PERFORM 1 FROM reward.account WHERE user_id = p_user FOR UPDATE;
  PERFORM reward._book2(p_user, 'pending', p_points, 'bonus', NULL, p_id, 'bonus:' || p_id, p_admin);
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'bonus', p_id::text, p_kind || ' ' || p_key || ': ' || p_note);
  RETURN p_points;
END $$;

-- ---------- 대사 ----------
-- 비어 있어야 정상. V11의 두 검사(원화 잔액·원화 캠페인)에 포인트 잔액·시간 비례 캠페인 검사를 더한다.
-- 열 이름과 순서는 V11과 같다(운영자 API가 그대로 읽는다). 포인트 값은 numeric 이라 열 형을 numeric 으로 넓힌다.
DROP VIEW reward.reconcile;
CREATE VIEW reward.reconcile AS
  SELECT 'account' AS what, a.user_id::text AS id, a.pending::numeric AS cached_pending, a.available::numeric AS cached_available,
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0)::numeric AS ledger_pending,
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'available'), 0)::numeric AS ledger_available
    FROM reward.account a LEFT JOIN reward.ledger l ON l.user_id = a.user_id
   GROUP BY a.user_id, a.pending, a.available
  HAVING a.pending <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0)
      OR a.available <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'available'), 0)
  UNION ALL
  SELECT 'campaign', c.id, c.spent::numeric, NULL, x.used, NULL
    FROM reward.campaign c
    CROSS JOIN LATERAL (SELECT
        (coalesce((SELECT sum(points) FROM reward.submission s WHERE s.campaign_id = c.id AND s.state IN ('approved','released')), 0)
       + coalesce((SELECT sum(points) FROM reward.bonus b WHERE b.campaign_id = c.id AND b.state IN ('approved','released')), 0))::numeric AS used) x
   WHERE c.reward_unit = 'won_per_video' AND c.spent <> x.used
  UNION ALL
  SELECT 'point_account', a.user_id::text, a.pending, a.confirmed,
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0),
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'confirmed'), 0)
    FROM reward.point_account a LEFT JOIN reward.point_ledger l ON l.user_id = a.user_id
   GROUP BY a.user_id, a.pending, a.confirmed
  HAVING a.pending <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0)
      OR a.confirmed <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'confirmed'), 0)
  UNION ALL
  SELECT 'point_campaign', c.id, c.points_spent, NULL, x.used, NULL
    FROM reward.campaign c
    CROSS JOIN LATERAL (SELECT coalesce((SELECT sum(time_points) FROM reward.submission s
                                          WHERE s.campaign_id = c.id AND s.state IN ('approved','released')), 0) AS used) x
   WHERE c.reward_unit = 'points_per_hour' AND c.points_spent <> x.used;
