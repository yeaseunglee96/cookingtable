-- An installation has at most one owner. Notifications contain no dish, video, or result data.
CREATE TABLE robotable_service.analysis_push_device (
 device_id uuid PRIMARY KEY,
 owner_id text NOT NULL,
 expo_token text NOT NULL,
 platform text NOT NULL CHECK(platform IN ('android','ios')),
 generation bigint NOT NULL DEFAULT 1,
 registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 expires_at timestamptz NOT NULL DEFAULT (clock_timestamp()+interval '1 day'),
 revoked_at timestamptz
);
CREATE INDEX analysis_push_device_owner ON robotable_service.analysis_push_device(owner_id) WHERE revoked_at IS NULL;
CREATE UNIQUE INDEX analysis_push_active_token ON robotable_service.analysis_push_device(expo_token) WHERE revoked_at IS NULL;

-- The outbox is populated only after a recipe-step result with a read_id is verified.
CREATE TABLE robotable_service.analysis_push_outbox (
 id uuid PRIMARY KEY,
 request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 owner_id text NOT NULL,
 device_id uuid NOT NULL REFERENCES robotable_service.analysis_push_device(device_id),
 device_generation bigint NOT NULL,
 state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','sent','cancelled')),
 attempts integer NOT NULL DEFAULT 0 CHECK(attempts >= 0),
 next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 delivered_at timestamptz,
 last_error text,
 UNIQUE(request_id,device_id,device_generation)
);
CREATE INDEX analysis_push_due ON robotable_service.analysis_push_outbox(next_attempt_at,id) WHERE state='pending';
