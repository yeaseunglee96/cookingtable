-- 기존 캠페인은 기존 학습 동의 기준으로 유지한다. 모집 기준은 개인 동의 확인 기록이 아니다.
ALTER TABLE reward.campaign ADD COLUMN consent_basis text NOT NULL DEFAULT 'legacy_train'
  CHECK (consent_basis IN ('legacy_train','recruitment_only'));
CREATE FUNCTION reward.campaign_basis_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.consent_basis IS DISTINCT FROM OLD.consent_basis THEN
    RAISE EXCEPTION 'campaign consent basis is immutable' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER campaign_basis_immutable BEFORE UPDATE OF consent_basis ON reward.campaign
  FOR EACH ROW EXECUTE FUNCTION reward.campaign_basis_immutable();

-- V21의 잠금, 중복, 금액 처리 순서를 보존하고 G1과 해제 시 기준만 분리한다.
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
    (p_id, CASE WHEN c.consent_basis = 'recruitment_only' THEN 'G1_recruitment_basis' ELSE 'G1_consent' END,
     CASE WHEN c.consent_basis = 'recruitment_only' THEN true ELSE coalesce(train, false) END,
     CASE WHEN c.consent_basis = 'recruitment_only' THEN 'recruitment_policy; individual_confirmation_unknown' ELSE coalesce(train::text, 'none') END),
    (p_id, 'G2_min_duration',  p_duration >= c.min_duration_s, p_duration::text),
    (p_id, 'G3_first_video',   NOT dup, NULL),
    (p_id, 'G4_steps',         coalesce(nsteps, 0) >= c.min_steps AND mode = 'step', coalesce(nsteps, 0) || ' steps, ' || coalesce(mode, 'none')),
    (p_id, 'G5_caps',          today < c.daily_cap AND month < c.monthly_cap, today || '/' || month);
  SELECT bool_and(passed) INTO ok FROM reward.check_result WHERE submission_id = p_id;
  IF ok THEN UPDATE reward.submission SET state = 'in_review' WHERE id = p_id; RETURN 'in_review'; END IF;
  UPDATE reward.submission SET reason = (SELECT string_agg(name, ',' ORDER BY name) FROM reward.check_result WHERE submission_id = p_id AND NOT passed) WHERE id = p_id;
  RETURN 'screened_out';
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
    IF (SELECT consent_basis FROM reward.campaign WHERE id = s.campaign_id) = 'legacy_train' AND NOT coalesce(train, false) THEN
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
