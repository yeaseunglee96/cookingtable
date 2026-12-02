# Task228: OPS contextual publication metadata

This extends the existing OPS-only `GET /ops/v1/runtime?limit=50`: each recent request has `contextual_publication`. Missing/null means unsupported/unknown in older instances. No new endpoint or proxy expansion. The implementation is validated in isolation and is not yet adopted on shared8000 while native35/Task225 integration is active.

The closed record `CustomerDrafts.OpsPublication` and OpenAPI1.6 `OpsContextualPublication` define these13 keys:

```json
{"schema_version":"robotable.ops-contextual-publication.v1","availability":"not_published","publication_id":null,"publication_revision":null,"published_at":null,"source_draft_revision":null,"source_artifact_sha256":null,"source_input_sha256":null,"sample_count":null,"projection_sha256":null,"projection_size_bytes":null,"source_kind":null,"human_reviewed":null}
```

`availability` is `not_published`, `published` or `unavailable`. A published record has actual UUID, positive publication/source revision, PostgreSQL UTC published_at, native/source SHA256, sample count and SHA256/byte length of the exact canonical CUSTOMER public View bytes. `source_kind` is `existing_research_draft`, `human_reviewed:false`. These values are not media artifact metadata, new inference, actual provider identity, recipe output or independent quality evaluation. An unpublished or invalid projection returns all detail fields null. No grant existence/expiry/revocation/ID is exposed: both customer not_bound and awaiting_publication map to not_published.

The observer reuses the existing byte hash/size, closed recursive schema, canonical round-trip, DB timestamp and source/publication lineage checks, then creates the explicit metadata record. It never serializes labels/descriptions/frames/PTS, raw receipts/prompts, owner/grant IDs, private paths or credentials. Internal request owner lookup is local DB resolution, not a customer HTTP request or stored customer credential. Corrupt content yields unavailable with null metadata; it is not claimed published based on DB head presence alone.

Publication revision and published_at are independent from media request revision/updated_at. A dashboard must refresh this nested record even when media revision is unchanged. The enclosing observed_at is a runtime polling DB clock, not a cross-domain atomic snapshot, worker heartbeat or provider timing. A concurrent publication can appear after that clock was read. No accepted-to-AI-publication SLA is defined; original research predates customer upload and consent is a separate explicit action. Existing global300s media throughput/state counts and the recent50 list's bounded scope are unchanged.

Focused OpsContextualPublicationIntegrationTest3/0/0/0,18.08s: actual isolated PostgreSQL/role HTTP with an existing generated2s media fixture and synthetic structural labels. Checks OPS-only access/other roles403/unauth401, no consent leakage, exact published metadata and canonical bytes, same media revision with publication1→2, unchanged media counts, unknown private fields and missing trust flag rejected even after stored hash recalculation, restored canonical metadata and same-DB recovery. Customer cross-owner404 and original media result bytes remain. This is integration/security evidence; labels are not AI output and18.08s is total suite wall, not request/model latency. No live supervisor/model/paid calls.

No migration is required. No live rollout, merge, deployment, EC2, CI or network change has occurred for this task. The shared source-pinned Task223 and226 readers remain distinct and unchanged.
