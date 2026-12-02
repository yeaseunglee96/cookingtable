-- S15P31E109-530: 학습용 내보내기 기록과 학습 직전 동의 재확인. 설계안 S15P31E109-523(db/prototypes/export_consent_v1)을 옮긴다.
-- 장효준 2026-11-09 결정: 학습 동의를 철회하면 원본은 보존하되, 이미 내보낸 사본을 포함해 향후 학습 대상·목록·입력에서 뺀다(exclude).
-- 계정 삭제·데이터 삭제 요청은 각각의 삭제 절차로 다룬다.
-- 원칙
--  1. 내보낼 때 무엇을(기록 id), 어떤 동의 버전(consent_event.seq)으로, 어디에(사본 위치) 보냈는지 남긴다.
--  2. 내보내기는 기록 행을 FOR SHARE로 먼저 잡고 다음 문장에서 읽는다. 동의 변경(AppApi.consent)과 단계 저장은 같은 행을
--     FOR UPDATE로 잡으므로 차례로만 일어난다(한 문장에서 잡고 읽으면 기다리는 동안 들어온 철회를 못 본다. 523 실측).
--  3. 학습을 시작하기 직전에 묶음 전체를 다시 확인하고 그 결과를 남긴다.
--  4. 탈퇴했지만 리워드 근거로 남은 기록(app_user.owner_id = 'deleted:…', V11 가명 처리)도 학습에서 뺀다.
-- 기존 V1~V13은 바꾸지 않는다.

CREATE TABLE app_service.export_policy (
  id             boolean PRIMARY KEY DEFAULT true CHECK (id),          -- 한 줄만
  on_withdrawal  text NOT NULL CHECK (on_withdrawal IN ('exclude', 'delete')),
  decided_by     text NOT NULL CHECK (char_length(decided_by) BETWEEN 1 AND 80),
  decided_at     timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO app_service.export_policy(on_withdrawal, decided_by, decided_at)
VALUES ('exclude', '장효준 결정 2026-11-09 (S15P31E109-523·530)', '2026-11-09T17:27:00+09:00');

CREATE TABLE app_service.export_batch (
  id               uuid PRIMARY KEY,
  kind             text NOT NULL CHECK (kind IN ('candidate_csv', 'rating_export')),
  purpose          text NOT NULL CHECK (char_length(purpose) BETWEEN 1 AND 80),
  destination      text NOT NULL CHECK (char_length(destination) BETWEEN 1 AND 300),   -- 사본 위치(경로·버킷). 비밀 값은 넣지 않는다
  exported_by      text NOT NULL CHECK (char_length(exported_by) <= 80),
  state            text NOT NULL DEFAULT 'writing' CHECK (state IN ('writing', 'complete', 'failed')),
  exported_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  item_count       int NOT NULL DEFAULT 0 CHECK (item_count >= 0),
  manifest_sha256  char(64) CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$')
);

-- record_id는 값만 둔다(외래 키 없음): 계정 삭제로 기록이 없어져도 사본을 찾기 위해서다.
CREATE TABLE app_service.export_item (
  batch_id     uuid NOT NULL REFERENCES app_service.export_batch(id),
  record_id    uuid NOT NULL,
  item_ref     text NOT NULL CHECK (char_length(item_ref) BETWEEN 1 AND 120),   -- 사본 안의 이름(<record_id>.csv, 평가 id)
  consent_seq  int NOT NULL CHECK (consent_seq > 0),
  copy_state   text NOT NULL DEFAULT 'present' CHECK (copy_state IN ('present', 'excluded', 'deleted')),
  state_by     text CHECK (char_length(state_by) <= 80),
  state_at     timestamptz,
  PRIMARY KEY (batch_id, item_ref)
);
CREATE INDEX export_item_record ON app_service.export_item(record_id);

CREATE FUNCTION app_service.export_item_forward() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.batch_id <> OLD.batch_id OR NEW.record_id <> OLD.record_id OR NEW.item_ref <> OLD.item_ref OR NEW.consent_seq <> OLD.consent_seq THEN
    RAISE EXCEPTION 'export_item identity is fixed' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT ((OLD.copy_state = NEW.copy_state)
       OR (OLD.copy_state = 'present' AND NEW.copy_state IN ('excluded', 'deleted'))
       OR (OLD.copy_state = 'excluded' AND NEW.copy_state = 'deleted')) THEN
    RAISE EXCEPTION 'copy_state cannot go back (% -> %)', OLD.copy_state, NEW.copy_state USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER export_item_forward BEFORE UPDATE ON app_service.export_item FOR EACH ROW EXECUTE FUNCTION app_service.export_item_forward();

CREATE TABLE app_service.export_check (
  id              bigserial PRIMARY KEY,
  batch_id        uuid NOT NULL REFERENCES app_service.export_batch(id),
  purpose         text NOT NULL CHECK (char_length(purpose) BETWEEN 1 AND 80),
  checked_by      text NOT NULL CHECK (char_length(checked_by) <= 80),
  checked_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  allowed_count   int NOT NULL,
  excluded_count  int NOT NULL
);

-- 지금 이 항목을 학습에 써도 되는가: record_deleted(기록 없음) / account_deleted(탈퇴해 가명 처리된 사람) / consent_off / allowed
CREATE VIEW app_service.export_item_status AS
SELECT i.batch_id, i.record_id, i.item_ref, i.consent_seq, i.copy_state,
       CASE WHEN r.id IS NULL THEN 'record_deleted'
            WHEN u.owner_id LIKE 'deleted:%' THEN 'account_deleted'
            WHEN NOT coalesce(c.train, false) THEN 'consent_off'
            ELSE 'allowed' END AS now_state,
       c.seq AS latest_consent_seq
  FROM app_service.export_item i
  LEFT JOIN app_service.record r ON r.id = i.record_id
  LEFT JOIN app_service.app_user u ON u.id = r.user_id
  LEFT JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = i.record_id ORDER BY e.seq DESC LIMIT 1) c ON true;

-- 운영자가 처리할 사본. 정책이 exclude면 excluded까지, delete면 deleted까지 요구한다(정책 행이 없으면 delete).
CREATE VIEW app_service.export_action_needed AS
SELECT s.batch_id, b.kind, b.destination, s.item_ref, s.record_id, s.now_state, s.copy_state,
       coalesce(p.on_withdrawal, 'delete') AS required
  FROM app_service.export_item_status s
  JOIN app_service.export_batch b ON b.id = s.batch_id
  LEFT JOIN app_service.export_policy p ON true
 WHERE s.now_state <> 'allowed'
   AND (s.copy_state = 'present' OR (coalesce(p.on_withdrawal, 'delete') = 'delete' AND s.copy_state = 'excluded'));

-- 지금 내보내도 되는 기록: 최신 동의가 켜져 있고 탈퇴(가명 처리)하지 않은 사람의 기록
CREATE VIEW app_service.trainable_record AS
SELECT r.id AS record_id, c.seq AS consent_seq
  FROM app_service.record r
  JOIN app_service.app_user u ON u.id = r.user_id AND u.owner_id NOT LIKE 'deleted:%'
  JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = r.id ORDER BY e.seq DESC LIMIT 1) c ON c.train;

-- 후보 CSV 내보내기 시작: 기록 행을 먼저 잡고(진행 중인 동의 변경·단계 저장이 끝날 때까지 기다림), 다음 문장에서
-- 단계 버전이 있는 학습 가능 기록을 항목으로 남긴다. 호출한 트랜잭션이 끝날 때까지 동의와 단계는 바뀌지 않는다.
CREATE FUNCTION app_service.begin_candidate_export(p_batch uuid, p_purpose text, p_destination text, p_by text)
RETURNS TABLE (record_id uuid, item_ref text, consent_seq int) LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM app_service.record FOR SHARE;
  INSERT INTO app_service.export_batch(id, kind, purpose, destination, exported_by) VALUES (p_batch, 'candidate_csv', p_purpose, p_destination, p_by);
  INSERT INTO app_service.export_item(batch_id, record_id, item_ref, consent_seq)
  SELECT p_batch, t.record_id, t.record_id || '.csv', t.consent_seq
    FROM app_service.trainable_record t
   WHERE EXISTS (SELECT 1 FROM app_service.step_revision s WHERE s.record_id = t.record_id);
  UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = p_batch) WHERE id = p_batch;
  RETURN QUERY SELECT i.record_id, i.item_ref, i.consent_seq FROM app_service.export_item i WHERE i.batch_id = p_batch ORDER BY i.item_ref;
END $$;

-- 평가 내보내기 시작: 같은 방식으로 잡은 뒤, rating_export 뷰(지금 동의가 켜진 기록의 평가)에서 탈퇴하지 않은 사람의 평가를 항목으로 남긴다.
CREATE FUNCTION app_service.begin_rating_export(p_batch uuid, p_purpose text, p_destination text, p_by text, p_since timestamptz, p_limit int)
RETURNS TABLE (rating_id uuid) LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM app_service.record FOR SHARE;
  INSERT INTO app_service.export_batch(id, kind, purpose, destination, exported_by) VALUES (p_batch, 'rating_export', p_purpose, p_destination, p_by);
  INSERT INTO app_service.export_item(batch_id, record_id, item_ref, consent_seq)
  SELECT p_batch, x.record_id, x.rating_id::text, t.consent_seq
    FROM (SELECT v.rating_id, v.record_id, v.rated_at FROM app_service.rating_export v
           WHERE v.rated_at >= coalesce(p_since, '-infinity'::timestamptz) ORDER BY v.rated_at, v.rating_id LIMIT p_limit) x
    JOIN app_service.trainable_record t ON t.record_id = x.record_id;
  UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = p_batch) WHERE id = p_batch;
  RETURN QUERY SELECT i.item_ref::uuid FROM app_service.export_item i WHERE i.batch_id = p_batch;
END $$;

CREATE FUNCTION app_service.finish_export(p_batch uuid, p_ok boolean, p_manifest_sha256 text) RETURNS text LANGUAGE sql AS $$
  UPDATE app_service.export_batch SET state = CASE WHEN p_ok THEN 'complete' ELSE 'failed' END, manifest_sha256 = p_manifest_sha256
   WHERE id = p_batch AND state = 'writing' RETURNING state $$;

-- 학습 직전 확인: 사본이 present이고 지금도 학습 가능한 항목만 use. 허용·제외 수를 남긴다. 완료되지 않은 묶음은 거절.
CREATE FUNCTION app_service.training_check(p_batch uuid, p_purpose text, p_by text)
RETURNS TABLE (item_ref text, record_id uuid, decision text, reason text) LANGUAGE plpgsql AS $$
DECLARE a int; x int;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_service.export_batch WHERE id = p_batch AND state = 'complete') THEN
    RAISE EXCEPTION 'batch_not_complete' USING ERRCODE = 'check_violation';
  END IF;
  SELECT count(*) FILTER (WHERE s.now_state = 'allowed' AND s.copy_state = 'present'),
         count(*) FILTER (WHERE NOT (s.now_state = 'allowed' AND s.copy_state = 'present'))
    INTO a, x FROM app_service.export_item_status s WHERE s.batch_id = p_batch;
  INSERT INTO app_service.export_check(batch_id, purpose, checked_by, allowed_count, excluded_count) VALUES (p_batch, p_purpose, p_by, a, x);
  RETURN QUERY
  SELECT s.item_ref, s.record_id,
         CASE WHEN s.now_state = 'allowed' AND s.copy_state = 'present' THEN 'use' ELSE 'skip' END,
         CASE WHEN s.copy_state <> 'present' THEN 'copy_' || s.copy_state ELSE s.now_state END
    FROM app_service.export_item_status s WHERE s.batch_id = p_batch ORDER BY s.item_ref;
END $$;

CREATE FUNCTION app_service.mark_copy(p_batch uuid, p_item text, p_state text, p_by text) RETURNS text LANGUAGE sql AS $$
  UPDATE app_service.export_item SET copy_state = p_state, state_by = p_by, state_at = clock_timestamp()
   WHERE batch_id = p_batch AND item_ref = p_item RETURNING copy_state $$;
