-- The original reading can be reviewed before a record or reward is created.
ALTER TABLE app_service.review_session ALTER COLUMN record_id DROP NOT NULL;
ALTER TABLE app_service.review_session ADD COLUMN video_duration_s numeric(9,3) CHECK (video_duration_s > 0);
ALTER TABLE app_service.review_session ADD COLUMN client_observed_at timestamptz;
CREATE TABLE app_service.review_revision (
 id uuid PRIMARY KEY,
 session_id uuid NOT NULL REFERENCES app_service.review_session(id) ON DELETE CASCADE,
 client_revision_id text NOT NULL CHECK (client_revision_id ~ '^[A-Za-z0-9_.:-]{8,64}$'),
 steps jsonb NOT NULL CHECK (jsonb_typeof(steps)='array' AND jsonb_array_length(steps) BETWEEN 1 AND 100),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(session_id,client_revision_id)
);
CREATE TRIGGER review_revision_keep BEFORE UPDATE ON app_service.review_revision FOR EACH ROW EXECUTE FUNCTION app_service.review_no_update();
ALTER TABLE app_service.review_session ADD COLUMN previous_review_id uuid REFERENCES app_service.review_session(id) ON DELETE CASCADE;
