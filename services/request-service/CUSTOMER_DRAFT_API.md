# Task221: explicit owner permission and separate contextual draft publication

Actual local profile: loopback `http://127.0.0.1:8000`, synthetic local identity, existing exact consumer origin `http://127.0.0.1:19008`. This domain is separate from `robotable.media-analysis.v1`, recipe examples, internal RESEARCH storage and model execution. Outside local-fixture, access remains denied. The service never starts labeling/model calls when granting, publishing or reading a draft.

## Exact routes

| Route | Role | Body/result |
|---|---|---|
| `GET /api/v1/requests/{id}/contextual-draft` | CUSTOMER owner | Exact `robotable.customer-contextual-draft.v1` envelope, raw canonical validated JSON bytes/ETag |
| `POST /api/v1/requests/{id}/contextual-draft-authorizations` | CUSTOMER owner | `{expected_input_ref, expected_source_sha256}`, required Idempotency-Key; HTTP200 create/replay |
| `POST /api/v1/research/drafts/{draft_id}/publications` | RESEARCH authorized publisher | Seven explicit source/grant/revision fields below; required Idempotency-Key; HTTP200 create/replay |

Capabilities include `contextual_draft_publication_enabled:true` only in this implemented application version. Existing request/result/artifact and input limits remain unchanged. No RESEARCH/WORKER/OPS credential belongs in the customer UI. No new origin/proxy/network policy was added.

## Owner authorization

An owner grant is an explicit informed CUSTOMER action, never an automatic consequence of upload/create/read. The server resolves the actual request owner/input in PostgreSQL, requires a succeeded real-media request, finalized retained owner bytes, hash/size integrity and duration>0<=60s/size<=32MiB. A client cannot supply owner_id or a research draft ID. Research ownership or a matching file hash alone grants no customer publication authority.

The grant is tied to request/input/source/owner and the fixed local publisher `researcher`, valid15 minutes by PostgreSQL clock. It grants publication only, not media/model processing. Response:

```json
{"authorization_id":"<uuid>","expires_at":"<DB-clock UTC>","scope":"contextual-draft-publication-only","replayed":false}
```

Same owner/request/key/body replays the original ID/expiry, including after expiry. It never extends TTL. Same key/different body409. A new explicit key can issue a new grant while preserving old rows. If nothing was published and no unexpired grant remains, owner GET returns not_published/not_bound; an active grant returns awaiting_publication. Existing published content remains readable after grant/acquisition expiry. Reading verified retained source for metadata publication does not authorize a new worker claim or extend media TTL. No grant revocation HTTP route is implemented initially; reserved revoked_at is checked by the server but must not be presented as an available user action.

## Publisher and immutable lineage

Exact POST body:

```json
{"authorization_id":"<uuid>","request_id":"<uuid>","expected_source_input_ref":"media:<uuid>","expected_source_sha256":"<video SHA256>","expected_source_artifact_sha256":"<native draft artifact SHA256>","expected_source_revision":1,"expected_publication_revision":0}
```

The publisher must own the immutable RESEARCH draft and be the grant's authorized publisher. The grant must match the actual request owner/input/source and remain unexpired/unrevoked at the final DB-clock publication fence. Complete1fps coverage, source video duration/hash, native artifact pointer SHA and import revision must match. Initial expected_publication_revision is0; later calls CAS the current revision. Conflict409 rolls back the new publication and head together. Replay preserves the original receipt, even if a newer head exists.

`provenance.source_revision` means the immutable RESEARCH registry import revision of the native artifact pointer. It does not invent a revision counter in an original native file. Explicit adapter: provenance.kind exactly `robotable.contextual-label-draft.v1` or the previously documented producer kind `agy-contextual-label-v1` maps to the native v1 schema. Event kind `agy-event-first-v2` is rejected; there is no silent alias or event-to-label conversion. Native artifact references are producer-reported hash identities, not independent service verification of private source files or semantic truth. Labels/descriptions are copied unchanged from validated stored transport; unknown provider identity/usage stays null and human/independent-quality flags stay false.

Partial/unpublished research labels and identifiers never become CUSTOMER content. A107s draft cannot match a<=60s owned media source and cannot become an input_ref. Existing research107/38 records remain internal unless an independently valid owner/source/grant/publication chain is established.

Publisher receipt:

```json
{"publication_id":"<uuid>","request_id":"<uuid>","revision":1,"published_at":"<DB-clock UTC>","projection_sha256":"<canonical public envelope SHA256>","projection_bytes":1234,"replayed":false}
```

## Public projection and durability

The exact Task217 shape is produced: source input_ref/hash/bytes/duration/1fps; native schema/artifact SHA/import revision; explicit unreviewed/unknown trust; complete sample coverage; original sample index/frame SHA/target time/original PTS seconds/English label/description. Original integer PTS/image-read receipts remain internal. No conversation/session/PID/path/transcript/prompt/quantity/raw worker JSON is published.

Canonical public JSON is a durable PostgreSQL document, bounded256KiB, with exact UTF-8 bytes/SHA and metadata/head committed in one transaction. No extra files are placed in the media artifact namespace, so media reconciliation sees no new orphans. Media artifact1MiB/input32MiB are separate limits. The stored public JSON is recursively re-parsed, domain/privacy validated and required to equal its canonical serialization before returning the original bytes; missing primitive fields cannot silently become false/zero. Unknown private fields, even with a recomputed stored SHA, yield unavailable/artifact_unavailable with no labels. The ETag hashes exact response bytes; no new CORS exposure rule was required.

Owner-only not_published envelope has null draft/publication ID/revision/time and reason not_bound or awaiting_publication. Published has complete draft/reason:null. Integrity failure is unavailable/artifact_unavailable with only already-owned publication metadata. Initial service does not invent failed/withdrawn transitions or expose partial labels. Different/unknown owner404; wrong role403; unauthenticated401.

Local bounds:16 grants/request,256 total grants;50 immutable publication revisions/request,256 total publications;16KiB POST bodies,256KiB canonical projection;60 samples, label200 and description2000 characters. A metadata advisory lock serializes quota/idempotency writes. This is a bounded local prototype, not an indefinitely streaming or hostile-host production authorization service. Capacity413 preserves records; no automatic purge/delete/retry/renew.

## Validation and current readiness

CustomerDraftIntegrationTest7/0/0,20.64s after canonical required-field guard. Actual isolated PostgreSQL/HTTP/ffmpeg media byte lineage verifies owner/grant/roles/replay, identical source bytes with different owners, native hash/import/CAS mismatches, expiry, partial/eventv2/107metadata rejection, concurrent four-way CAS(one200/three409), unknown private nested fields and missing trust flags with recomputed SHA, same-DB recovery and additive V3 seeded-row upgrade. Synthetic labels and zero timing fields in the test media manifest are structural fixtures, not actual AI labels or worker timing measurements. The earlier7test run20.68s preceded the additional canonical guard; it is not14 distinct tests.

Actual V4 rollout preserved all20 pre-existing table row hashes and43 file hashes, same PostgreSQL postmaster start2026-10-26T13:02:13.240508Z. Three new tables started empty. Actual owner aa770 GET200 not_published/not_bound, Bob404, capabilitytrue. No grant or new worker/model job was created by service readiness checks. Full real-source AI publication is a separate acceptance step; the isolated synthetic example IDs are not live service IDs. Existing actual media result904bytes/SHA530c810... and original bc6 failed evidence remain separate and unchanged.

No merge/EC2/deployment/CI change, production auth/storage, new model/agy/paid invocation or existing label/research DB overwrite.
