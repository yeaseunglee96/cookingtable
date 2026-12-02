-- Local human drafts are separate from the historical model annotations.
BEGIN;
CREATE SCHEMA IF NOT EXISTS manual_labeling;
CREATE TABLE IF NOT EXISTS manual_labeling.video (
  id text PRIMARY KEY,
  sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
  duration_s numeric(12,6) NOT NULL CHECK (duration_s > 0),
  metadata jsonb NOT NULL,
  registered_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS manual_labeling.annotation_revision (
  video_id text NOT NULL REFERENCES manual_labeling.video(id),
  revision integer NOT NULL CHECK (revision > 0),
  author text NOT NULL,
  completed boolean NOT NULL DEFAULT false,
  segments jsonb NOT NULL CHECK (jsonb_typeof(segments) = 'array'),
  saved_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (video_id, revision)
);
COMMIT;
