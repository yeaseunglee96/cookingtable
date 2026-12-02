-- New service namespace only. Never migrate recipe_pilot / existing labels.
CREATE SCHEMA robotable_service;
CREATE TABLE robotable_service.request (
 id uuid PRIMARY KEY, owner_id text NOT NULL, idempotency_key text NOT NULL,
 input_ref text NOT NULL, state text NOT NULL CHECK(state IN ('queued','running','publishing','succeeded','failed','cancelled')),
 revision bigint NOT NULL DEFAULT 1 CHECK(revision > 0), epoch bigint NOT NULL DEFAULT 0,
 current_attempt uuid, accepted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(), published_at timestamptz,
 error_code text, retryable boolean NOT NULL DEFAULT false,
 UNIQUE(owner_id,idempotency_key), CHECK((state='succeeded') = (published_at IS NOT NULL))
);
CREATE TABLE robotable_service.attempt (
 id uuid PRIMARY KEY, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 epoch bigint NOT NULL, worker_id text NOT NULL,
 state text NOT NULL CHECK(state IN ('running','succeeded','failed','expired','cancelled')),
 lease_until timestamptz NOT NULL, started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 UNIQUE(request_id,epoch), UNIQUE(id,request_id)
);
ALTER TABLE robotable_service.request ADD CONSTRAINT current_attempt_belongs_to_request
 FOREIGN KEY(current_attempt,id) REFERENCES robotable_service.attempt(id,request_id) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE robotable_service.artifact (
 id uuid PRIMARY KEY, attempt_id uuid NOT NULL REFERENCES robotable_service.attempt(id),
 sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'), size_bytes bigint NOT NULL CHECK(size_bytes >= 0),
 state text NOT NULL CHECK(state IN ('staged','published')), published_at timestamptz,
 CHECK((state='published') = (published_at IS NOT NULL))
);
CREATE TABLE robotable_service.operation (
 owner_id text NOT NULL, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 kind text NOT NULL CHECK(kind IN ('retry','cancel')), idempotency_key text NOT NULL,
 PRIMARY KEY(owner_id,request_id,kind,idempotency_key)
);
