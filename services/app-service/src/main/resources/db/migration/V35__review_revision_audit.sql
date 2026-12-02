-- 선택적 편집 이력. 기존 revision은 수집되지 않은 이력으로 남긴다.
ALTER TABLE app_service.review_revision
 ADD COLUMN parent_revision_id uuid REFERENCES app_service.review_revision(id),
 ADD COLUMN changes jsonb CHECK (changes IS NULL OR (jsonb_typeof(changes)='array' AND jsonb_array_length(changes) BETWEEN 1 AND 100)),
 ADD CONSTRAINT review_revision_parent_needs_changes CHECK (parent_revision_id IS NULL OR changes IS NOT NULL);
