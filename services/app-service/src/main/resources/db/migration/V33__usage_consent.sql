-- Optional public-use permissions are independent of record training consent and reward state.
CREATE TABLE app_service.usage_consent_event (
 id uuid PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
 purpose text NOT NULL CHECK (purpose IN ('testimonial_use','video_use')),
 seq int NOT NULL CHECK (seq>0),
 decision text NOT NULL CHECK (decision IN ('granted','withdrawn')),
 client_event_id text NOT NULL CHECK (client_event_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),
 policy_version text NOT NULL CHECK (char_length(policy_version) BETWEEN 1 AND 80),
 policy_text text NOT NULL CHECK (char_length(policy_text) BETWEEN 1 AND 2000),
 presented_policy_version text CHECK (presented_policy_version IS NULL OR char_length(presented_policy_version) BETWEEN 1 AND 80),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(user_id,client_event_id), UNIQUE(user_id,purpose,seq)
);
CREATE FUNCTION app_service.usage_consent_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'usage consent history is immutable' USING ERRCODE='insufficient_privilege'; END $$;
CREATE TRIGGER usage_consent_keep BEFORE UPDATE ON app_service.usage_consent_event FOR EACH ROW EXECUTE FUNCTION app_service.usage_consent_no_update();
