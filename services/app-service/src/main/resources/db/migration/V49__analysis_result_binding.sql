-- A binding is written only by a future server-owned original-video reading path.
-- The existing phone-frame reader cannot prove which original video supplied its frames.
CREATE TABLE app_service.analysis_result_binding (
  request_id uuid PRIMARY KEY,
  source_upload_id uuid NOT NULL,
  owner_id text NOT NULL,
  source_sha256 char(64) NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
  record_id uuid NOT NULL REFERENCES app_service.record(id),
  read_id uuid NOT NULL UNIQUE REFERENCES app_service.step_read(id),
  artifact_sha256 char(64) NOT NULL CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- A binding must never be silently reassigned to another upload, read or account.
CREATE FUNCTION app_service.analysis_result_binding_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'analysis result bindings are immutable' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER analysis_result_binding_keep BEFORE UPDATE ON app_service.analysis_result_binding
FOR EACH ROW EXECUTE FUNCTION app_service.analysis_result_binding_no_update();
