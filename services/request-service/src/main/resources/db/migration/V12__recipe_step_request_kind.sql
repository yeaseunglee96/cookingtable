ALTER TABLE robotable_service.request
 ADD COLUMN result_kind text NOT NULL DEFAULT 'media-analysis-only'
 CHECK (result_kind IN ('media-analysis-only','recipe-steps-v1'));
