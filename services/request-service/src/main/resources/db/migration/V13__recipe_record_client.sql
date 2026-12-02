ALTER TABLE robotable_service.request ADD COLUMN record_client_id text;
ALTER TABLE robotable_service.request ADD CONSTRAINT recipe_record_client_required
 CHECK (result_kind <> 'recipe-steps-v1' OR (record_client_id IS NOT NULL AND length(record_client_id) BETWEEN 1 AND 64));
