-- One initial review per person and reading; follow-ups have an explicit predecessor.
-- Existing duplicates intentionally stop migration for manual review rather than deleting data.
CREATE UNIQUE INDEX review_one_initial_per_user_read ON app_service.review_session(user_id,read_id) WHERE previous_review_id IS NULL;
