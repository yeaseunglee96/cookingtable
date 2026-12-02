# Task218: preserve evidence and distinguish service failures

The actual B2C request `bc6abbf8-9466-4cfc-8534-5fd7db4229e0` decoded96 frames/1179648 RGB bytes from the known4s synthetic development source. Its preserved private worker receipt records `service_http_503` after publish progress. The old worker mapped this to `media_decode_failed`. The original IOException was not retained, so the exact historical cause remains unconfirmed. The staging directory's observed creation time matched the later Task214 app constructor; a missing staging directory is consistent with stage/reconciliation503, but is not proof of its deletion cause. The original failed row/attempt and private receipt are unchanged.

## Safe recovery

ArtifactStore recreates a missing `staged` child only during an explicit stage write and only beneath the original existing configured root. Health/list/read do not recreate it. A replaced root/directory alias, symlink/junction escape or file in place of a directory is rejected. Existing artifact IDs use CREATE_NEW and are never overwritten; conflicts409, other stage/publish IO failures503. A failed partial write is retained as evidence, not silently removed. Published bytes still require exact size/SHA and the normal fenced publication transition.

This preserves the existing trusted local filesystem assumption. Directory realpath checks do not constitute an OS sandbox against a hostile local process changing paths between checks and writes. There is no automatic failed-job retry or deletion/purge. A missing configured root after startup is not recreated. Initial startup still requires explicit configured service storage and creates expected directories as before; existing DB artifact reconciliation remains separate.

## Read-only health and private diagnostics

`GET /api/healthz` adds `artifact_storage`:

```json
{"status":"ready","probe_scope":"metadata-only; no allocation/write test or DB/artifact consistency proof","directories":{"staged":{"directory_present":true,"os_reports_writable":true},"published":{"directory_present":true,"os_reports_writable":true}},"checked_at":"<UTC instant>","last_failure":null}
```

If either directory check fails or OS reports unwritable, artifact_storage.status is degraded and top-level health.status is degraded (HTTP200). This is metadata observation, not proof of free disk, actual write allocation, full DB integrity or media success. Supervisor configured/active and next-poll-only live_worker_connected keep their separate definitions.

Historical last_failure contains only operation/code/at, never filesystem paths or request/owner/artifact IDs. After recovery status may be ready while historical failure remains. Private server warning logs correlate artifact UUID/operation and a safe reason (`conflict`, `access_denied`, `missing_path`, `filesystem_io`) without raw exception messages/stack traces containing paths. Original historical exceptions cannot be reconstructed by these new logs.

## Fenced worker errors

Existing WORKER-only `POST /internal/v1/attempts/{id}/fail?lease_epoch=N&code=...` adds:

| Code | Retryable | Use |
|---|---|---|
| service_operation_failed | true | Service5xx or transport failure after claim; not a measured media decode failure |
| worker_service_rejected | false | Service4xx after claim, requires authorization/contract review |

The same active attempt/epoch/worker/lease fences apply. Genuine media probe/decode/resource-limit codes remain unchanged. No raw worker diagnostics enter CUSTOMER/OPS DTOs. Client retries remain explicit, never automatic. The worker owner supplies and reviews their own implementation/pin; service support for these codes does not assert that an old pinned worker emits them.

## Focused validation

ArtifactRecoveryTest:5/0/0,15.48s. Actual filesystem checks: missing staging recovery preserves existing published SHA/bytes; health GET does not repair; blocking file preserved; same UUID conflict preserves original; actual Windows junction writes cannot escape root. Actual isolated PostgreSQL/HTTP checks: role403, new exact failure codes/retryability, late-stage fencing409, degraded public health without private path and successful stage/complete recovery.

The initial test run4checks passed and one assertion failed: completing a nonexistent artifact returns404 before an attempt check. The test was corrected to submit an actual late stage write and verify fencing409; no service ownership/security rule was weakened. The subsequent full focused5test run passed. This is filesystem/service validation, not a model benchmark or fresh semantic quality claim.

## Reviewed worker supplement and actual acceptance

The model owner supplied commit fd8f662bda0d24011314956113470c4e205b884a. This Task218 branch adopts the disjoint worker code with exact SHA `fcdae8e146156c3ce2577718245881cca91bb35055fe5e5f583018bc94be439a`, unchanged dependency `abd9f19bfa6ed531209ac298f989c0a982957309dff02866ee5d952804fe44a8`. Typed service failures cover response entry/read/close, HTTP5xx/transport versus4xx/protocol rejection, and fenced failure reporting without automatic retries or masking the original cause. Genuine media/resource/integrity failures remain distinct. Owner14checks passed; the5 changed failure tests were also run in this adopted worktree (0.624s). This repeats those5 checks, not19 independent tests.

Exactly one B2C browser phase1 positive request `aa770a64-64a8-48f0-98f2-85d21b999db0` used the old reviewed d292 worker: actual4s generated source,96frames, published904bytes SHA `530c810d8dcc9a43f001ce74a44a29438203fa129d31124258e5ea73713a99e3`, owner GET and other-owner404. Original bc6 remained failed. Phase2 switched only the owned app configuration to the new fcdae code after that case was terminal;20table/43file hashes and PG start were preserved. New pin was configured with zero launches at readiness, and owner904bytes/SHA/other404 were read back. Do not call phase1 success a fresh fcdae media E2E or a performance improvement. No second B2C case was inferred from the pin switch.
