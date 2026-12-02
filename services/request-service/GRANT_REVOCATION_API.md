# Task223: explicit future-publication permission revocation

Local-only CUSTOMER action, separate from request cancel, model execution and content withdrawal. Existing grant/publication DTOs and media results are unchanged.

`POST /api/v1/requests/{request_id}/contextual-draft-authorizations/revoke`, JSON body `{}`, required `Idempotency-Key`. HTTP200:

```json
{"request_id":"<owned UUID>","scope":"future-publications-only","revoked_at":"<PostgreSQL UTC>","revoked_authorization_count":1,"existing_publication_affected":false,"replayed":false}
```

The server resolves the actual request owner and marks all currently active, unrevoked grants for that request revoked. Unknown/other owner404, wrong role403, unauthenticated401. Body is a closed empty record: owner_id or other fields are400; null422; existing16KiB request limit applies. The capability `contextual_draft_authorization_revocation_enabled:true` appears only in the implemented application. Existing exact origin/headers/loopback/profile/roles remain unchanged.

Same owner/request/key replays the original timestamp/count. It does not revoke a later grant issued after new explicit consent. A new explicit revoke action needs a new key, and owner GET is the authoritative current view. A no-op revoke is200/count0 and is recorded; it is not a new grant or proof that future consent is impossible. Expired grants need no update to block publication. No grants are renewed automatically.

Grant, publisher and revoke share the same transaction lock order. If revocation commits first, later publication permission check fails410. If publication commits first, that existing publication remains readable and revocation stops future publication only. The response never claims it removed already-published labels, deleted media or stopped a worker/model. No withdrawal API is introduced here.

V5 adds only draft_authorization_revocation audit records. Existing grant revoked_at changes are authorized business state transitions; original grant identity/expiry and prior receipts remain. Existing public documents/heads, media artifacts, research/label evidence are not changed or deleted. Local audit capacity4096;413 occurs before mutation and must be shown as failure. This remains a bounded local prototype, not production consent/compliance infrastructure.

Focused GrantRevocationIntegrationTest4/0/0,19.24s: actual isolated PostgreSQL/HTTP verifies owner/roles/revoke-all/replay, new explicit grant surviving an old revoke replay, no-op audit, simultaneous publish/revoke with one serial outcome, existing published bytes/media result preservation, unknown field rejection and same-DB recovery. Synthetic labels are fixtures, not fresh AI or actual model timing. Existing Task221 fixture setup uses actual ffmpeg/upload/probe/decode byte lineage; no new live supervisor/model call.

Actual rollout: app12280, V5 one empty table, all23 prior table hashes/43 files/PostgreSQL start preserved, same fcdae/abd9 worker pins. Readiness only queried health/capabilities and created no grant/revoke/media/model action. B2C explicit owner UX validation is tracked separately. Task221 source reading remains byte-identical in service_publication_221_reader while the isolated implementation worktree is reused on the223 branch to avoid another large Git index.

No merge, EC2, deployment, CI/network change, arbitrary URL/path input or new paid/model/agy request.
