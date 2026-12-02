-- S15P31E109-954: 분석이 멈췄을 때(failed)도 알린다. 한 요청은 실패했다가 다시 시도해 성공할 수 있으므로
-- 같은 기기에 "멈췄어요"와 "끝났어요"가 각각 한 번씩 갈 수 있어야 한다. 그래서 종류(kind)를 중복 판정 열쇠에 넣는다.
-- 기존 행은 모두 완료 알림이었으므로 기본값 'ready'로 채워진다.
ALTER TABLE robotable_service.analysis_push_outbox
 ADD COLUMN kind text NOT NULL DEFAULT 'ready' CHECK (kind IN ('ready','failed'));
DO $$
DECLARE c text;
BEGIN
  SELECT conname INTO c FROM pg_constraint
   WHERE conrelid='robotable_service.analysis_push_outbox'::regclass AND contype='u'
     AND pg_get_constraintdef(oid)='UNIQUE (request_id, device_id, device_generation)';
  IF c IS NOT NULL THEN EXECUTE format('ALTER TABLE robotable_service.analysis_push_outbox DROP CONSTRAINT %I', c); END IF;
END $$;
ALTER TABLE robotable_service.analysis_push_outbox
 ADD CONSTRAINT analysis_push_outbox_once_per_kind UNIQUE (request_id, device_id, device_generation, kind);
