-- 학습용 내보내기 기록과 학습 직전 동의 재확인 설계안 v1 (S15P31E109-523). 운영 마이그레이션이 아니다.
-- 장효준 2026-11-09 검토(높음): 후보 CSV 내보내기(CandidateExport)는 내보내는 순간의 최신 동의만 보고,
-- 이미 내보낸 사본이나 학습 시작 직전의 동의는 통제하지 않는다. 평가 내보내기(Draft !410)도 같다.
--
-- 실제로 옮길 때는 앱 DB(app_service)에 다음 Flyway 번호로 넣는다.
--
-- 원칙
--  1. 내보낼 때 무엇을(기록 id), 어떤 동의 버전(consent_event.seq)으로, 어디에(사본 위치) 보냈는지 남긴다.
--  2. 내보내는 트랜잭션은 기록 행을 FOR SHARE로 잡는다. 동의 변경(AppApi.consent)은 같은 행을 FOR UPDATE로 잡으므로
--     둘은 차례로만 일어난다. 철회가 먼저면 내보내지 않고, 내보내기가 먼저면 철회가 "처리할 사본" 목록에 바로 뜬다.
--  3. 학습을 시작하기 직전에 묶음 전체를 다시 확인하고, 그 결과(허용·제외 수)를 남긴다.
--  4. 철회된 사본을 "학습에서 제외"만 할지 "삭제"까지 할지는 정책(export_policy)으로 둔다. 아직 정하지 않았다.
--  5. 계정 삭제(S15P31E109-522)로 기록 행이 없어져도 내보내기 기록은 기록 id 값만 들고 있어 사본을 찾을 수 있다.

CREATE TABLE app_service.export_policy (
  id             boolean PRIMARY KEY DEFAULT true CHECK (id),          -- 한 줄만
  on_withdrawal  text NOT NULL CHECK (on_withdrawal IN ('exclude', 'delete')),
  decided_by     text NOT NULL CHECK (char_length(decided_by) <= 80),   -- 결정 근거(사람·회의·문서). 비어 있으면 안 된다
  decided_at     timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE app_service.export_batch (
  id               uuid PRIMARY KEY,
  kind             text NOT NULL CHECK (kind IN ('candidate_csv', 'rating_export')),
  purpose          text NOT NULL CHECK (char_length(purpose) BETWEEN 1 AND 80),       -- 예: review_candidates, model_improvement
  destination      text NOT NULL CHECK (char_length(destination) BETWEEN 1 AND 300),   -- 사본 위치(경로·버킷 이름). 비밀 값은 넣지 않는다
  exported_by      text NOT NULL CHECK (char_length(exported_by) <= 80),               -- 운영자(관리자 토큰의 sub)
  state            text NOT NULL DEFAULT 'writing' CHECK (state IN ('writing', 'complete', 'failed')),
  exported_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  item_count       int NOT NULL DEFAULT 0 CHECK (item_count >= 0),
  manifest_sha256  char(64) CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$')
);

-- 내보낸 항목. record_id는 값만 둔다(외래 키 없음): 계정 삭제로 기록이 없어져도 사본을 찾기 위해서다.
CREATE TABLE app_service.export_item (
  batch_id     uuid NOT NULL REFERENCES app_service.export_batch(id),
  record_id    uuid NOT NULL,
  item_ref     text NOT NULL CHECK (char_length(item_ref) BETWEEN 1 AND 120),   -- 사본 안의 이름(<record_id>.csv, 평가 id)
  consent_seq  int NOT NULL CHECK (consent_seq > 0),                            -- 내보낼 때의 동의 버전
  copy_state   text NOT NULL DEFAULT 'present' CHECK (copy_state IN ('present', 'excluded', 'deleted')),
  state_by     text CHECK (char_length(state_by) <= 80),
  state_at     timestamptz,
  PRIMARY KEY (batch_id, item_ref)
);
CREATE INDEX export_item_record ON app_service.export_item(record_id);

-- 사본 상태는 앞으로만 간다: present → excluded → deleted, present → deleted. 되돌리지 않는다.
CREATE FUNCTION app_service.export_item_forward() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.batch_id <> OLD.batch_id OR NEW.record_id <> OLD.record_id OR NEW.item_ref <> OLD.item_ref OR NEW.consent_seq <> OLD.consent_seq THEN
    RAISE EXCEPTION 'export_item identity is fixed';
  END IF;
  IF NOT ((OLD.copy_state = NEW.copy_state)
       OR (OLD.copy_state = 'present' AND NEW.copy_state IN ('excluded', 'deleted'))
       OR (OLD.copy_state = 'excluded' AND NEW.copy_state = 'deleted')) THEN
    RAISE EXCEPTION 'copy_state cannot go back (% -> %)', OLD.copy_state, NEW.copy_state;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER export_item_forward BEFORE UPDATE ON app_service.export_item FOR EACH ROW EXECUTE FUNCTION app_service.export_item_forward();

-- 학습 직전 확인 기록
CREATE TABLE app_service.export_check (
  id              bigserial PRIMARY KEY,
  batch_id        uuid NOT NULL REFERENCES app_service.export_batch(id),
  purpose         text NOT NULL CHECK (char_length(purpose) BETWEEN 1 AND 80),   -- 예: training_start
  checked_by      text NOT NULL CHECK (char_length(checked_by) <= 80),
  checked_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  allowed_count   int NOT NULL,
  excluded_count  int NOT NULL
);

-- 지금 이 항목을 학습에 써도 되는가. 기록이 없으면(계정 삭제) record_deleted, 최신 동의가 꺼져 있으면 consent_off.
CREATE VIEW app_service.export_item_status AS
SELECT i.batch_id, i.record_id, i.item_ref, i.consent_seq, i.copy_state,
       CASE WHEN r.id IS NULL THEN 'record_deleted'
            WHEN NOT coalesce(c.train, false) THEN 'consent_off'
            ELSE 'allowed' END AS now_state,
       c.seq AS latest_consent_seq
  FROM app_service.export_item i
  LEFT JOIN app_service.record r ON r.id = i.record_id
  LEFT JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = i.record_id ORDER BY e.seq DESC LIMIT 1) c ON true;

-- 운영자가 처리할 사본: 철회·삭제된 기록의 사본 중 정책이 요구하는 상태에 아직 이르지 못한 것.
-- 정책이 없으면 가장 엄격하게(삭제까지) 요구한다.
CREATE VIEW app_service.export_action_needed AS
SELECT s.batch_id, b.destination, s.item_ref, s.record_id, s.now_state, s.copy_state,
       coalesce(p.on_withdrawal, 'delete') AS required
  FROM app_service.export_item_status s
  JOIN app_service.export_batch b ON b.id = s.batch_id
  LEFT JOIN app_service.export_policy p ON true
 WHERE s.now_state <> 'allowed'
   AND (s.copy_state = 'present' OR (coalesce(p.on_withdrawal, 'delete') = 'delete' AND s.copy_state = 'excluded'));

-- 내보내기 시작: 묶음을 만들고, 지금 학습 동의가 켜진 기록의 최신 단계 버전을 항목으로 남긴다.
-- 기록 행을 FOR SHARE로 잡아 이 트랜잭션이 끝날 때까지 동의가 바뀌지 않게 한다. 반환한 항목만 파일로 쓴다.
CREATE FUNCTION app_service.begin_candidate_export(p_batch uuid, p_purpose text, p_destination text, p_by text)
RETURNS TABLE (record_id uuid, item_ref text, consent_seq int) LANGUAGE plpgsql AS $$
BEGIN
  -- 먼저 잡고(진행 중인 동의 변경이 있으면 끝날 때까지 기다림), 다음 문장에서 읽는다. 같은 문장에서 잡고 읽으면
  -- 기다리는 동안 새로 들어온 consent_event 행을 못 볼 수 있다(READ COMMITTED의 문장 단위 스냅샷).
  PERFORM 1 FROM app_service.record FOR SHARE;
  INSERT INTO app_service.export_batch(id, kind, purpose, destination, exported_by) VALUES (p_batch, 'candidate_csv', p_purpose, p_destination, p_by);
  INSERT INTO app_service.export_item(batch_id, record_id, item_ref, consent_seq)
  SELECT p_batch, r.id, r.id || '.csv', c.seq
    FROM app_service.record r
    JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = r.id ORDER BY e.seq DESC LIMIT 1) c ON c.train
   WHERE EXISTS (SELECT 1 FROM app_service.step_revision s WHERE s.record_id = r.id);
  UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = p_batch) WHERE id = p_batch;
  RETURN QUERY SELECT i.record_id, i.item_ref, i.consent_seq FROM app_service.export_item i WHERE i.batch_id = p_batch ORDER BY i.item_ref;
END $$;

-- 파일을 다 쓰면 complete(목록 해시와 함께), 쓰다 실패하면 failed. failed여도 일부 사본이 있을 수 있으므로 항목은 그대로 둔다.
CREATE FUNCTION app_service.finish_export(p_batch uuid, p_ok boolean, p_manifest_sha256 text) RETURNS text LANGUAGE sql AS $$
  UPDATE app_service.export_batch SET state = CASE WHEN p_ok THEN 'complete' ELSE 'failed' END, manifest_sha256 = p_manifest_sha256
   WHERE id = p_batch AND state = 'writing' RETURNING state $$;

-- 학습 직전 확인: 항목마다 use/skip을 돌려주고 수를 남긴다. 사본이 present이고 지금 동의가 켜진 것만 use.
CREATE FUNCTION app_service.training_check(p_batch uuid, p_purpose text, p_by text)
RETURNS TABLE (item_ref text, record_id uuid, decision text, reason text) LANGUAGE plpgsql AS $$
DECLARE a int; x int;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_service.export_batch WHERE id = p_batch AND state = 'complete') THEN
    RAISE EXCEPTION 'batch_not_complete';
  END IF;
  CREATE TEMP TABLE IF NOT EXISTS _tc(item_ref text, record_id uuid, decision text, reason text) ON COMMIT DROP;
  DELETE FROM _tc;
  INSERT INTO _tc
  SELECT s.item_ref, s.record_id,
         CASE WHEN s.now_state = 'allowed' AND s.copy_state = 'present' THEN 'use' ELSE 'skip' END,
         CASE WHEN s.copy_state <> 'present' THEN 'copy_' || s.copy_state ELSE s.now_state END
    FROM app_service.export_item_status s WHERE s.batch_id = p_batch;
  SELECT count(*) FILTER (WHERE t.decision = 'use'), count(*) FILTER (WHERE t.decision = 'skip') INTO a, x FROM _tc t;
  INSERT INTO app_service.export_check(batch_id, purpose, checked_by, allowed_count, excluded_count) VALUES (p_batch, p_purpose, p_by, a, x);
  RETURN QUERY SELECT t.item_ref, t.record_id, t.decision, t.reason FROM _tc t ORDER BY t.item_ref;
END $$;

-- 파이프라인이 사본을 학습에서 뺐거나 지웠다고 알려 준다. 앞으로만 간다(트리거).
CREATE FUNCTION app_service.mark_copy(p_batch uuid, p_item text, p_state text, p_by text) RETURNS text LANGUAGE sql AS $$
  UPDATE app_service.export_item SET copy_state = p_state, state_by = p_by, state_at = clock_timestamp()
   WHERE batch_id = p_batch AND item_ref = p_item RETURNING copy_state $$;
