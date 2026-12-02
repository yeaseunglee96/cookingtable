# Task210: actual local media processing

This extends Task209 in the same isolated worktree. Current mode is `local-media`, result kind `media-analysis-only`, domain `robotable.media-analysis.v1`, model_calls=0. A generated or development video is genuinely probed/decoded; it is not recipe analysis. The versioned OpenAPI and validation JSON contain exact real response examples. All paths use `http://127.0.0.1:8000`.

## Customer path

Only explicit local-fixture identities exist. Owner comes from authenticated principal; another owner receives404 for inputs, requests, results and artifacts. CUSTOMER cannot call internal/OPS; WORKER and OPS cannot use customer routes. No worker credential belongs in B2C.

1. POST `/api/v1/inputs`, multipart `file`, Content-Type video/mp4. Original filename is ignored. Response201: `{upload_id,state:"uploaded",sha256,size_bytes,expires_at,input_ref:null,media:null,probe_wall_s:null,finalize_wall_s:null}`.
2. POST `/api/v1/inputs/{upload_id}/finalize`, `{expected_sha256,expected_size_bytes}` from server response. Reverify exact retained bytes, actual bounded ffprobe, then return finalized descriptor with opaque `input_ref:"media:<uuid>"`, media/probe/finalize times. Repeated finalize preserves the reference. Probe metadata does not guarantee successful decode.
3. POST `/api/v1/requests`, `{input_ref}`, stable Idempotency-Key.201 on initial/replay; mismatched payload409. Owned unexpired finalized media required. Replay of existing request retains its identity even after input expiry.
4. GET owner status/result and artifact `access_url`.409 until publication. Cancel/retry use separate stable idempotency keys; only advertised allowed_actions. Explicit retry retains request UUID and next attempt increments epoch. Failed requests are never automatically retried.

Input max **33554432 bytes (32MiB)**; artifact max **1048576 bytes (1MiB)** separately. MP4 ISO ftyp brands, h264/mpeg4, one video, at most4 streams, duration<=60s, width<=1280,height<=720,fps<=60. Upload/probe concurrency1, ffprobe10s/64KiB output, threads1/file-only protocol/no external drefs. Oversize413, wrong MIME415, invalid media422, concurrent capacity429, not-finalized409, owner mismatch404, expired410. No external URL ingestion or source-path API.

Upload TTL600s; finalized TTL1800s, DB clock. Expiry rejects new use; it does not erase retained files. No DELETE/purge is implemented. Retained quotas64MiB/owner,256MiB/global,64 files, count expired records; physical orphans count toward global bounds. Aborting a browser upload does not promise server deletion. Published results have no TTL/purge promise and remain subject to integrity checks.

CORS remains exact origin `http://127.0.0.1:19008`, `/api/v1/**`, GET/POST/OPTIONS, Authorization/Content-Type/Idempotency-Key, no cookies. Internal/OPS routes have no browser CORS allowance. Consumers may use their explicit fixed same-origin loopback proxy; there is no network policy change.

## Observed result and durable boundary

Status schema_version1.0 retains revision/state/allowed_actions and adds processing_kind. Progress is null before observation, otherwise `{stage_code,completed_units,total_units,unit,as_of,eta_s:null,process_wall_s}`. Unknown total/ETA/time remains null. Observations are probe/decode/publish receipts, not inferred producer timestamps.

`result.analysis` contains only source{input_ref,sha256,size_bytes}, media{duration_s,width_px,height_px,video_codec,frame_rate}, decode{frames_decoded,output_bytes,output_sha256,first_pts_s,last_pts_s}, metrics{probe_wall_s,decode_wall_s,process_wall_s}, limits{max_wall_s:30,max_decode_frames:120,max_decode_span_s:5,threads:1}, schema_version/kind/model_calls. Decode is first<=5s/max120frames at64x64RGB24; it does not establish complete-video coverage. Missing PTS null; no synthesized timeline. `result.items[]` carries artifact_id/kind/media_type/display_name/size_bytes/access_url; it does NOT contain a customer artifact sha256 field. Exact published artifact SHA is in OPS measurements and worker provenance; source and decoded-byte SHA are distinct domain fields.

The stage endpoint verifies worker, attempt, epoch, active state, DB-clock lease, bytes/hash and strict recursive domain before storing bytes. Exact allowed keys at top/source/media/decode/metrics/limits, duplicate keys, trailing JSON and nonnumeric PTS are rejected. This is required because the original hash-verified JSON bytes are downloadable; projecting only status would leak unknown private fields through raw download. Fsync+hash+atomic move precede conditional fenced DB success, checked again under row lock. Cancellation or stale attempt cannot publish. Raw worker receipts/local paths never enter public artifacts.

## Local automatic worker

Explicit opt-in: local-fixture, loopback8000, reviewed script and dependency SHA pins, server-only worker password environment. Without these config fields supervisor health is disabled. One queued/expired-lease actual-media UUID is selected and dispatched via `--request-id`; no global queue watch. Code bytes are hash-verified then snapshotted into private run directory before execution. Runtime provides hashes/status, never paths/commands/passwords. One child, one claim, CPU threads1, worker30s, native output2MiB, supervisor45s descendant watchdog. This is bounded processing, not a hard OS RSS sandbox; JVM-Xmx512MiB is separate from native memory.

Before-claim/nonterminal exits back off2s then4s; the third unfinished start opens a circuit and stops launches until operator fixes configuration and restarts this owned service. Missing/pin-mismatched code, process-start/configuration failure or private retained capacity also block with safe health code. Original requests remain queued/active for honest recovery; no fake success/domain failure for configuration faults. Genuine worker-recorded failed/succeeded/cancelled rows end dispatch without retrying failed jobs. Expired queued inputs (or expired input with expired active lease) are safely terminalized as nonretryable input_expired under request row lock, preserving attempts/artifacts, so they cannot starve later work. Valid active leases remain untouched.

Private output start threshold128MiB, then block new launches; one bounded additional run may exceed threshold. No automatic file deletion. `worker_orchestration.configured/active/health/circuit_open/startup_failure_count/next_start_at` describe supervisor. Existing `live_worker_connected`/OPS worker_connected measures actual `/next` poll presence in last15s; explicit UUID dispatch does not poll next. Idle/false does not mean service capability absent. Check configured/active separately; never forge worker liveness.

## OPS-only read projection

GET `/ops/v1/runtime?limit=50`, OPS auth only. Existing fixed GET proxy is sufficient; no customer auth or new proxy route. Each request has measurements:null until a valid published media artifact, then flat probe_wall_s/decode_wall_s/process_wall_s (seconds), frames_decoded, source="validated-published-artifact", request_id, safe media/decode, artifact{artifact_id,sha256,size_bytes,media_type}, provenance{domain_schema,source{input_ref,sha256,size_bytes},validation}. Every read rechecks file hash/schema; corrupt bytes yield null+safe measurement_error. No raw receipt/source path/worker JSON.

Row source_updated_at equals DB updated_at; root instance_id is actual per-JVM random UUID, service_started_at is JVM start, database_started_at is pg_postmaster_start_time. Per-process identity is not permanent deployment identity. State counts aggregate all media requests; throughput uses all media publications in DB-clock half-open300s window independently of last50 detail rows. A completed request is one public UUID; retry attempts are not separate throughput completions. stage_observations are last300 DB receipts, not a complete history promise.

accepted_at=request insert clock, visible after commit. published_at=conditional success update after verified durable file, visible after commit; neither is an exact physical commit instant. Service E2E=published_at-accepted_at includes queue/retries/publication, excludes upload/finalize. Worker process includes integrity verification/probe/bounded decode/recheck and monitor overhead, excludes queue/download/upload/finalize/publication. Native probe/decode stages are measured durations. OS cache not flushed; no production latency/SLA/quality claim. Total/ETA unmeasured=null.

## Persistence, verification and reading

V1 remains unchanged. Additive V2 adds input/progress/attempt-heartbeat/artifact-kind and observations. Existing dedicated DB/IDs/root retained during rollout; do not relaunch LocalFixture because it creates a new temporary cluster/root. Never target research/label DB; startup guards refuse known label namespace. Quiesce own active jobs, snapshot row/file identities, copy immutable jar, restart only owned application attached to SAME DB/root, verify migrations and health. Do not stop PG or delete/overwrite existing files. LocalFixture remains a disposable test harness, not durable restart tooling.

Original20 integration tests passed; changes get focused checks. SupervisorIntegrationTest covers real nonzero-before-claim circuit/backoff, expired queued input without starvation and concurrent ticks/one child in isolated DB. MediaIntegrationTest covers actual multipart owner/content/size/expiry, genuine probe/decode, safe publication, role denial, injected private fields/duplicate/trailing JSON and V1->V2 row preservation. Validation JSON separates synthetic identity/generated test video/development excerpt from recipe/model/production claims. No push/MR/merge/deploy. Read `/read/S15P31E109-210` before any later user MR decision; source is uncommitted.

## S15P31E109-280: numbered-part resumable upload

For videos above the 32MiB single-file limit (up to about 21 minutes of 720p). The single-file `/api/v1/inputs` path above is unchanged.

1. POST `/api/v1/uploads` `{size_bytes, sha256}` of the whole file. Response 201 `{upload_id, chunk_bytes:16777216, part_count, parts:[], state:"receiving", expires_at, input_ref:null}`.
2. PUT `/api/v1/uploads/{id}/parts/{index}`, `Content-Type: application/octet-stream`, header `X-Part-Sha256: <part sha256>`. Part `index` covers bytes `[index*chunk_bytes, min(size, (index+1)*chunk_bytes))`; every part is exactly `chunk_bytes` except the last. Order is free. 201 stored; 200 identical replay; 409 `part_conflict` for different bytes at an accepted index; 422 `part_size_mismatch`/`part_sha256_mismatch`; 413 `part_too_large`.
3. After a broken connection, GET `/api/v1/uploads/{id}` returns the server's part list `[{index, offset, size_bytes, sha256}]`; send only missing indices. An interrupted part is never recorded (its temporary file is removed).
4. POST `/api/v1/uploads/{id}/finalize` (no body). 409 `upload_incomplete` until every part arrived. The server verifies each part hash and the whole-file hash over the parts in order, checks the MP4 ftyp brand, and runs the same bounded ffprobe through the `concat:0.part|1.part|...` protocol from the part directory. 200 returns the session with top-level `input_ref:"media:<upload_id>"` and `input` (the same InputDescriptor as single-file finalize). Repeated finalize returns the same reference.
5. POST `/api/v1/requests {input_ref}` as before. The worker input endpoint streams the parts in order with the exact Content-Length; it never builds one in-memory array.

Limits (`/api/v1/capabilities` -> `resumable_upload`): part 16,777,216 bytes, whole video 4,294,967,296 bytes (4GiB, S15P31E109-556), duration <= 3600s (60 minutes, S15P31E109-779; configurable `service.resumable.max-duration-seconds`), width <= 1280, height <= 720, fps <= 60, h264/mpeg4, session TTL 86400s, finalized input TTL as single-file (1800s). Retained bounds are lifetime totals because no purge exists: 10GiB per owner and 200GiB overall (user decision 2026-10-28), plus a 20GiB free-disk reserve (507 `input_storage_full`). Part uploads are counted only here, not in the 64MiB/256MiB single-file quota.

Storage: `<artifact-root>/uploads/<upload_id>/<index>.part`, written to a temporary file, fsynced and atomically moved after the part row is inserted. No merged copy is created, so disk use is 1x the video. DB: additive `V7__resumable_upload_parts.sql` (`upload_session`, `upload_part`, `media_input.storage_kind` file|parts; the size CHECK is replaced so file inputs stay <= 32MiB and part inputs <= 400MiB). V1-V6 are unchanged.

CORS for `/api/v1/**` now also allows `PUT` and the `X-Part-Sha256` header.

Validation: `ResumableUploadIntegrationTest` (256KiB parts over a generated non-faststart video; resume, replay/conflict, size/hash/role/owner/expiry, non-video finalize, worker stream) and opt-in `RealVideoResumableUploadTest` (`-Dresumable.video=<mp4>`), which uploads half the parts, drops the next part after 5MiB, resumes from the server list with a new client, finalizes, creates a request and streams the bytes back to the worker.

## S15P31E109-562: 동의한 영상의 전달과 삭제 (app-service 전용 내부 API)

앱 사용자가 학습에 동의하고 로보터블 전달에 응한 영상은 위 조각 업로드(`/api/v1/uploads`)로 이 서비스에 올라옵니다. 누가 얼마나 보관해도 되는지(동의, 전달 30일 뒤 삭제)는 app-service가 정하고, 이 서비스는 **무엇을 갖고 있는지 알려 주고, 원본 바이트를 내주고, 지우라는 요청에 지우는 일**만 합니다. 로그인 토큰의 `aud`에는 `robotable-request`가 이미 들어 있어(로그인 서비스 `TokenIssuer`, `AuthServiceEndToEndTest`) 앱은 같은 토큰으로 업로드합니다.

| 경로 | 하는 일 |
|---|---|
| `GET /internal/v1/delivery/uploads/{id}` | `{upload_id, owner_id, state(receiving/finalized/purged), size_bytes, sha256, part_count, received_parts, expires_at}`. 경로·파일 이름은 주지 않습니다 |
| `GET /internal/v1/delivery/uploads/{id}/content` | 확정(finalized)된 업로드의 원본 mp4. 조각을 순서대로 흘려 보내고 `Content-Length`는 정확합니다. 받는 쪽이 sha256을 다시 계산합니다. 확정 뒤 30분 입력 기간(`input_expired`)은 새 요청에만 적용되므로 여기서는 보지 않습니다. 미확정 409 `upload_not_finalized`, 삭제됨 410 `upload_purged` |
| `DELETE /internal/v1/delivery/uploads/{id}` | 그 업로드의 조각 파일을 지우고 `upload_session`·`media_input`에 `purged_at`을 남깁니다(V8). 행(소유자·크기·sha256·조각 해시)은 "있었다"는 기록으로 둡니다. 다시 불러도 같은 답(`already:true`) |

- **열쇠:** 모든 호출에 `X-Internal-Key`가 같아야 합니다(`service.internal-key` = 환경 변수 `SERVICE_INTERNAL_KEY`). 키가 설정되지 않으면 이 API는 없는 것처럼 404, 틀리면 401입니다. 사용자 로그인 토큰은 키가 아니라서 열지 못하고(`ProdJwtSecurityIntegrationTest`), 이 경로만 열렸을 뿐 `/internal/v1/**`의 다른 경로(워커)와 `/ops/`는 그대로 닫혀 있습니다. Nginx도 `/internal/`을 전달하지 않고 서비스는 127.0.0.1에만 열립니다.
- **삭제 뒤:** 조각 쓰기·확정·요청 만들기는 410(`upload_purged`/`input_purged`), 조회는 `state: purged`입니다. 사람당 10GiB·전체 200GiB 누적 상한은 삭제된 업로드를 더 이상 세지 않습니다. 삭제는 이 서비스가 직접 하지 않습니다. 호출하는 쪽은 app-service의 보관 작업(동의 철회·계정 삭제 즉시, 내보낸 지 30일 뒤)입니다.
- **지우지 않는 것:** 업로드 폴더 밖의 파일, 폴더 안의 일반 파일이 아닌 것, 다른 업로드. 단일 파일 입력(`/api/v1/inputs`)과 워커 결과 파일은 이 경로로 지우지 않습니다.
- **시험:** `DeliveryIntegrationTest`(열쇠·상태·원본 바이트·삭제 뒤 사용 불가·남의 업로드 보존), `DeliveryQuotaIntegrationTest`(삭제가 상한을 돌려줌), `ProdJwtSecurityIntegrationTest`(운영 보안 사슬에서 로그인 토큰은 키가 아님).
