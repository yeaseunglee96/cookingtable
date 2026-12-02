# Request service — Task S15P31E109-209

Task209 established the persisted fixture lifecycle. **Task210 adds actual owner file upload/finalize, bounded CPU media processing and verified media-only publication.** Synthetic local identities remain explicit; production authentication, semantic recipe/model output, GPU, EC2 and CI/CD are not implemented. Read [MEDIA_API.md](MEDIA_API.md) for the current contract and automatic local orchestration. The sections below preserve the original fixture path and its validation scope.

## Build and run

Java 17 (inspected Temurin17.0.18); Spring Boot4.1.2; Maven3.9.11 wrapper. Boot4.1 requires Java17+ and Maven3.6.3+ per [official requirements](https://docs.spring.io/spring-boot/system-requirements.html). JUnit starts real PostgreSQL16.13 via Zonky2.2.2 in a new temporary cluster, chooses free ports, explicitly enables fsync and synchronous_commit, and stops its own cluster. Docker and existing label DB are not used. Initial build downloads dependencies/native binaries from Maven Central.

```powershell
.\mvnw.cmd test
.\mvnw.cmd package
# Foreground loopback fixture: new disposable cluster/database and temporary artifact directory
.\mvnw.cmd test-compile exec:java '-Dexec.mainClass=com.robotable.service.LocalFixture' '-Dexec.classpathScope=test'
```

Fixture API: `http://127.0.0.1:8000`. Basic users `alice`, `bob`, `worker`, `ops` have public fixture passwords `fixture-<username>`; their roles are CUSTOMER/CUSTOMER/WORKER/OPS. These are intentionally synthetic identities, never team credentials. Only explicit `local-fixture` enables this adapter; other profiles deny all HTTP access. Wildcard/non-loopback binding is refused. The foreground harness has no auto-worker: worker operations below must be called explicitly. Ctrl+C stops it; its random temporary directory is not a production backup.

A packaged jar requires an explicitly new dedicated PostgreSQL database, `SERVICE_DB_URL`, `SERVICE_DB_USER`, `SERVICE_DB_PASSWORD`, `SERVICE_ARTIFACT_ROOT` and `--spring.profiles.active=local-fixture`. Database name must start `robotable_service_`; `task209_` test databases are accepted only under `local-fixture` (never with `prod-jwt`, S15P31E109-289). Any database containing `recipe_pilot` is refused before migration. Do not point it to a label/research DB. Production auth is future work, so the jar is not deployment-ready.

**Server rehearsal (S15P31E109-289):** with the `prod-jwt` profile from S15P31E109-283, [deploy/README.md](deploy/README.md) gives the k15e109 run order (jar, systemd unit, env file, PostgreSQL account, migrations, health, logs, rollback) and [deploy/NGINX_REQUEST.md](deploy/NGINX_REQUEST.md) the Nginx request. Worker, ops and research paths stay closed under `prod-jwt`, so the server accepts uploads and requests but does not run analysis yet.

## Consumer contract implemented locally

`openapi.json` documents exact paths. Customer auth derives owner from principal; client-supplied actor fields are rejected. Unknown properties are errors. Cross-owner resources return404; roles cannot cross customer/worker/ops boundaries. Opaque UUIDs are identifiers, never authorization tokens.

| Operation | Path | Body / headers |
| --- | --- | --- |
| capabilities | GET `/api/v1/capabilities` | Actual local-file limits and separate fixture references |
| register | POST `/api/v1/requests` | `{"input_ref":"fixture:sample-v1"}`, `Idempotency-Key` |
| status | GET `/api/v1/requests/{request_id}` | Safe owner projection |
| result | GET `/api/v1/requests/{request_id}/result` | 409 until verified publication |
| download | GET `/api/v1/requests/{request_id}/artifacts/{artifact_id}` | Owner-checked bytes, no direct storage path |
| cancel / retry | POST `/api/v1/requests/{request_id}/cancel` or `/retry` | `Idempotency-Key`, no body |

Both `fixture:sample-v1` and `fixture:sample-v2` are supported synthetic finalized references. Task210 additionally accepts finalized owner-uploaded `media:<uuid>` references; external URLs are rejected. Keys match `[A-Za-z0-9._:-]{1,128}`. Registration is unique per actor+create key: same payload reuses request and returns201; different accepted payload returns409. Keys persist for the lifetime of this isolated DB; no expiry/cleanup. Retry/cancel keys are scoped to owner+request+operation; replay returns the current projection without another mutation. Retry retains public request ID and creates a new attempt only when explicitly claimed. No automatic paid retry.

State transitions: `queued -> running -> publishing -> succeeded`; active states may become `cancelled`; running/publishing may become `failed`; retryable failed requests explicitly return to queued. A claim on an expired active attempt creates a new fenced attempt; it is not a customer retry operation. Succeeded/cancelled requests are terminal. Completion/cancel serialize on the request row: exactly one wins. This is not exactly-once computation.

Projection schema_version `1.0`: request_id, state, monotonic revision, accepted_at, updated_at, observed_at, completed_at, allowed_actions, progress, stale, error, result. For historical fixture requests `progress` and `stale` are null. Actual media requests expose observed stage/counters and heartbeat freshness; see MEDIA_API.md. Unknown ETA is not fabricated. Result includes result_id/version/published_at/availability and allowlisted artifact metadata; no internal attempt/owner/lease/path/raw receipt/cost fields pass through. Error codes are safe and do not include provider exceptions. Fixture result bytes are synthetic. Task210 media result bytes are strict validated `robotable.media-analysis.v1`; recipe semantics remain unimplemented. Availability is currently available until external file loss; downloads reverify integrity and reconciliation reports loss. No expiry promise.

HTTP transport is local Basic without cookies or external subscriptions. The local-fixture profile permits only origin `http://127.0.0.1:19008` on `/api/v1/**`, GET/POST/OPTIONS and Authorization/Content-Type/Idempotency-Key headers. No cookies/allow-credentials, wildcard, localhost alias, other port, internal worker or ops CORS access. Browser production session/CSRF/CORS and native secure credential handling remain future integration choices with responsible owners. These local choices do not settle network/CI/CD policy.

## Worker fixture boundary and publication

Only WORKER may claim, heartbeat, stage bytes, fail or complete. Claims return distinct attempt_id/lease_epoch and fixture input_ref. Default lease60s; database clock is authoritative. Every mutation obtains the request row lock and checks current attempt, epoch, worker, active state and unexpired lease. Complete rechecks after file IO. Late receipts remain as existing evidence; they cannot update public success. Historical Task193 scoped names are not imported or rewritten.

1. POST `/internal/v1/requests/{request_id}/claim`.
2. POST `/internal/v1/attempts/{attempt_id}/heartbeat?lease_epoch=N` as needed.
3. POST `/internal/v1/attempts/{attempt_id}/artifacts?lease_epoch=N`, binary body, `X-Content-SHA256`. Maximum1MiB, generated file ID, fsynced staged file and SQL staged metadata. Hash mismatch400, oversize413. Stage increments revision and sets publishing.
4. POST `/internal/v1/attempts/{attempt_id}/complete?lease_epoch=N` with `{"artifact_id":"uuid"}`. Reverify hash+size, atomic same-filesystem move, recheck fence, publish metadata+attempt+request success in one SQL transaction. Same successful completion replays without revision change. Different artifact or stale epoch cannot overwrite success.
5. POST `/internal/v1/attempts/{attempt_id}/fail?lease_epoch=N` records a safe retryable processing_failed; raw producer error ingestion is future work.

SQL and filesystem are not one transaction. A move can survive SQL rollback: staged metadata plus a matching published file is `published_pending_db`; retry completion revalidates it. Cancellation/expired attempts never auto-promote leftover files. OPS GET `/ops/v1/reconciliation` is read-only: invalid_or_missing, published_pending_db, untracked_staged and untracked_published IDs. It does not delete, repair, republish or expose files. No automatic garbage collection. This validates process-restart/retry boundaries, not power-loss filesystem guarantees, remote object storage, distributed locks or real GPU worker recovery.

## Migration and recovery

Flyway V1 creates only the new `robotable_service` namespace in the dedicated DB and tracks history in public. Startup validates checksums; migration clean/baseline/repair are disabled/not called. `pipeline_run` remains the historical completed per-video/stage schema and is untouched. Strong request/attempt/artifact foreign keys and state checks apply; current-attempt relation is deferred for atomic logical restore.

Tests verify repeat startup/checksum validation; transactional migration failure followed by corrected retry in a separate new DB; service restart with preserved revision/result/bytes; and a **quiesced logical COPY snapshot** into four CSV tables plus artifact copies, restored into a new DB after V1. Restore checks row counts, success linkage and matching result bytes/hash. This is a local fixture recovery demonstration, not a production backup scheduler or RPO/RTO promise. It assumes writers are stopped; snapshot manifests, encrypted off-host backup, roles/permissions, concurrent file retention and production restore tooling remain future work.

## Timing and remaining boundaries

`accepted_at` is PostgreSQL clock_timestamp during request insertion, returned only after transaction commit. `published_at` is the successful SQL update after hash verification/file publication, visible after commit; it is not the exact physical commit timestamp. All Instant JSON timestamps use UTC. `observed_at` is API projection time. `updated_at` is public state change, not heartbeat. Local service duration may be derived only with this origin/transaction scope. Final shared E2E metric naming and submitted origin/clock remain OPEN; upload/submission duration, stage timings, RTF and historical normalized timing are separate. No throughput/resource measurements are fabricated.

No EC2 changes, push, commit, MR or merge were performed. Network/CI/CD belong to Jin Miri. Before any MR, read [Task209 code walkthrough](http://127.0.0.1:8766/read/S15P31E109-209); only a subsequent user instruction authorizes MR.
