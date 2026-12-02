-- S15P31E109-556 phone QA: real phone recordings (5 min = 530-660MB) were over the 400MiB part-upload cap.
-- Part uploads now take up to 4GiB; single-file inputs keep 32MiB. Per-owner/total quotas are unchanged.
ALTER TABLE robotable_service.upload_session DROP CONSTRAINT upload_session_size_bytes_check;
ALTER TABLE robotable_service.upload_session ADD CONSTRAINT upload_session_size_bytes_check CHECK(size_bytes BETWEEN 1 AND 4294967296);
ALTER TABLE robotable_service.media_input DROP CONSTRAINT media_input_size_bounds;
ALTER TABLE robotable_service.media_input ADD CONSTRAINT media_input_size_bounds CHECK(
 size_bytes >= 1 AND ((storage_kind='file' AND size_bytes <= 33554432) OR (storage_kind='parts' AND size_bytes <= 4294967296)));
