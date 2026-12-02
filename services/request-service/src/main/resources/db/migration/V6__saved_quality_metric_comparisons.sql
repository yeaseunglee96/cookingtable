-- Append-only metadata for existing stable research runs. No group/run identities are created or rebound.
CREATE TABLE robotable_service.research_metric_comparison (
 observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 pair_index integer NOT NULL CHECK(pair_index>=0 AND pair_index<64),
 campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 left_run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 right_run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 payload_json text NOT NULL CHECK(octet_length(payload_json)<=16384),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(observation_id,pair_index), CHECK(left_run_id<>right_run_id)
);
