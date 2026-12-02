-- Online registrations and versioned acknowledgements are separate from paper records.
CREATE TABLE app_service.participation_document (
  campaign_id text NOT NULL,
  version text NOT NULL,
  items text[] NOT NULL CHECK (cardinality(items) > 0),
  active boolean NOT NULL DEFAULT false,
  PRIMARY KEY (campaign_id, version)
);
CREATE UNIQUE INDEX participation_one_active_document ON app_service.participation_document(campaign_id) WHERE active;
CREATE TABLE app_service.participation_registration (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  campaign_id text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (user_id, campaign_id)
);
CREATE TABLE app_service.participation_pledge (
  id uuid PRIMARY KEY,
  registration_id uuid NOT NULL REFERENCES app_service.participation_registration(id) ON DELETE CASCADE,
  document_version text NOT NULL,
  document_sha256 char(64) NOT NULL,
  items text[] NOT NULL,
  checked boolean[] NOT NULL,
  client_event_id uuid NOT NULL,
  received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK (cardinality(items) > 0 AND cardinality(items)=cardinality(checked)),
  UNIQUE (registration_id, document_version),
  UNIQUE (registration_id, client_event_id)
);
