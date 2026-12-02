-- S15P31E109-573: one review binds the shown immutable draft and a snapshot of video evidence.
-- An absent digest/frame count is unknown, never evidence of identical bytes or zero frames.
CREATE TABLE app_service.review_session (
 id uuid PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
 record_id uuid NOT NULL REFERENCES app_service.record(id) ON DELETE CASCADE,
 client_review_id text NOT NULL CHECK (client_review_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),
 read_id uuid NOT NULL REFERENCES app_service.step_read_draft(read_id) ON DELETE CASCADE,
 video_sha256 char(64) CHECK (video_sha256 ~ '^[0-9a-f]{64}$'),
 video_size_bytes bigint CHECK (video_size_bytes > 0),
 video_identity_source text NOT NULL CHECK (video_identity_source IN ('unknown','client_reported')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(user_id, client_review_id),
 CHECK ((video_identity_source = 'unknown' AND video_sha256 IS NULL AND video_size_bytes IS NULL) OR
        (video_identity_source = 'client_reported' AND video_sha256 IS NOT NULL AND video_size_bytes IS NOT NULL))
);
CREATE TABLE app_service.review_event (
 id uuid PRIMARY KEY,
 session_id uuid NOT NULL REFERENCES app_service.review_session(id) ON DELETE CASCADE,
 client_event_id text NOT NULL CHECK (client_event_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),
 kind text NOT NULL CHECK (kind IN ('accepted_unchanged','corrected','dissatisfied','abandoned','relabel_requested','relabel_result','followup_satisfaction')),
 payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(session_id, client_event_id)
);
CREATE INDEX review_session_period ON app_service.review_session(created_at);
CREATE INDEX review_event_session ON app_service.review_event(session_id, received_at);
CREATE FUNCTION app_service.review_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'review history is immutable' USING ERRCODE = 'insufficient_privilege'; END $$;
CREATE TRIGGER review_session_keep BEFORE UPDATE ON app_service.review_session FOR EACH ROW EXECUTE FUNCTION app_service.review_no_update();
CREATE TRIGGER review_event_keep BEFORE UPDATE ON app_service.review_event FOR EACH ROW EXECUTE FUNCTION app_service.review_no_update();
