-- Additive research metadata only. No media-input limit or historical label table is changed.
CREATE TABLE robotable_service.research_campaign (
 id uuid PRIMARY KEY, owner_id text NOT NULL, campaign_key varchar(128) NOT NULL,
 question text NOT NULL, why_text text NOT NULL, stage text NOT NULL, status varchar(64) NOT NULL,
 latest_result text NOT NULL, next_attempt text NOT NULL, current_task_key varchar(64) NOT NULL,
 revision bigint NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(owner_id,campaign_key)
);
CREATE TABLE robotable_service.research_observation (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 idempotency_key varchar(128) NOT NULL, payload_sha256 char(64) NOT NULL,
 source_updated_at timestamptz, payload_json text NOT NULL CHECK(octet_length(payload_json)<=262144),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(campaign_id,idempotency_key)
);
CREATE TABLE robotable_service.research_hypothesis (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 statement_sha256 char(64) NOT NULL, statement text NOT NULL, observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 UNIQUE(campaign_id,statement_sha256)
);
CREATE TABLE robotable_service.research_method (
 method_key char(64) PRIMARY KEY, name text NOT NULL, config_json text,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE robotable_service.research_comparison_group (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 group_key varchar(128) NOT NULL, condition_fingerprint char(64) NOT NULL,
 conditions_json text NOT NULL, comparison_eligible boolean NOT NULL, UNIQUE(campaign_id,group_key)
);
CREATE TABLE robotable_service.research_run (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 group_id uuid NOT NULL REFERENCES robotable_service.research_comparison_group(id), run_key varchar(128) NOT NULL,
 method_key char(64) NOT NULL REFERENCES robotable_service.research_method(method_key),
 state varchar(96) NOT NULL, source_updated_at timestamptz, last_observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 UNIQUE(campaign_id,run_key)
);
CREATE TABLE robotable_service.research_version (
 id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 kind varchar(32) NOT NULL, sha varchar(64) NOT NULL, UNIQUE(run_id,kind,sha)
);
CREATE TABLE robotable_service.research_metric (
 id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 metric_name varchar(64) NOT NULL, value double precision, unit varchar(64) NOT NULL,
 scope text NOT NULL, population_size bigint, UNIQUE(run_id,observation_id,metric_name)
);
CREATE TABLE robotable_service.research_usage (
 id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 semantics varchar(32) NOT NULL, payload_json text NOT NULL, UNIQUE(run_id,observation_id)
);
CREATE TABLE robotable_service.research_status_event (
 id bigserial PRIMARY KEY, run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 reported_state varchar(96) NOT NULL, source_updated_at timestamptz,
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(run_id,observation_id)
);
CREATE TABLE robotable_service.research_evidence (
 id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES robotable_service.research_run(id),
 observation_id uuid NOT NULL REFERENCES robotable_service.research_observation(id),
 kind varchar(64) NOT NULL, sha256 char(64) NOT NULL, UNIQUE(run_id,observation_id,kind,sha256)
);
CREATE TABLE robotable_service.research_feedback (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 author_id text NOT NULL, idempotency_key varchar(128) NOT NULL, payload_sha256 char(64) NOT NULL,
 payload_json text NOT NULL CHECK(octet_length(payload_json)<=16384),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(campaign_id,author_id,idempotency_key)
);
CREATE TABLE robotable_service.research_draft (
 id uuid PRIMARY KEY, campaign_id uuid NOT NULL REFERENCES robotable_service.research_campaign(id),
 owner_id text NOT NULL, idempotency_key varchar(128) NOT NULL, payload_sha256 char(64) NOT NULL,
 source_sha256 char(64) NOT NULL, revision bigint NOT NULL, payload_json text NOT NULL CHECK(octet_length(payload_json)<=1048576),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(campaign_id,owner_id,idempotency_key),
 UNIQUE(campaign_id,source_sha256,revision)
);
