-- A late client-computed source identity is append-only and stays an assertion, not server verification of model input.
CREATE TABLE app_service.review_video_claim (
 review_id uuid PRIMARY KEY REFERENCES app_service.review_session(id) ON DELETE CASCADE,
 video_sha256 char(64) NOT NULL CHECK (video_sha256 ~ '^[0-9a-f]{64}$'),
 video_size_bytes bigint NOT NULL CHECK (video_size_bytes > 0),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER review_video_claim_keep BEFORE UPDATE ON app_service.review_video_claim FOR EACH ROW EXECUTE FUNCTION app_service.review_no_update();
