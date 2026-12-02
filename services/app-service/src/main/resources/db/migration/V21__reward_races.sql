-- S15P31E109-560: 리워드 장부를 동시 요청으로 시험해 찾은 경합 세 가지를 고친다. 표는 바꾸지 않고 함수 본문만 바꾼다.
-- V11(484)·V17(558)은 이미 운영 서버에 적용됐으므로 바꾸지 않는다. V18은 계정 삭제(542), V20은 영상 전달(562)이 쓴다(V19는 비워 둠).
--
-- 1) release_due와 approve의 교착: 매일 도는 해제가 잔액 행을 잡은 채 캠페인을 기다리고, 승인은 캠페인을 잡은 채 같은 사람의
--    잔액을 기다렸다. 무작위 동시 실행 15회에 4번 교착(40P01). 해제가 캠페인을 먼저 잠그게 한다.
-- 2) grant_bonus를 같은 id로 동시에 두 번 부르면 나중 쪽이 처음 결과 대신 고유 제약 오류나 'bonus already granted'를 받았다.
-- 3) submit을 같은 id로 동시에 두 번 부르면 나중 쪽이 처음 결과 대신 고유 제약 오류를 받았다(지금 API는 매번 새 id라 실제로는 안 생김).
-- 어느 경우도 돈이 잘못 움직이지는 않았다(DB가 거절하고 되돌림). 시험: RewardConcurrencyTest.

CREATE OR REPLACE FUNCTION reward.submit(p_id uuid, p_campaign text, p_record uuid, p_request uuid, p_sha char(64), p_duration numeric, p_now timestamptz DEFAULT clock_timestamp())
RETURNS text LANGUAGE plpgsql AS $$
DECLARE c reward.campaign; u uuid; train boolean; rev int; nsteps int; mode text; today int; month int; dup boolean; ok boolean := true;
BEGIN
  IF EXISTS (SELECT 1 FROM reward.submission WHERE id = p_id) THEN RETURN (SELECT state FROM reward.submission WHERE id = p_id); END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = p_campaign;
  IF NOT FOUND THEN RAISE EXCEPTION 'no campaign %', p_campaign; END IF;
  SELECT user_id INTO u FROM app_service.record WHERE id = p_record FOR UPDATE;   -- 같은 기록의 동시 제출 직렬화
  IF NOT FOUND THEN RAISE EXCEPTION 'no record'; END IF;
  PERFORM 1 FROM app_service.app_user WHERE id = u FOR UPDATE;                    -- 같은 사람의 상한 계산 직렬화
  -- 560: 같은 id가 동시에 두 번 오면 둘 다 맨 위 확인을 지나 기록 잠금에서 기다린다. 잠근 뒤 다시 보아 처음 결과를 돌려준다.
  IF EXISTS (SELECT 1 FROM reward.submission WHERE id = p_id) THEN RETURN (SELECT state FROM reward.submission WHERE id = p_id); END IF;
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
  IF p_record IS NOT NULL AND NOT EXISTS (SELECT 1 FROM app_service.record WHERE id = p_record AND user_id = p_user) THEN
    RAISE EXCEPTION 'record not owned' USING ERRCODE = 'check_violation';
  END IF;
  IF EXISTS (SELECT 1 FROM reward.bonus WHERE user_id = p_user AND kind = p_kind AND achievement_key = p_key) THEN
    -- 560: 맨 위 id 확인과 이 확인 사이에 같은 id의 앞 요청이 커밋될 수 있다. 같은 id면 거절 대신 처음 결과를 돌려준다.
    SELECT * INTO prev FROM reward.bonus WHERE id = p_id;
    IF FOUND THEN RETURN prev.points; END IF;
    RAISE EXCEPTION 'bonus already granted' USING ERRCODE = 'unique_violation';
  END IF;
  SELECT * INTO c FROM reward.campaign WHERE id = p_campaign FOR UPDATE;   -- 잠금 순서: campaign → account
  IF NOT FOUND THEN RAISE EXCEPTION 'no campaign %', p_campaign; END IF;
  IF c.spent + p_points > c.budget THEN RAISE EXCEPTION 'budget exhausted' USING ERRCODE = 'check_violation'; END IF;
  -- 560: 같은 id나 같은 달성이 동시에 두 번 오면 둘 다 위 확인을 지나고, 나중 쪽은 여기서 고유 제약에 걸린다.
  -- 그때 사용액 증가까지 함께 되돌리고, 같은 id면 처음 결과를, 다른 id면 평소와 같은 거절 문구를 낸다.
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

CREATE OR REPLACE FUNCTION reward.release_due(p_now timestamptz DEFAULT clock_timestamp())
RETURNS TABLE(released int, revoked int) LANGUAGE plpgsql AS $$
DECLARE s reward.submission; b reward.bonus; train boolean; r int := 0; v int := 0;
BEGIN
  -- 560: 동의가 철회된 건을 회수하면 캠페인 행을 잠근다. 그 전에 앞에서 해제한 사람들의 잔액 행을 잡고 있으면,
  -- 같은 순간 캠페인을 잡고 잔액을 기다리는 운영자 승인과 서로 기다려 교착이 났다(시험으로 재현).
  -- 해제할 건이 걸린 캠페인을 먼저 잠가 승인과 같은 순서(campaign → account)로 맞춘다.
  PERFORM 1 FROM reward.campaign
   WHERE id IN (SELECT campaign_id FROM reward.submission WHERE state = 'approved' AND release_after <= p_now)
   ORDER BY id FOR UPDATE;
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
