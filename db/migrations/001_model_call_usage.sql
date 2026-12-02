BEGIN;
SET LOCAL search_path=recipe_pilot,public;
CREATE TABLE IF NOT EXISTS model_call_usage (
  id text PRIMARY KEY,
  experiment_key text NOT NULL,
  condition_key text NOT NULL,
  repeat_index integer NOT NULL DEFAULT 0 CHECK(repeat_index >= 0),
  batch_index integer NOT NULL DEFAULT 0 CHECK(batch_index >= 0),
  attempt_index integer NOT NULL DEFAULT 0 CHECK(attempt_index >= 0),
  run_id text REFERENCES pipeline_run(id),
  video_ref text,
  model_id text NOT NULL,
  usage_source text NOT NULL CHECK(usage_source IN ('cli_receipt','provider_receipt','pipeline_run_aggregate')),
  usage_status text NOT NULL CHECK(usage_status IN ('measured','unavailable')),
  outcome text NOT NULL CHECK(outcome IN ('valid','invalid','failed','unknown')),
  input_tokens bigint CHECK(input_tokens >= 0),
  cached_input_tokens bigint CHECK(cached_input_tokens >= 0),
  cache_write_input_tokens bigint CHECK(cache_write_input_tokens >= 0),
  output_tokens bigint CHECK(output_tokens >= 0),
  reasoning_output_tokens bigint CHECK(reasoning_output_tokens >= 0),
  total_tokens bigint GENERATED ALWAYS AS (input_tokens + output_tokens) STORED,
  elapsed_ms numeric(18,3) CHECK(elapsed_ms >= 0),
  completed_at timestamptz,
  source_path text NOT NULL,
  payload_sha256 text NOT NULL CHECK(payload_sha256 ~ '^[a-f0-9]{64}$'),
  raw_usage_snapshot jsonb NOT NULL CHECK(jsonb_typeof(raw_usage_snapshot)='object'),
  metadata_snapshot jsonb NOT NULL CHECK(jsonb_typeof(metadata_snapshot)='object'),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  CHECK(cached_input_tokens IS NULL OR (input_tokens IS NOT NULL AND cached_input_tokens <= input_tokens)),
  CHECK(reasoning_output_tokens IS NULL OR (output_tokens IS NOT NULL AND reasoning_output_tokens <= output_tokens)),
  CHECK((usage_status='measured' AND input_tokens IS NOT NULL AND output_tokens IS NOT NULL)
     OR (usage_status='unavailable' AND input_tokens IS NULL AND output_tokens IS NULL
         AND cached_input_tokens IS NULL AND reasoning_output_tokens IS NULL AND cache_write_input_tokens IS NULL)),
  UNIQUE(experiment_key,condition_key,repeat_index,batch_index,attempt_index,usage_source)
);
CREATE INDEX IF NOT EXISTS model_call_usage_run_idx ON model_call_usage(run_id);
CREATE INDEX IF NOT EXISTS model_call_usage_round_idx ON model_call_usage(experiment_key,condition_key,repeat_index);
COMMENT ON TABLE model_call_usage IS 'Append-only token receipts per actual call attempt. Reused results do not create another charged call. Aggregate historical runs remain explicitly marked.';
COMMENT ON COLUMN model_call_usage.cached_input_tokens IS 'Subset of input_tokens; never add cached tokens to total_tokens.';
COMMENT ON COLUMN model_call_usage.total_tokens IS 'input_tokens + output_tokens; NULL when usage is unavailable. Monetary cost is not inferred.';
CREATE OR REPLACE FUNCTION guard_model_call_usage_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'model_call_usage is append-only; preserve original receipts'; END $$;
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='model_call_usage'::regclass AND tgname='model_call_usage_append_only') THEN
  CREATE TRIGGER model_call_usage_append_only BEFORE UPDATE OR DELETE ON model_call_usage FOR EACH ROW EXECUTE FUNCTION guard_model_call_usage_append_only();
 END IF;
END $$;
CREATE OR REPLACE VIEW model_usage_by_round AS
SELECT experiment_key,condition_key,repeat_index,model_id,usage_source,
 count(*) AS recorded_attempts,
 count(*) FILTER(WHERE usage_status='measured') AS measured_attempts,
 count(*) FILTER(WHERE usage_status='unavailable') AS unavailable_attempts,
 count(*) FILTER(WHERE outcome='valid') AS valid_attempts,
 count(*) FILTER(WHERE outcome IN ('invalid','failed')) AS unsuccessful_attempts,
 sum(input_tokens) AS measured_input_tokens,
 sum(cached_input_tokens) AS measured_cached_input_tokens,
 sum(output_tokens) AS measured_output_tokens,
 sum(total_tokens) AS measured_total_tokens,
 CASE WHEN count(*) FILTER(WHERE usage_status='unavailable')=0 THEN sum(total_tokens) END AS complete_total_tokens,
 sum(elapsed_ms) AS sum_attempt_elapsed_ms
FROM model_call_usage u
WHERE NOT EXISTS(SELECT 1 FROM model_call_usage newer WHERE newer.metadata_snapshot->>'supersedes_usage_id'=u.id)
GROUP BY experiment_key,condition_key,repeat_index,model_id,usage_source;
COMMIT;
