-- S15P31E109-562: 학습에 동의한 요리 영상을 request-service에 올려 두었다가 로보터블에 전달하고, 전달 30일 뒤나 동의 철회 때 지운다.
-- 영상 바이트는 이 서비스가 아니라 request-service에 있다(이 표는 어느 기록의 어느 업로드인지와 지우기 상태만 가진다).
-- 기존 V1~V18은 바꾸지 않는다. 번호: V19는 열려 있는 !467(리워드 경합 수정, 모진성)이 쓰겠다고 해서 비워 두고 V20을 쓴다(2026-11-11 쪽지).
-- 이 번호가 운영에 적용된 뒤에는 V19를 새로 넣을 수 없다(Flyway가 이미 지나간 번호로 보고 시작을 막는다). 그 MR은 V21 이상으로 올려야 한다.

-- 기록 하나에 지금 유효한 영상은 하나다. 같은 기록에 더 새 업로드를 등록하면 이전 것은 밀려난 것(superseded)으로 표시하고 지운다.
-- record_id에는 외래 키를 걸지 않는다(export_item과 같은 이유): 기록·계정이 지워진 뒤에도 영상을 찾아 지워야 한다.
CREATE TABLE app_service.record_video (
  upload_id      uuid PRIMARY KEY,                                   -- request-service의 업로드 id(= media:<id>)
  record_id      uuid NOT NULL,
  size_bytes     bigint NOT NULL CHECK (size_bytes > 0),             -- 올리기 시작할 때 앱이 알린 크기와 sha256(request-service도 조각마다 다시 확인한다)
  sha256         char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  registered_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  finalized_at   timestamptz,                                        -- request-service가 확정했다고 알려 준 시각(내보낼 때 확인)
  superseded_at  timestamptz,
  purged_at      timestamptz,                                        -- request-service에서 지운 것을 확인한 시각
  purge_reason   text CHECK (purge_reason IN ('consent_off', 'record_deleted', 'account_deleted', 'delivered_30d', 'superseded', 'abandoned')),
  CHECK ((purged_at IS NULL) = (purge_reason IS NULL))
);
CREATE UNIQUE INDEX record_video_one_current ON app_service.record_video (record_id) WHERE superseded_at IS NULL AND purged_at IS NULL;
CREATE INDEX record_video_open ON app_service.record_video (registered_at) WHERE purged_at IS NULL;

-- 영상 내보내기 묶음(CSV + 영상 + manifest). 항목은 기록마다 <record_id>.csv 와 <record_id>.mp4 두 개다.
DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conname FROM pg_constraint
    WHERE conrelid = 'app_service.export_batch'::regclass AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%candidate_csv%'
  LOOP EXECUTE format('ALTER TABLE app_service.export_batch DROP CONSTRAINT %I', c.conname); END LOOP;
END $$;
ALTER TABLE app_service.export_batch ADD CONSTRAINT export_batch_kind_check CHECK (kind IN ('candidate_csv', 'rating_export', 'candidate_video'));

-- 이 서버의 내보내기 폴더에 둔 사본을 지운 시각. copy_state(전달받은 쪽의 사본이 제외·삭제됐는지)와는 다른 사실이라 따로 둔다.
ALTER TABLE app_service.export_item ADD COLUMN server_deleted_at timestamptz;

-- 영상 내보내기 시작: begin_candidate_export와 같은 방식으로 기록 행을 먼저 잡고(진행 중인 동의 변경이 끝날 때까지 기다림), 다음 문장에서
-- 학습 가능하고 단계 버전이 있고 등록된 영상이 있는 기록을 항목으로 남긴다. 영상이 실제로 확정됐는지는 내보내는 쪽이 request-service에 물어 확인하고,
-- 확인하지 못한 기록은 그 항목을 지운다(사본이 만들어지지 않았으므로).
-- 이미 완료된 영상 내보내기에 들어간 영상(그 업로드를 등록한 뒤의 묶음)은 다시 넣지 않는다. 같은 영상을 두 번 전달하지 않고, 서버 사본을
-- 지우는 날짜(처음 내보낸 뒤 30일)가 늘어지지 않게 하려는 것이다. p_again이 true일 때만 다시 넣는다.
CREATE FUNCTION app_service.begin_video_export(p_batch uuid, p_purpose text, p_destination text, p_by text, p_again boolean DEFAULT false)
RETURNS TABLE (record_id uuid, item_ref text, consent_seq int) LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM app_service.record FOR SHARE;
  INSERT INTO app_service.export_batch(id, kind, purpose, destination, exported_by) VALUES (p_batch, 'candidate_video', p_purpose, p_destination, p_by);
  INSERT INTO app_service.export_item(batch_id, record_id, item_ref, consent_seq)
  SELECT p_batch, t.record_id, t.record_id || x.ext, t.consent_seq
    FROM app_service.trainable_record t
    JOIN app_service.record_video v ON v.record_id = t.record_id AND v.superseded_at IS NULL AND v.purged_at IS NULL
    CROSS JOIN (VALUES ('.csv'), ('.mp4')) AS x(ext)
   WHERE EXISTS (SELECT 1 FROM app_service.step_revision s WHERE s.record_id = t.record_id)
     AND (p_again OR NOT EXISTS (
           SELECT 1 FROM app_service.export_item e JOIN app_service.export_batch b ON b.id = e.batch_id
            WHERE e.record_id = t.record_id AND e.item_ref = t.record_id::text || '.mp4'
              AND b.kind = 'candidate_video' AND b.state = 'complete' AND b.exported_at >= v.registered_at));
  UPDATE app_service.export_batch SET item_count = (SELECT count(*) FROM app_service.export_item WHERE batch_id = p_batch) WHERE id = p_batch;
  RETURN QUERY SELECT i.record_id, i.item_ref, i.consent_seq FROM app_service.export_item i WHERE i.batch_id = p_batch ORDER BY i.item_ref;
END $$;
