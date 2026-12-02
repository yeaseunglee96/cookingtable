-- Owner control event only. Existing publications, media and research evidence are preserved.
CREATE TABLE robotable_service.draft_authorization_revocation (
 id uuid PRIMARY KEY, request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 owner_id text NOT NULL, idempotency_key varchar(128) NOT NULL,
 revoked_at timestamptz NOT NULL, revoked_authorization_count integer NOT NULL CHECK(revoked_authorization_count>=0),
 UNIQUE(owner_id,request_id,idempotency_key)
);
