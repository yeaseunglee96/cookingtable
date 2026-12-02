-- S15P31E109-484: 요리 영상 리워드(현금성 포인트) 적립·지급. 설계·시나리오 검증은 S15P31E109-471(db/prototypes/reward_payout_v1).
-- 기존 V1~V9 테이블은 바꾸지 않는다. 기능은 app.reward.enabled=true로 켜기 전까지 쓰이지 않는다.
-- 1P = 1원. 금액은 모두 bigint 포인트. 원장(ledger)은 행 추가만 하고, 잔액(account)은 같은 트랜잭션에서 갱신하는 캐시다.
-- 상태를 바꾸는 쓰기는 모두 아래 함수로만 한다. 함수가 잠금 순서(campaign → account)와 멱등을 책임진다.
CREATE SCHEMA reward;

-- 캠페인: 기준 버전·금액·예산·상한을 한 행에 고정한다. 기준을 바꾸면 새 캠페인을 만든다.
CREATE TABLE reward.campaign (
  id             text PRIMARY KEY,
  rules_version  text NOT NULL,
  base_points    bigint NOT NULL CHECK (base_points > 0),
  step_bonus     bigint NOT NULL DEFAULT 0 CHECK (step_bonus >= 0),   -- 단계별 확인(confirm_mode='step')이면 추가
  budget         bigint NOT NULL CHECK (budget > 0),
  spent          bigint NOT NULL DEFAULT 0 CHECK (spent >= 0),
  min_duration_s numeric(9,3) NOT NULL DEFAULT 60,
  min_steps      int NOT NULL DEFAULT 3,
  daily_cap      int NOT NULL DEFAULT 2,
  monthly_cap    int NOT NULL DEFAULT 20,
  hold_days      int NOT NULL DEFAULT 7 CHECK (hold_days >= 0),
  starts_at      timestamptz NOT NULL,
  ends_at        timestamptz NOT NULL,
  CHECK (spent <= budget), CHECK (ends_at > starts_at),
  -- 제출 한 건의 리워드는 기타소득 과세최저한(소득세법 제84조, 지급사유별 건별 5만원) 안에서만 운영한다. LEGAL_TAX.md 1절
  CHECK (base_points + step_bonus <= 50000)
);

-- 제출 한 건 = 기록(record) 하나의 영상 한 편.
CREATE TABLE reward.submission (
  id            uuid PRIMARY KEY,
  campaign_id   text NOT NULL REFERENCES reward.campaign(id),
  user_id       uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  record_id     uuid NOT NULL REFERENCES app_service.record(id) ON DELETE RESTRICT,
  request_id    uuid,                      -- request-service 요청. 서비스 경계라 값만 둔다
  video_sha256  char(64) NOT NULL CHECK (video_sha256 ~ '^[0-9a-f]{64}$'),
  duration_s    numeric(9,3) NOT NULL CHECK (duration_s > 0),   -- request-service media_json에서 서버가 옮겨 적는다
  step_revision int,                       -- 판정에 쓴 단계 버전
  state         text NOT NULL CHECK (state IN ('screened_out','in_review','approved','rejected','revoked','released')),
  points        bigint CHECK (points > 0),
  reason        text,
  submitted_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  decided_by    text, decided_at timestamptz,
  release_after timestamptz, released_at timestamptz,
  CHECK ((state IN ('approved','revoked','released')) = (points IS NOT NULL)),
  CHECK ((state = 'released') = (released_at IS NOT NULL))
);
-- 같은 영상 파일과 같은 기록은 자동 관문에서 떨어진 것을 빼면 한 번만 제출된다(전체 사용자 기준)
CREATE UNIQUE INDEX submission_video_once  ON reward.submission(video_sha256) WHERE state <> 'screened_out';
CREATE UNIQUE INDEX submission_record_once ON reward.submission(record_id)    WHERE state <> 'screened_out';
CREATE INDEX submission_user_time ON reward.submission(user_id, submitted_at);

-- 자동 관문 결과. 거절 사유를 사람에게 설명하는 근거. 행 추가만.
CREATE TABLE reward.check_result (
  submission_id uuid NOT NULL REFERENCES reward.submission(id),
  name   text NOT NULL,
  passed boolean NOT NULL,
  value  text,
  PRIMARY KEY (submission_id, name)
);

-- 추가 리워드(2026-11-09 장효준 지시): 기본 리워드와 별개로, 운영자가 확인한 뒤 주는 보상.
-- 종류는 7일 달성 · 커뮤니티 인기 · 외부 플랫폼(워터마크 콘텐츠) 조회수 세 가지다. 금액과 달성 기준은 아직 정하지 않아서
-- 숫자를 고정하지 않고, 운영자가 지급할 때 금액과 근거를 적는다. 같은 달성(achievement_key)에는 한 번만 준다.
-- 기본 리워드처럼 캠페인 예산에서 빼고, 보류 기간을 거치며, 한 건 5만원(기타소득 과세최저한) 이하다.
CREATE TABLE reward.bonus (
  id              uuid PRIMARY KEY,
  campaign_id     text NOT NULL REFERENCES reward.campaign(id),
  user_id         uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  kind            text NOT NULL CHECK (kind IN ('streak_7d','community_popular','external_views')),
  achievement_key text NOT NULL CHECK (char_length(achievement_key) BETWEEN 1 AND 200),  -- 예: 'week:2026-11-02', 게시물 주소
  record_id       uuid REFERENCES app_service.record(id) ON DELETE RESTRICT,             -- 근거 기록(있으면)
  evidence_url    text CHECK (evidence_url IS NULL OR evidence_url ~ '^https://'),        -- 외부 게시물 주소 등
  evidence_metric bigint CHECK (evidence_metric >= 0),                                    -- 확인한 조회수·연속 일수 등
  evidence_note   text NOT NULL CHECK (char_length(evidence_note) BETWEEN 1 AND 500),     -- 무엇을 보고 확인했는지
  points          bigint NOT NULL CHECK (points > 0 AND points <= 50000),
  state           text NOT NULL CHECK (state IN ('approved','revoked','released')),
  decided_by      text NOT NULL CHECK (decided_by LIKE 'admin:%'),
  decided_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  release_after   timestamptz NOT NULL,
  released_at     timestamptz,
  reason          text,
  UNIQUE (user_id, kind, achievement_key),
  CHECK ((state = 'released') = (released_at IS NOT NULL))
);

CREATE TABLE reward.account (
  user_id   uuid PRIMARY KEY REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  pending   bigint NOT NULL DEFAULT 0 CHECK (pending >= 0),
  available bigint NOT NULL DEFAULT 0 CHECK (available >= 0)
);

CREATE TABLE reward.ledger (
  id            bigserial PRIMARY KEY,
  user_id       uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  bucket        text NOT NULL CHECK (bucket IN ('pending','available')),
  delta         bigint NOT NULL CHECK (delta <> 0),
  kind          text NOT NULL CHECK (kind IN ('accrue','bonus','clawback','release','payout','payout_reverse','adjust')),
  submission_id uuid REFERENCES reward.submission(id),
  bonus_id      uuid REFERENCES reward.bonus(id),
  payout_id     uuid,
  dedupe_key    text NOT NULL,
  created_by    text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (user_id, dedupe_key),
  -- 종류마다 들어갈 칸과 부호가 정해져 있다
  CHECK (CASE kind
    WHEN 'accrue'         THEN bucket = 'pending'   AND delta > 0 AND submission_id IS NOT NULL
    WHEN 'bonus'          THEN bucket = 'pending'   AND delta > 0 AND bonus_id IS NOT NULL AND submission_id IS NULL
    WHEN 'clawback'       THEN bucket = 'pending'   AND delta < 0 AND (submission_id IS NOT NULL) <> (bonus_id IS NOT NULL)
    WHEN 'release'        THEN (submission_id IS NOT NULL) <> (bonus_id IS NOT NULL) AND ((bucket = 'pending' AND delta < 0) OR (bucket = 'available' AND delta > 0))
    WHEN 'payout'         THEN bucket = 'available' AND delta < 0 AND payout_id IS NOT NULL
    WHEN 'payout_reverse' THEN bucket = 'available' AND delta > 0 AND payout_id IS NOT NULL
    WHEN 'adjust'         THEN bucket = 'available' AND created_by LIKE 'admin:%'
  END)
);
CREATE INDEX ledger_user ON reward.ledger(user_id, id);

CREATE FUNCTION reward.ledger_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'reward.ledger is append-only' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER ledger_no_update BEFORE UPDATE OR DELETE ON reward.ledger FOR EACH ROW EXECUTE FUNCTION reward.ledger_append_only();
CREATE TRIGGER check_no_update  BEFORE UPDATE OR DELETE ON reward.check_result FOR EACH ROW EXECUTE FUNCTION reward.ledger_append_only();
CREATE TRIGGER bonus_no_delete  BEFORE DELETE ON reward.bonus FOR EACH ROW EXECUTE FUNCTION reward.ledger_append_only();

-- 출금 수단. 계좌번호·예금주는 서버 키로 암호화한 값만 둔다(publish_link와 같은 방식). 평문 칸은 없다.
-- 포인트는 출금 전용이다. 사용자 사이 이전이나 결제에 쓰는 기능(원장 종류)은 두지 않는다(LEGAL_TAX.md 2절).
CREATE TABLE reward.payout_method (
  user_id     uuid PRIMARY KEY REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  bank_code   text NOT NULL,
  account_enc text NOT NULL,
  holder_enc  text NOT NULL,
  verified_at timestamptz,                 -- 본인 명의 계좌 확인을 마친 시각. 없으면 출금 불가
  adult_verified_at timestamptz,           -- 본인인증으로 만 19세 이상을 확인한 시각. 없으면 출금 불가(LEGAL_TAX.md 3절). 생년월일은 두지 않는다
  updated_at  timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE reward.payout (
  id              uuid PRIMARY KEY,
  user_id         uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE RESTRICT,
  idempotency_key text NOT NULL,
  amount          bigint NOT NULL CHECK (amount > 0),
  tax_withheld    bigint NOT NULL DEFAULT 0 CHECK (tax_withheld >= 0 AND tax_withheld <= amount),  -- 세율·기준 미확인
  net_paid        bigint GENERATED ALWAYS AS (amount - tax_withheld) STORED,
  state           text NOT NULL CHECK (state IN ('requested','approved','sending','paid','failed','cancelled')),
  provider        text, provider_ref text,
  failure_code    text,
  requested_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
  settled_at      timestamptz,
  UNIQUE (user_id, idempotency_key),
  UNIQUE (provider, provider_ref),
  CHECK ((state IN ('paid','failed','cancelled')) = (settled_at IS NOT NULL)),
  CHECK (state <> 'paid' OR provider_ref IS NOT NULL)
);
ALTER TABLE reward.ledger ADD CONSTRAINT ledger_payout_fk FOREIGN KEY (payout_id) REFERENCES reward.payout(id);

-- 지급사 웹훅 원문 보관함. 같은 이벤트는 한 번만 들어온다.
CREATE TABLE reward.provider_event (
  provider    text NOT NULL,
  event_id    text NOT NULL,
  payload     text NOT NULL,
  received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  applied     boolean NOT NULL DEFAULT false,
  PRIMARY KEY (provider, event_id)
);

-- 운영자가 한 일(승인·거절·조정·수동 처리). 누가 왜 했는지.
CREATE TABLE reward.admin_action (
  id        bigserial PRIMARY KEY,
  actor     text NOT NULL CHECK (actor LIKE 'admin:%'),
  action    text NOT NULL,
  target    text NOT NULL,
  reason    text NOT NULL CHECK (char_length(reason) > 0),
  at        timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ---------- 내부 도우미 ----------
CREATE FUNCTION reward._book(p_user uuid, p_bucket text, p_delta bigint, p_kind text, p_sub uuid, p_payout uuid, p_key text, p_by text)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n int;
BEGIN
  INSERT INTO reward.ledger(user_id, bucket, delta, kind, submission_id, payout_id, dedupe_key, created_by)
  VALUES (p_user, p_bucket, p_delta, p_kind, p_sub, p_payout, p_key, p_by) ON CONFLICT (user_id, dedupe_key) DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n = 0 THEN RETURN false; END IF;   -- 이미 기록된 이동: 잔액도 다시 바꾸지 않는다
  IF p_bucket = 'pending' THEN UPDATE reward.account SET pending = pending + p_delta WHERE user_id = p_user;
  ELSE UPDATE reward.account SET available = available + p_delta WHERE user_id = p_user; END IF;
  RETURN true;
END $$;

-- 추가 리워드용: 원장 행에 bonus_id를 단다
CREATE FUNCTION reward._book2(p_user uuid, p_bucket text, p_delta bigint, p_kind text, p_sub uuid, p_bonus uuid, p_key text, p_by text)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n int;
BEGIN
  INSERT INTO reward.ledger(user_id, bucket, delta, kind, submission_id, bonus_id, dedupe_key, created_by)
  VALUES (p_user, p_bucket, p_delta, p_kind, p_sub, p_bonus, p_key, p_by) ON CONFLICT (user_id, dedupe_key) DO NOTHING;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n = 0 THEN RETURN false; END IF;
  IF p_bucket = 'pending' THEN UPDATE reward.account SET pending = pending + p_delta WHERE user_id = p_user;
  ELSE UPDATE reward.account SET available = available + p_delta WHERE user_id = p_user; END IF;
  RETURN true;
END $$;

-- ---------- ① 제출과 자동 관문 ----------
-- 서버가 request-service에서 확인한 sha256·길이를 넘긴다. 동의·단계·상한·중복은 DB의 실제 행으로 판정한다.
CREATE FUNCTION reward.submit(p_id uuid, p_campaign text, p_record uuid, p_request uuid, p_sha char(64), p_duration numeric, p_now timestamptz DEFAULT clock_timestamp())
RETURNS text LANGUAGE plpgsql AS $$
DECLARE c reward.campaign; u uuid; train boolean; rev int; nsteps int; mode text; today int; month int; dup boolean; ok boolean := true;
BEGIN
  IF EXISTS (SELECT 1 FROM reward.submission WHERE id = p_id) THEN RETURN (SELECT state FROM reward.submission WHERE id = p_id); END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = p_campaign;
  IF NOT FOUND THEN RAISE EXCEPTION 'no campaign %', p_campaign; END IF;
  SELECT user_id INTO u FROM app_service.record WHERE id = p_record FOR UPDATE;   -- 같은 기록의 동시 제출 직렬화
  IF NOT FOUND THEN RAISE EXCEPTION 'no record'; END IF;
  PERFORM 1 FROM app_service.app_user WHERE id = u FOR UPDATE;                    -- 같은 사람의 상한 계산 직렬화
  SELECT ce.train INTO train FROM app_service.consent_event ce WHERE ce.record_id = p_record ORDER BY seq DESC LIMIT 1;
  SELECT s.revision, jsonb_array_length(s.steps), s.confirm_mode INTO rev, nsteps, mode
    FROM app_service.step_revision s WHERE s.record_id = p_record ORDER BY revision DESC LIMIT 1;
  SELECT count(*) INTO today FROM reward.submission WHERE user_id = u AND state <> 'screened_out' AND submitted_at >= date_trunc('day', p_now) AND submitted_at < date_trunc('day', p_now) + interval '1 day';
  SELECT count(*) INTO month FROM reward.submission WHERE user_id = u AND state <> 'screened_out' AND submitted_at >= date_trunc('month', p_now) AND submitted_at < date_trunc('month', p_now) + interval '1 month';
  SELECT EXISTS (SELECT 1 FROM reward.submission WHERE (video_sha256 = p_sha OR record_id = p_record) AND state <> 'screened_out') INTO dup;

  INSERT INTO reward.submission(id, campaign_id, user_id, record_id, request_id, video_sha256, duration_s, step_revision, state, submitted_at)
  VALUES (p_id, p_campaign, u, p_record, p_request, p_sha, p_duration, rev, 'screened_out', p_now);
  INSERT INTO reward.check_result VALUES
    (p_id, 'G0_campaign_open', p_now >= c.starts_at AND p_now < c.ends_at, NULL),
    (p_id, 'G1_consent',       coalesce(train, false), coalesce(train::text, 'none')),
    (p_id, 'G2_min_duration',  p_duration >= c.min_duration_s, p_duration::text),
    (p_id, 'G3_first_video',   NOT dup, NULL),
    (p_id, 'G4_steps',         coalesce(nsteps, 0) >= c.min_steps AND mode = 'step', coalesce(nsteps, 0) || ' steps, ' || coalesce(mode, 'none')),
    (p_id, 'G5_caps',          today < c.daily_cap AND month < c.monthly_cap, today || '/' || month);
  SELECT bool_and(passed) INTO ok FROM reward.check_result WHERE submission_id = p_id;
  IF ok THEN UPDATE reward.submission SET state = 'in_review' WHERE id = p_id; RETURN 'in_review'; END IF;
  UPDATE reward.submission SET reason = (SELECT string_agg(name, ',' ORDER BY name) FROM reward.check_result WHERE submission_id = p_id AND NOT passed) WHERE id = p_id;
  RETURN 'screened_out';
END $$;

-- ---------- ② 운영자 결정 ----------
CREATE FUNCTION reward.approve(p_sub uuid, p_admin text, p_now timestamptz DEFAULT clock_timestamp())
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE s reward.submission; c reward.campaign; mode text; pts bigint;
BEGIN
  SELECT * INTO s FROM reward.submission WHERE id = p_sub FOR UPDATE;
  IF s.state IN ('approved','released') THEN RETURN s.points; END IF;           -- 다시 눌러도 한 번
  IF s.state <> 'in_review' THEN RAISE EXCEPTION 'cannot approve %', s.state; END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = s.campaign_id FOR UPDATE;    -- 잠금 순서: campaign → account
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

CREATE FUNCTION reward.reject(p_sub uuid, p_admin text, p_reason text, p_now timestamptz DEFAULT clock_timestamp())
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  UPDATE reward.submission SET state = 'rejected', reason = p_reason, decided_by = p_admin, decided_at = p_now
   WHERE id = p_sub AND state = 'in_review';
  IF NOT FOUND THEN RAISE EXCEPTION 'cannot reject'; END IF;
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'reject', p_sub::text, p_reason);
END $$;

-- 보류 중(승인 뒤 해제 전)에만 회수한다. 예산도 돌려놓는다. 해제 뒤 회수는 하지 않는다(정책 미정: adjust로만).
CREATE FUNCTION reward.revoke(p_sub uuid, p_actor text, p_reason text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE s reward.submission;
BEGIN
  SELECT * INTO s FROM reward.submission WHERE id = p_sub FOR UPDATE;
  IF s.state = 'revoked' THEN RETURN; END IF;
  IF s.state <> 'approved' THEN RAISE EXCEPTION 'cannot revoke %', s.state; END IF;
  UPDATE reward.campaign SET spent = spent - s.points WHERE id = s.campaign_id;
  PERFORM 1 FROM reward.account WHERE user_id = s.user_id FOR UPDATE;
  PERFORM reward._book(s.user_id, 'pending', -s.points, 'clawback', s.id, NULL, 'clawback:' || s.id, p_actor);
  UPDATE reward.submission SET state = 'revoked', reason = p_reason WHERE id = p_sub;
  INSERT INTO reward.admin_action(actor, action, target, reason)
    SELECT p_actor, 'revoke', p_sub::text, p_reason WHERE p_actor LIKE 'admin:%';
END $$;

-- ---------- ②-2 추가 리워드 (운영자 확인 후) ----------
-- 같은 사람·종류·달성 키는 한 번만. 같은 id로 다시 부르면 처음 결과를 돌려준다. 근거 기록은 그 사람 것이어야 한다.
CREATE FUNCTION reward.grant_bonus(p_id uuid, p_campaign text, p_user uuid, p_kind text, p_key text, p_record uuid,
                                   p_url text, p_metric bigint, p_note text, p_points bigint, p_admin text,
                                   p_now timestamptz DEFAULT clock_timestamp())
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE c reward.campaign; prev reward.bonus;
BEGIN
  SELECT * INTO prev FROM reward.bonus WHERE id = p_id;
  IF FOUND THEN RETURN prev.points; END IF;
  IF p_admin NOT LIKE 'admin:%' THEN RAISE EXCEPTION 'operator only' USING ERRCODE = 'insufficient_privilege'; END IF;
  IF p_points IS NULL OR p_points <= 0 OR p_points > 50000 THEN RAISE EXCEPTION 'bonus points out of range' USING ERRCODE = 'check_violation'; END IF;
  IF p_record IS NOT NULL AND NOT EXISTS (SELECT 1 FROM app_service.record WHERE id = p_record AND user_id = p_user) THEN
    RAISE EXCEPTION 'record not owned' USING ERRCODE = 'check_violation';
  END IF;
  IF EXISTS (SELECT 1 FROM reward.bonus WHERE user_id = p_user AND kind = p_kind AND achievement_key = p_key) THEN
    RAISE EXCEPTION 'bonus already granted' USING ERRCODE = 'unique_violation';
  END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = p_campaign FOR UPDATE;   -- 잠금 순서: campaign → account
  IF NOT FOUND THEN RAISE EXCEPTION 'no campaign %', p_campaign; END IF;
  IF c.spent + p_points > c.budget THEN RAISE EXCEPTION 'budget exhausted' USING ERRCODE = 'check_violation'; END IF;
  UPDATE reward.campaign SET spent = spent + p_points WHERE id = c.id;
  INSERT INTO reward.bonus(id, campaign_id, user_id, kind, achievement_key, record_id, evidence_url, evidence_metric, evidence_note,
                           points, state, decided_by, decided_at, release_after)
  VALUES (p_id, c.id, p_user, p_kind, p_key, p_record, p_url, p_metric, p_note, p_points, 'approved', p_admin, p_now,
          p_now + make_interval(days => c.hold_days));
  INSERT INTO reward.account(user_id) VALUES (p_user) ON CONFLICT DO NOTHING;
  PERFORM 1 FROM reward.account WHERE user_id = p_user FOR UPDATE;
  PERFORM reward._book2(p_user, 'pending', p_points, 'bonus', NULL, p_id, 'bonus:' || p_id, p_admin);
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'bonus', p_id::text, p_kind || ' ' || p_key || ': ' || p_note);
  RETURN p_points;
END $$;

-- 보류 중에만 회수한다(해제 뒤는 조정으로만). 예산도 돌려놓는다.
CREATE FUNCTION reward.revoke_bonus(p_id uuid, p_admin text, p_reason text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE b reward.bonus;
BEGIN
  SELECT * INTO b FROM reward.bonus WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no bonus'; END IF;
  IF b.state = 'revoked' THEN RETURN; END IF;
  IF b.state <> 'approved' THEN RAISE EXCEPTION 'cannot revoke %', b.state; END IF;
  UPDATE reward.campaign SET spent = spent - b.points WHERE id = b.campaign_id;
  PERFORM 1 FROM reward.account WHERE user_id = b.user_id FOR UPDATE;
  PERFORM reward._book2(b.user_id, 'pending', -b.points, 'clawback', NULL, b.id, 'bonus-clawback:' || b.id, p_admin);
  UPDATE reward.bonus SET state = 'revoked', reason = p_reason WHERE id = p_id;
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'revoke_bonus', p_id::text, p_reason);
END $$;

-- ---------- ③ 보류 해제 (매일 도는 작업) ----------
-- 해제 시점에도 학습 동의를 다시 본다. 철회됐으면 해제 대신 회수한다.
CREATE FUNCTION reward.release_due(p_now timestamptz DEFAULT clock_timestamp())
RETURNS TABLE(released int, revoked int) LANGUAGE plpgsql AS $$
DECLARE s reward.submission; b reward.bonus; train boolean; r int := 0; v int := 0;
BEGIN
  FOR s IN SELECT * FROM reward.submission WHERE state = 'approved' AND release_after <= p_now ORDER BY id FOR UPDATE SKIP LOCKED LOOP
    SELECT ce.train INTO train FROM app_service.consent_event ce WHERE ce.record_id = s.record_id ORDER BY seq DESC LIMIT 1;
    IF NOT coalesce(train, false) THEN
      PERFORM reward.revoke(s.id, 'system', 'consent withdrawn before release'); v := v + 1; CONTINUE;
    END IF;
    PERFORM 1 FROM reward.account WHERE user_id = s.user_id FOR UPDATE;
    PERFORM reward._book(s.user_id, 'pending',  -s.points, 'release', s.id, NULL, 'release-out:' || s.id, 'system');
    PERFORM reward._book(s.user_id, 'available', s.points, 'release', s.id, NULL, 'release-in:'  || s.id, 'system');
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

-- ---------- ④ 출금 ----------
-- 같은 멱등키는 같은 출금 하나. 잔액 차감과 출금 행이 한 트랜잭션.
CREATE FUNCTION reward.request_payout(p_id uuid, p_user uuid, p_key text, p_amount bigint, p_min bigint DEFAULT 5000)
RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE existing uuid; bal bigint; verified timestamptz; adult timestamptz;
BEGIN
  SELECT id INTO existing FROM reward.payout WHERE user_id = p_user AND idempotency_key = p_key;
  IF FOUND THEN RETURN existing; END IF;
  IF p_amount < p_min THEN RAISE EXCEPTION 'below minimum %', p_min USING ERRCODE = 'check_violation'; END IF;
  SELECT verified_at, adult_verified_at INTO verified, adult FROM reward.payout_method WHERE user_id = p_user;
  IF verified IS NULL THEN RAISE EXCEPTION 'no verified payout method' USING ERRCODE = 'check_violation'; END IF;
  IF adult IS NULL THEN RAISE EXCEPTION 'adult verification required' USING ERRCODE = 'check_violation'; END IF;
  SELECT available INTO bal FROM reward.account WHERE user_id = p_user FOR UPDATE;
  SELECT id INTO existing FROM reward.payout WHERE user_id = p_user AND idempotency_key = p_key;   -- 잠근 뒤 다시 확인
  IF FOUND THEN RETURN existing; END IF;
  IF coalesce(bal, 0) < p_amount THEN RAISE EXCEPTION 'insufficient points' USING ERRCODE = 'check_violation'; END IF;
  INSERT INTO reward.payout(id, user_id, idempotency_key, amount, state) VALUES (p_id, p_user, p_key, p_amount, 'requested');
  PERFORM reward._book(p_user, 'available', -p_amount, 'payout', NULL, p_id, 'payout:' || p_id, 'user');
  RETURN p_id;
END $$;

-- 상태 전이표. 실패·취소면 같은 트랜잭션에서 포인트를 돌려준다.
CREATE FUNCTION reward.set_payout_state(p_id uuid, p_to text, p_provider text DEFAULT NULL, p_ref text DEFAULT NULL, p_failure text DEFAULT NULL, p_now timestamptz DEFAULT clock_timestamp())
RETURNS text LANGUAGE plpgsql AS $$
DECLARE p reward.payout;
BEGIN
  SELECT * INTO p FROM reward.payout WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no payout'; END IF;
  IF p.state = p_to THEN RETURN p.state; END IF;                                  -- 같은 결과가 두 번 와도 한 번
  IF NOT ((p.state, p_to) IN (('requested','approved'),('requested','cancelled'),('approved','sending'),('approved','cancelled'),
                              ('sending','paid'),('sending','failed'))) THEN
    RAISE EXCEPTION 'illegal payout transition % -> %', p.state, p_to USING ERRCODE = 'check_violation';
  END IF;
  UPDATE reward.payout SET state = p_to,
         provider = coalesce(p_provider, provider), provider_ref = coalesce(p_ref, provider_ref), failure_code = p_failure,
         settled_at = CASE WHEN p_to IN ('paid','failed','cancelled') THEN p_now END
   WHERE id = p_id;
  IF p_to IN ('failed','cancelled') THEN
    PERFORM 1 FROM reward.account WHERE user_id = p.user_id FOR UPDATE;
    PERFORM reward._book(p.user_id, 'available', p.amount, 'payout_reverse', NULL, p_id, 'payout-reverse:' || p_id, 'system');
  END IF;
  RETURN p_to;
END $$;

-- 운영자 조정(해제 뒤 정정 등). 사유 필수, 잔액은 음수가 될 수 없다.
CREATE FUNCTION reward.adjust(p_user uuid, p_admin text, p_delta bigint, p_key text, p_reason text)
RETURNS boolean LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO reward.account(user_id) VALUES (p_user) ON CONFLICT DO NOTHING;
  PERFORM 1 FROM reward.account WHERE user_id = p_user FOR UPDATE;
  INSERT INTO reward.admin_action(actor, action, target, reason) VALUES (p_admin, 'adjust', p_user::text, p_reason);
  RETURN reward._book(p_user, 'available', p_delta, 'adjust', NULL, NULL, 'adjust:' || p_key, p_admin);
END $$;

-- ---------- ⑤ 대사 ----------
-- 비어 있어야 정상. 잔액 캐시와 원장 합계, 캠페인 사용액과 적립 합계가 어긋난 곳만 나온다.
CREATE VIEW reward.reconcile AS
  SELECT 'account' AS what, a.user_id::text AS id, a.pending AS cached_pending, a.available AS cached_available,
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0) AS ledger_pending,
         coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'available'), 0) AS ledger_available
    FROM reward.account a LEFT JOIN reward.ledger l ON l.user_id = a.user_id
   GROUP BY a.user_id, a.pending, a.available
  HAVING a.pending <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'pending'), 0)
      OR a.available <> coalesce(sum(l.delta) FILTER (WHERE l.bucket = 'available'), 0)
  UNION ALL
  SELECT 'campaign', c.id, c.spent, NULL, x.used, NULL
    FROM reward.campaign c
    CROSS JOIN LATERAL (SELECT
        coalesce((SELECT sum(points) FROM reward.submission s WHERE s.campaign_id = c.id AND s.state IN ('approved','released')), 0)
      + coalesce((SELECT sum(points) FROM reward.bonus b WHERE b.campaign_id = c.id AND b.state IN ('approved','released')), 0) AS used) x
   WHERE c.spent <> x.used;
