SET search_path=recipe_pilot,public;
-- Per condition and repeat, including unsuccessful charged attempts.
SELECT * FROM model_usage_by_round
ORDER BY experiment_key,condition_key,repeat_index,model_id,usage_source;
-- Actual calls only: exclude historical run aggregates to avoid double counting.
SELECT experiment_key,condition_key,repeat_index,batch_index,attempt_index,
       outcome,usage_status,input_tokens,cached_input_tokens,output_tokens,total_tokens
FROM model_call_usage WHERE usage_source <> 'pipeline_run_aggregate'
ORDER BY experiment_key,condition_key,repeat_index,batch_index,attempt_index;
-- Legacy pipeline-run fields already contain run-level totals.
SELECT id,stage,model_id,vlm_calls,input_tokens,output_tokens,
       input_tokens+output_tokens AS total_tokens
FROM pipeline_run WHERE input_tokens IS NOT NULL OR output_tokens IS NOT NULL
ORDER BY started_at;
