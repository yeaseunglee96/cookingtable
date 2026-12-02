BEGIN;
CREATE SCHEMA IF NOT EXISTS team_labeling;
CREATE TABLE IF NOT EXISTS team_labeling.video (
  id text PRIMARY KEY,
  sha256 text NOT NULL UNIQUE CHECK (sha256 ~ '^[a-f0-9]{64}$'),
  lfs_path text NOT NULL,
  file_size bigint NOT NULL CHECK (file_size > 0),
  duration_s double precision NOT NULL CHECK (duration_s > 0),
  width integer NOT NULL CHECK (width > 0),
  height integer NOT NULL CHECK (height > 0),
  fps double precision NOT NULL CHECK (fps > 0 AND fps <= 240),
  UNIQUE(id,sha256)
);
CREATE TABLE IF NOT EXISTS team_labeling.submission (
  submission_id text PRIMARY KEY CHECK (submission_id ~ '^[a-f0-9]{64}$'),
  video_id text NOT NULL,
  sha256 text NOT NULL,
  author text NOT NULL CHECK (length(btrim(author)) BETWEEN 1 AND 100),
  completed boolean NOT NULL,
  segments jsonb NOT NULL CHECK (jsonb_typeof(segments) = 'array'),
  received_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(video_id,sha256) REFERENCES team_labeling.video(id,sha256)
);
ALTER TABLE team_labeling.submission ADD COLUMN IF NOT EXISTS ingest_sequence bigint GENERATED ALWAYS AS IDENTITY;
ALTER TABLE team_labeling.submission ADD COLUMN IF NOT EXISTS provenance jsonb NOT NULL DEFAULT '{"annotator_type":"human","model_calls":0}'::jsonb;
CREATE OR REPLACE VIEW team_labeling.latest_submission AS
SELECT DISTINCT ON (video_id,author) * FROM team_labeling.submission
ORDER BY video_id,author,received_at DESC,ingest_sequence DESC;
COMMIT;
