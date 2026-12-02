BEGIN;
CREATE SCHEMA IF NOT EXISTS preprocessing_audit;
CREATE TABLE IF NOT EXISTS preprocessing_audit.event (
  event_id uuid PRIMARY KEY,
  run_id uuid NOT NULL,
  video_sha256 text NOT NULL CHECK(video_sha256 ~ '^[a-f0-9]{64}$'),
  occurred_at timestamptz NOT NULL,
  event_type text NOT NULL CHECK(event_type IN ('media_opened','run_started','call_started','response_received','call_finished','cache_reused','run_finished','review_exported','boundary_comparison_saved','terminal_request_exported','terminal_response_imported')),
  payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
  receipt_sha256 text NOT NULL CHECK(receipt_sha256 ~ '^[a-f0-9]{64}$'),
  received_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE preprocessing_audit.event DROP CONSTRAINT IF EXISTS event_event_type_check;
ALTER TABLE preprocessing_audit.event ADD CONSTRAINT event_event_type_check CHECK(event_type IN ('media_opened','run_started','call_started','response_received','call_finished','cache_reused','run_finished','review_exported','boundary_comparison_saved','terminal_request_exported','terminal_response_imported'));
CREATE INDEX IF NOT EXISTS preprocessing_video_idx ON preprocessing_audit.event(video_sha256,run_id);
CREATE OR REPLACE FUNCTION preprocessing_audit.immutable_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Preprocessing receipts are append-only'; END $$;
DO $$ BEGIN
  IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='preprocessing_audit.event'::regclass AND tgname='immutable_event') THEN
    CREATE TRIGGER immutable_event BEFORE UPDATE OR DELETE ON preprocessing_audit.event
    FOR EACH ROW EXECUTE FUNCTION preprocessing_audit.immutable_event();
  END IF;
END $$;
CREATE OR REPLACE VIEW preprocessing_audit.api_call AS
SELECT s.event_id,s.run_id,s.video_sha256,s.occurred_at AS started_at,f.occurred_at AS finished_at,
  s.payload->>'call_id' AS call_id,(s.payload->>'second')::integer AS video_second,
  s.payload->>'model' AS model,s.payload->>'thinking_level' AS thinking_level,
  s.payload->>'prompt_version' AS prompt_version,s.payload->>'prompt_sha256' AS prompt_sha256,
  s.payload->>'jpeg_sha256' AS jpeg_sha256,
  COALESCE(f.payload->>'outcome','unknown') AS outcome,
  (f.payload->>'elapsed_ms')::double precision AS elapsed_ms,
  COALESCE(f.payload->>'response_model',g.payload->>'response_model') AS response_model,
  COALESCE(f.payload->>'response_id',g.payload->>'response_id') AS response_id,
  CASE WHEN u.raw_usage->>'totalTokenCount' IS NOT NULL THEN 'measured' ELSE 'unavailable' END AS usage_status,
  (u.raw_usage->>'promptTokenCount')::bigint AS input_tokens,
  (u.raw_usage->>'cachedContentTokenCount')::bigint AS cached_input_tokens,
  (u.raw_usage->>'candidatesTokenCount')::bigint AS candidate_tokens,
  (u.raw_usage->>'thoughtsTokenCount')::bigint AS reasoning_tokens,
  (u.raw_usage->>'totalTokenCount')::bigint AS total_tokens,
  u.raw_usage AS raw_usage,
  COALESCE((s.payload->>'time_s')::double precision,(s.payload->>'second')::double precision) AS sample_time_s,
  COALESCE((s.payload->>'sample_index')::integer,(s.payload->>'second')::integer) AS sample_index,
  COALESCE((s.payload->>'sampling_fps')::double precision,1) AS sampling_fps
FROM preprocessing_audit.event s
LEFT JOIN preprocessing_audit.event f ON f.run_id=s.run_id AND f.event_type='call_finished'
  AND f.payload->>'call_id'=s.payload->>'call_id'
LEFT JOIN preprocessing_audit.event g ON g.run_id=s.run_id AND g.event_type='response_received'
  AND g.payload->>'call_id'=s.payload->>'call_id'
LEFT JOIN LATERAL (SELECT COALESCE(NULLIF(f.payload->'raw_usage','{}'::jsonb),g.payload->'raw_usage') AS raw_usage) u ON true
WHERE s.event_type='call_started';
CREATE UNIQUE INDEX IF NOT EXISTS preprocessing_call_start_idx ON preprocessing_audit.event(run_id,(payload->>'call_id')) WHERE event_type='call_started';
CREATE UNIQUE INDEX IF NOT EXISTS preprocessing_call_finish_idx ON preprocessing_audit.event(run_id,(payload->>'call_id')) WHERE event_type='call_finished';
CREATE UNIQUE INDEX IF NOT EXISTS preprocessing_response_idx ON preprocessing_audit.event(run_id,(payload->>'call_id')) WHERE event_type='response_received';
CREATE OR REPLACE VIEW preprocessing_audit.run_summary AS
SELECT r.run_id,r.video_sha256,r.occurred_at,r.payload AS configuration,
  count(c.call_id) AS attempted_calls,
  count(c.call_id) FILTER(WHERE c.outcome='valid') AS valid_calls,
  count(c.call_id) FILTER(WHERE c.usage_status='unavailable') AS unknown_usage_calls,
  COALESCE(sum(c.total_tokens),0) AS measured_total_tokens,
  CASE WHEN count(c.call_id) FILTER(WHERE c.usage_status='unavailable')=0 THEN COALESCE(sum(c.total_tokens),0) END AS complete_total_tokens,
  (SELECT count(*) FROM preprocessing_audit.event e WHERE e.run_id=r.run_id AND e.event_type='cache_reused') AS reused_seconds,
  (SELECT payload FROM preprocessing_audit.event e WHERE e.run_id=r.run_id AND e.event_type='run_finished' LIMIT 1) AS completion
FROM preprocessing_audit.event r LEFT JOIN preprocessing_audit.api_call c USING(run_id)
WHERE r.event_type='run_started'
GROUP BY r.event_id;
COMMENT ON VIEW preprocessing_audit.api_call IS 'One actual request attempt per started receipt; missing finish/usage is unknown, never zero. Provider totalTokenCount is authoritative; cached input is a subset, not extra tokens.';
COMMENT ON VIEW preprocessing_audit.run_summary IS 'Preprocessing cost separate from experimental methodology. Reused frames do not count as new calls. Savings require a measured comparable baseline.';
CREATE OR REPLACE VIEW preprocessing_audit.response AS
SELECT event_id,run_id,video_sha256,occurred_at,payload->>'call_id' AS call_id,
  (payload->>'second')::integer AS video_second,(payload->>'http_status')::integer AS http_status,
  payload->'raw_response' AS raw_response,payload->>'raw_response_body' AS raw_response_body,
  payload->>'raw_response_body_base64' AS raw_response_body_base64,payload->'raw_usage' AS raw_usage,
  COALESCE((payload->>'time_s')::double precision,(payload->>'second')::double precision) AS sample_time_s,
  COALESCE((payload->>'sample_index')::integer,(payload->>'second')::integer) AS sample_index,
  COALESCE((payload->>'sampling_fps')::double precision,1) AS sampling_fps
FROM preprocessing_audit.event WHERE event_type='response_received';
COMMENT ON VIEW preprocessing_audit.response IS 'Unmodified provider response body received before candidate parsing; reprocess offline without a new model call. Prior versions did not retain raw bodies.';
CREATE OR REPLACE VIEW preprocessing_audit.terminal_response AS
WITH imports AS (
  SELECT DISTINCT ON (video_sha256,payload->>'batch_id',payload->>'response_sha256') *
  FROM preprocessing_audit.event WHERE event_type='terminal_response_imported'
  ORDER BY video_sha256,payload->>'batch_id',payload->>'response_sha256',occurred_at,event_id
)
SELECT e.event_id,e.run_id,e.video_sha256,e.occurred_at,
  e.payload->>'batch_id' AS batch_id,e.payload->>'response_sha256' AS response_sha256,
  (x.observation->>'sample_index')::integer AS sample_index,
  (x.observation->>'sampling_fps')::double precision AS sampling_fps,
  x.observation->>'model' AS declared_model,x.observation->>'thinking_level' AS declared_thinking_level,
  x.observation->>'label' AS label,x.observation->>'description' AS description,
  x.observation->'usageMetadata' AS reported_usage,
  CASE WHEN x.observation->'usageMetadata'->>'totalTokenCount' IS NULL THEN 'unavailable' ELSE 'reported' END AS usage_status,
  x.observation AS raw_response,e.payload->>'response_file' AS response_file,
  (x.observation->>'sample_index')::double precision/(x.observation->>'sampling_fps')::double precision AS sample_time_s
FROM imports e CROSS JOIN LATERAL jsonb_array_elements(e.payload->'raw_responses') AS x(observation);
COMMENT ON VIEW preprocessing_audit.terminal_response IS 'External terminal declarations, separate from API calls; omitted usage remains unknown. Repeat import of identical response bytes is deduplicated.';
COMMIT;
