-- S15P31E109-558: 출금을 보내는 쪽의 구멍 두 개를 막는다. 리워드(S15P31E109-484)의 V11은 이미 적용됐으므로 바꾸지 않고 여기서 더한다.
--
-- 1) approved → sending 을 "내가 바꾼 한 건"만 알 수 있게 한다.
--    set_payout_state 는 이미 sending 인 출금에 sending 을 또 요청해도 "같은 결과가 두 번 와도 한 번"이라며 오류 없이 돌려준다.
--    그래서 1분마다 도는 보내기 작업과 운영자의 "지금 보내기"가 같은 출금을 동시에 집으면 둘 다 선점에 성공한 줄 알고 지급사에 두 번 보냈다.
--    claim_payout 은 UPDATE ... WHERE state = 'approved' 한 문장이라 행을 실제로 바꾼 쪽에만 true 를 돌려준다.
-- 2) sending 에 머문 출금(보내다 서버가 멈췄거나 지급사가 오류를 낸 경우)을 다시 물어볼 수 있게 시각을 남긴다.
--    출금 번호가 지급사의 멱등키이므로 같은 번호로 다시 물어봐도 두 번 나가지 않는다. reclaim_payout 이 "다시 물어볼 권리"를 한 쪽에만 준다.
--    기존 sending 행(시각 없음)은 requested_at 으로 따져 바로 다시 물어볼 수 있다.
-- 기존 V1~V16은 바꾸지 않는다. 열 두 개는 비어 있어도 되고, 기능은 app.reward.enabled=true 전에는 쓰이지 않는다.
ALTER TABLE reward.payout
  ADD COLUMN sending_at  timestamptz,    -- sending 이 된 시각(처음 한 번만 적고 바꾸지 않는다). 운영자 대사에서 오래 걸린 출금을 찾는 기준
  ADD COLUMN last_try_at timestamptz;    -- 지급사에 마지막으로 물어본 시각. 다시 물어볼 때마다 갱신해 다음 재시도 간격을 잰다

-- approved → sending. 이 UPDATE 가 행을 바꾼 한 건만 true: 같은 출금을 동시에 집은 다른 쪽은 false 를 받고 보내지 않는다.
CREATE FUNCTION reward.claim_payout(p_id uuid, p_provider text, p_now timestamptz DEFAULT clock_timestamp())
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n int;
BEGIN
  UPDATE reward.payout SET state = 'sending', provider = coalesce(p_provider, provider), sending_at = p_now, last_try_at = p_now
   WHERE id = p_id AND state = 'approved';
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;

-- sending 인 출금을 다시 물어볼 권리. 처음 보낸 지급사와 같고, 마지막으로 물어본 지 p_after 가 지났을 때만 한 쪽이 얻는다.
-- 얻은 쪽만 지급사에 같은 출금 번호로 다시 묻는다(지급사가 바뀐 출금은 새 지급사에 처음 보내는 셈이라 건드리지 않는다).
CREATE FUNCTION reward.reclaim_payout(p_id uuid, p_provider text, p_after interval, p_now timestamptz DEFAULT clock_timestamp())
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE n int;
BEGIN
  UPDATE reward.payout SET last_try_at = p_now
   WHERE id = p_id AND state = 'sending' AND provider = p_provider
     AND coalesce(last_try_at, sending_at, requested_at) <= p_now - p_after;
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n = 1;
END $$;
