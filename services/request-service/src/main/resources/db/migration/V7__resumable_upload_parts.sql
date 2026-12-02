-- S15P31E109-280: numbered-part (manifest) resumable upload. Additive only; V1~V6 and existing rows are unchanged.
-- Parts are kept as separate files and read in manifest order (ffprobe concat protocol) instead of being merged,
-- so a 400MiB video does not need 2x disk.
CREATE TABLE robotable_service.upload_session (
 id uuid PRIMARY KEY, owner_id text NOT NULL,
 sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 size_bytes bigint NOT NULL CHECK(size_bytes BETWEEN 1 AND 419430400),
 chunk_bytes integer NOT NULL CHECK(chunk_bytes BETWEEN 1 AND 16777216),
 part_count integer NOT NULL CHECK(part_count BETWEEN 1 AND 25600),
 state text NOT NULL CHECK(state IN ('receiving','finalized')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), expires_at timestamptz NOT NULL, finalized_at timestamptz,
 input_id uuid UNIQUE,
 CHECK(expires_at > created_at), CHECK(state <> 'finalized' OR (finalized_at IS NOT NULL AND input_id IS NOT NULL))
);
CREATE INDEX upload_session_owner ON robotable_service.upload_session(owner_id);
CREATE TABLE robotable_service.upload_part (
 upload_id uuid NOT NULL REFERENCES robotable_service.upload_session(id),
 part_index integer NOT NULL CHECK(part_index >= 0),
 offset_bytes bigint NOT NULL CHECK(offset_bytes >= 0),
 size_bytes integer NOT NULL CHECK(size_bytes BETWEEN 1 AND 16777216),
 sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(upload_id, part_index)
);
-- Existing single-file inputs stay 'file'. Finalized part uploads are registered as 'parts' with id = upload_session.id.
ALTER TABLE robotable_service.media_input ADD COLUMN storage_kind text NOT NULL DEFAULT 'file' CHECK(storage_kind IN ('file','parts'));
-- V2 bounded every input to 32MiB. Replace only that bound; single-file uploads keep their 32MiB limit in code.
DO $$
DECLARE c record;
BEGIN
 FOR c IN SELECT conname FROM pg_constraint
   WHERE conrelid='robotable_service.media_input'::regclass AND contype='c' AND pg_get_constraintdef(oid) LIKE '%size_bytes%33554432%'
 LOOP EXECUTE format('ALTER TABLE robotable_service.media_input DROP CONSTRAINT %I', c.conname); END LOOP;
END $$;
ALTER TABLE robotable_service.media_input ADD CONSTRAINT media_input_size_bounds CHECK(
 size_bytes >= 1 AND ((storage_kind='file' AND size_bytes <= 33554432) OR (storage_kind='parts' AND size_bytes <= 419430400)));
ALTER TABLE robotable_service.upload_session ADD CONSTRAINT upload_session_input FOREIGN KEY(input_id) REFERENCES robotable_service.media_input(id);
