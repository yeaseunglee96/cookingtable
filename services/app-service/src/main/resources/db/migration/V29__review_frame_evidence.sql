-- A frame manifest belongs to one review and the exact retained exported bytes, not a pooled video.
CREATE TABLE app_service.review_frame_evidence (
 id uuid PRIMARY KEY,
 review_id uuid NOT NULL REFERENCES app_service.review_session(id) ON DELETE CASCADE,
 record_id uuid NOT NULL REFERENCES app_service.record(id) ON DELETE CASCADE,
 upload_id uuid NOT NULL REFERENCES app_service.record_video(upload_id) ON DELETE CASCADE,
 batch_id uuid NOT NULL REFERENCES app_service.export_batch(id),
 video_sha256 char(64) NOT NULL CHECK (video_sha256 ~ '^[0-9a-f]{64}$'),
 size_bytes bigint NOT NULL CHECK (size_bytes>0),
 pts_sha256 char(64) NOT NULL CHECK (pts_sha256 ~ '^[0-9a-f]{64}$'),
 time_base_num bigint NOT NULL CHECK (time_base_num>0),
 time_base_den bigint NOT NULL CHECK (time_base_den>0),
 original_pts jsonb NOT NULL CHECK (jsonb_typeof(original_pts)='array' AND jsonb_array_length(original_pts)>0),
 frame_count int NOT NULL CHECK (frame_count=jsonb_array_length(original_pts)),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(review_id,upload_id)
);
CREATE TRIGGER review_frame_evidence_keep BEFORE UPDATE ON app_service.review_frame_evidence FOR EACH ROW EXECUTE FUNCTION app_service.review_no_update();
