-- One durable processing reservation per job prevents duplicate paid model calls.
-- An interrupted reservation stays pending for operator review; it never silently retries a paid read.
CREATE TABLE app_service.analysis_processing_attempt (
  request_id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  input_ref text NOT NULL,
  source_sha256 char(64) NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
  record_client_id text NOT NULL,
  artifact_bytes bytea,
  started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  finished_at timestamptz,
  CHECK ((artifact_bytes IS NULL) = (finished_at IS NULL))
);
