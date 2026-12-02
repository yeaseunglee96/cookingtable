# Local media worker

Task193 decoder research and Task210 local service adapter. Both make **zero model calls**. Media metadata and decoded RGB evidence are not recipes, semantic labels, model confidence, or trained-model quality results. Historical extractors, stop receipts, labels, and sealed evaluation sets are not changed.

## Actual service processing

`service_worker.py` uses the Task210 worker-only loopback API. The service first accepts an owner's upload, verifies/finalizes it, and creates a request. The worker claims a distinct attempt/epoch, downloads only that fenced finalized input, verifies SHA-256 and byte count, probes, decodes, stages the manifest with its hash, and completes publication. Producer run identity remains separate from service request/attempt UUIDs.

Supply `ROBOTABLE_WORKER_USER` and `ROBOTABLE_WORKER_PASSWORD` in the process environment. Credentials are never accepted in command-line arguments, written into manifests, or sent to public clients. The service's explicitly synthetic local identities may be used only for this local integration; production authentication is not implemented.

```powershell
python tools/media_worker/service_worker.py --out <new-private-run-directory> --request-id <request-uuid>
# Only after coordinating global dispatch ownership:
python tools/media_worker/service_worker.py --out <new-private-run-directory> --allow-queue --watch-seconds 180 --max-jobs 4
```

Default requires an explicit request UUID. Global polling requires the separate `--allow-queue` opt-in and is bounded to 300 seconds/eight requests. Create `STOP` in that watch's output directory to end at the next between-job boundary. During B2C-owned explicit invocation QA, other sessions must not consume global queued work. An exclusive per-PC origin lock prevents a second worker even across output directories. Stale lock removal is manual; another process is never killed or silently replaced. A service conflict, cancellation, expired lease, or failed heartbeat kills the active native child and prevents publication. Fail is fenced, and there is no automatic customer/paid retry.

The CPU-only service profile accepts at most 32 MiB, 60 seconds, 1280×720, 60fps MP4 with H264/MPEG4 video. It processes only the first **at most five seconds / 120 decoded frames**, scaled with aspect-preserving padding to 64×64 RGB24, one decoder thread, 30-second worker deadline, and at most 2 MiB RGB output. Original file metadata is not proof of successful decode: corrupt payloads can pass a metadata probe and still fail processing.

`manifest.json` is the path-free `robotable.media-analysis.v1` artifact. It carries finalized input identity, media metadata, actual decoded-frame/byte counts, RGB SHA-256, first/last decoded PTS, measured stage wall times and limits. It has no recipe/ingredient/confidence fields. Only this file is staged through the API. Private input copies, native logs, full PTS, commands, source/tool hashes and service attempt/epoch remain in `*.private.*` receipts outside HTTP storage.

Timing uses a monotonic supervisor clock, including process launch/output capture and a 10ms polling cadence for service processing (100ms in the standalone research CLI). Probe/decode wall times can include heartbeat supervision overhead. `process_wall_s` covers input verification, probe and bounded decode; it excludes service queue, HTTP input transfer and service publication. It is not full-video processing time, customer E2E, throughput, or an isolated FFmpeg kernel benchmark. OS/driver caches are not flushed. PTS comes from FFmpeg showinfo at printed precision, not fabricated FPS times.

## Standalone decoder research

`media_worker.py` is a separate opt-in research CLI for a finalized local media path and required SHA-256 under an explicitly approved root. It emits `robotable.media-inspection.v1`; it is **not** the Task210 result DTO.

```powershell
python tools/media_worker/media_worker.py --input <approved-media> --sha256 <64hex> --approved-root <approved-directory> --out <new-private-run-directory>
# Optional input-specific comparison; software remains the default:
python tools/media_worker/media_worker.py --input <approved-media> --sha256 <64hex> --approved-root <approved-directory> --out <new-private-run-directory> --decoder cuda-verify
```

This profile samples the first actual decoded frame in each integer-second bucket and scales/pads to 224×224 RGB. It bounds duration/size/resolution/output and subprocess wall time, verifies the input again after processing, and rejects unsupported/corrupt media. CUDA candidates are restricted to H264/HEVC yuv420p. Each invocation first produces the software reference, then compares the same input's sample counts, RGB SHA and actual PTS against explicit CUDA-surface decode. A mismatch/unsupported GPU path records a reason and keeps software. The service profile never adopts CUDA from this research result.

## Validation

```powershell
python -m unittest discover -s tools/media_worker -p test_worker.py -v
```

Safety tests cover approved-root/hash verification, exclusive locks, stale heartbeat child termination, runtime/output limits, loopback routing, redirect refusal, and real corrupt-media rejection. Actual input provenance, successful decode receipts and deliberately truncated derivative failure evidence live under `validation/`. Tests on generated/corrupted inputs are labeled separately from measured development footage. No historical validation score or model-quality improvement is claimed.

## Task218 service-error classification

After a valid claim, HTTP5xx and transport failures (including response-body reads and close) send fenced `service_operation_failed` with retryable semantics. HTTP4xx, refused redirects and invalid/oversized/non-object service JSON send `worker_service_rejected` with nonretryable semantics. No response body, credentials or raw socket exception is copied into the error code.

Only actual native-media rejection codes map to `media_probe_failed` / `media_decode_failed`. Immutable input hash/size changes use existing `input_integrity_error`; local executable/filesystem or unexpected worker failures use existing `processing_failed`. Processing time/output limits retain `resource_limit`. A failure in the fenced fail report is recorded as unconfirmed and preserves the original exception; it does not trigger a retry or completion.

Task218's new service codes require the service owner's readiness and reviewed source/dependency pins. This source patch does not change the currently running worker path or live pin. The service owner incorporates the worker delta into the Task218 MR and its combined source-pinned walkthrough; `task218-worker-reading.json` supplies exact worker source/function references.

```sh
python -m unittest discover -s tools/media_worker -p 'test_*.py' -v
```

The focused result is14PASS: nine prior safety checks plus five new real loopback HTTP-error and fixture orchestration checks. The publish-failure regression uses a mocked inspector and is not a fresh real-media decode/E2E or throughput result. Historical Task210 media evidence stays in its original owner paths, separate from these tests.
