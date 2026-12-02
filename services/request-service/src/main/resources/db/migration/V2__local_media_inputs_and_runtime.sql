-- Additive only: retain V1 requests/attempts/artifacts and their original provenance.
CREATE TABLE robotable_service.media_input (
 id uuid PRIMARY KEY, owner_id text NOT NULL, sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 size_bytes bigint NOT NULL CHECK(size_bytes BETWEEN 1 AND 33554432),
 state text NOT NULL CHECK(state IN ('uploaded','finalized')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), expires_at timestamptz NOT NULL,
 finalized_at timestamptz, media_json text, probe_wall_s double precision, finalize_wall_s double precision,
 CHECK(expires_at > created_at), CHECK(state <> 'finalized' OR (finalized_at IS NOT NULL AND media_json IS NOT NULL))
);
ALTER TABLE robotable_service.request ADD COLUMN input_id uuid REFERENCES robotable_service.media_input(id);
ALTER TABLE robotable_service.request ADD COLUMN stage_code text;
ALTER TABLE robotable_service.request ADD COLUMN completed_units bigint CHECK(completed_units >= 0);
ALTER TABLE robotable_service.request ADD COLUMN total_units bigint CHECK(total_units >= 0);
ALTER TABLE robotable_service.request ADD COLUMN progress_unit text;
ALTER TABLE robotable_service.request ADD COLUMN progress_at timestamptz;
ALTER TABLE robotable_service.request ADD COLUMN process_wall_s double precision CHECK(process_wall_s >= 0);
ALTER TABLE robotable_service.attempt ADD COLUMN heartbeat_at timestamptz NOT NULL DEFAULT clock_timestamp();
ALTER TABLE robotable_service.artifact ADD COLUMN kind text NOT NULL DEFAULT 'fixture-output';
ALTER TABLE robotable_service.artifact ADD COLUMN media_type text NOT NULL DEFAULT 'application/octet-stream';
CREATE TABLE robotable_service.worker_presence (
 instance_id uuid PRIMARY KEY, worker_id text NOT NULL, observed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE robotable_service.progress_observation (
 id bigserial PRIMARY KEY, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 attempt_id uuid NOT NULL REFERENCES robotable_service.attempt(id), stage_code text NOT NULL,
 observed_at timestamptz NOT NULL DEFAULT clock_timestamp(), completed_units bigint, total_units bigint,
 progress_unit text, process_wall_s double precision
);
