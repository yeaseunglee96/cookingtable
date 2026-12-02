-- 이번 온라인 모집에서 명시적으로 동의하고 연결한 원본만 연구 보관한다.
-- 계정과 기록 삭제 후에도 복사 재시도에 필요한 값이 남도록 외래 키를 두지 않는다.
CREATE TABLE app_service.participation_media_archive (
  upload_id uuid PRIMARY KEY,
  participation_id uuid NOT NULL,
  record_id uuid NOT NULL,
  size_bytes bigint NOT NULL CHECK (size_bytes > 0),
  sha256 char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','verified')),
  requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  verified_at timestamptz,
  attempts int NOT NULL DEFAULT 0,
  last_error text,
  CHECK ((state='verified') = (verified_at IS NOT NULL))
);
CREATE INDEX participation_media_pending ON app_service.participation_media_archive(requested_at) WHERE state='pending';

CREATE FUNCTION app_service.queue_participation_media() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v record;
BEGIN
  IF TG_TABLE_NAME='participation_record' THEN
    FOR v IN SELECT rv.* FROM app_service.record_video rv JOIN app_service.participation_registration p ON p.id=NEW.registration_id
      WHERE p.campaign_id='ssafy-20261113-online' AND rv.record_id=NEW.record_id
        AND rv.purpose='evaluation' AND rv.campaign_id=p.campaign_id
        AND rv.superseded_at IS NULL AND rv.purged_at IS NULL ORDER BY rv.upload_id
    LOOP
      PERFORM pg_advisory_xact_lock(hashtextextended(v.upload_id::text,0));
      IF EXISTS (SELECT 1 FROM app_service.record_video WHERE upload_id=v.upload_id AND purged_at IS NOT NULL)
        THEN RAISE EXCEPTION 'participation video already purged'; END IF;
      INSERT INTO app_service.participation_media_archive(upload_id,participation_id,record_id,size_bytes,sha256)
        VALUES (v.upload_id,NEW.registration_id,NEW.record_id,v.size_bytes,v.sha256)
        ON CONFLICT (upload_id) DO NOTHING;
    END LOOP;
  ELSE
    IF NEW.purpose='evaluation' AND NEW.campaign_id='ssafy-20261113-online' AND NEW.purged_at IS NULL THEN
      PERFORM pg_advisory_xact_lock(hashtextextended(NEW.upload_id::text,0));
      INSERT INTO app_service.participation_media_archive(upload_id,participation_id,record_id,size_bytes,sha256)
        SELECT NEW.upload_id,pr.registration_id,NEW.record_id,NEW.size_bytes,NEW.sha256
        FROM app_service.participation_record pr JOIN app_service.participation_registration p ON p.id=pr.registration_id
        WHERE pr.record_id=NEW.record_id AND p.campaign_id=NEW.campaign_id
        ON CONFLICT (upload_id) DO NOTHING;
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER queue_participation_media_link AFTER INSERT ON app_service.participation_record
  FOR EACH ROW EXECUTE FUNCTION app_service.queue_participation_media();
CREATE TRIGGER queue_participation_media_upload AFTER INSERT ON app_service.record_video
  FOR EACH ROW EXECUTE FUNCTION app_service.queue_participation_media();

INSERT INTO app_service.participation_media_archive(upload_id,participation_id,record_id,size_bytes,sha256)
SELECT v.upload_id,pr.registration_id,pr.record_id,v.size_bytes,v.sha256
FROM app_service.participation_record pr JOIN app_service.participation_registration p ON p.id=pr.registration_id
JOIN app_service.record_video v ON v.record_id=pr.record_id
WHERE p.campaign_id='ssafy-20261113-online' AND v.purpose='evaluation' AND v.campaign_id=p.campaign_id
  AND v.superseded_at IS NULL AND v.purged_at IS NULL
ON CONFLICT (upload_id) DO NOTHING;
