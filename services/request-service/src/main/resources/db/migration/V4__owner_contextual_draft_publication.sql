-- Additive, bounded metadata publication. No historical/media/label rows are rewritten.
CREATE TABLE robotable_service.draft_authorization (
 id uuid PRIMARY KEY, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 input_id uuid NOT NULL REFERENCES robotable_service.media_input(id), owner_id text NOT NULL,
 publisher_id text NOT NULL, source_sha256 char(64) NOT NULL, idempotency_key varchar(128) NOT NULL,
 payload_sha256 char(64) NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 expires_at timestamptz NOT NULL, revoked_at timestamptz,
 UNIQUE(owner_id,request_id,idempotency_key), UNIQUE(id,request_id,owner_id,input_id,source_sha256)
);
CREATE TABLE robotable_service.draft_publication (
 id uuid PRIMARY KEY, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 authorization_id uuid NOT NULL, owner_id text NOT NULL, input_id uuid NOT NULL,
 source_sha256 char(64) NOT NULL, research_draft_id uuid NOT NULL REFERENCES robotable_service.research_draft(id),
 source_revision bigint NOT NULL CHECK(source_revision>0), source_artifact_sha256 char(64) NOT NULL,
 publisher_id text NOT NULL, idempotency_key varchar(128) NOT NULL, operation_sha256 char(64) NOT NULL,
 revision bigint NOT NULL CHECK(revision>0), published_at timestamptz NOT NULL,
 payload_json text NOT NULL, projection_sha256 char(64) NOT NULL CHECK(projection_sha256 ~ '^[a-f0-9]{64}$'),
 projection_bytes integer NOT NULL CHECK(projection_bytes>0 AND projection_bytes<=262144),
 CHECK(octet_length(payload_json)=projection_bytes), UNIQUE(publisher_id,idempotency_key),
 UNIQUE(request_id,revision), UNIQUE(id,request_id,revision),
 FOREIGN KEY(authorization_id,request_id,owner_id,input_id,source_sha256)
 REFERENCES robotable_service.draft_authorization(id,request_id,owner_id,input_id,source_sha256)
);
CREATE TABLE robotable_service.draft_publication_head (
 request_id uuid PRIMARY KEY REFERENCES robotable_service.request(id), publication_id uuid NOT NULL,
 revision bigint NOT NULL,
 FOREIGN KEY(publication_id,request_id,revision) REFERENCES robotable_service.draft_publication(id,request_id,revision)
);
