# Local research registry (Task214)

Actual loopback API on `http://127.0.0.1:8000`, additive migration V3. This records producer observations; it never invokes a model, labels images, decodes media or publishes a customer recipe. Existing Task209/210 media lifecycle stays separate. Deployment authentication remains unimplemented; outside `local-fixture`, access is denied.

## Roles and routes

| Route | Role | Meaning |
|---|---|---|
| `POST /api/v1/research/observations` | RESEARCH | `{campaign_key, observation}`, owner derived from authenticated principal; `Idempotency-Key` required |
| `GET /api/v1/research/campaigns` | RESEARCH | Up to16 own campaigns |
| `GET /api/v1/research/campaigns/{id}` | RESEARCH | Own latest typed observation |
| `GET /api/v1/research/campaigns/{id}/runs` | RESEARCH | Up to128 normalized run identities/states/configs |
| `GET /api/v1/research/runs/{id}/events` | RESEARCH | Latest100 append-only reported status events |
| `POST /api/v1/research/campaigns/{id}/feedback` | RESEARCH | Typed owner feedback; idempotency required |
| `POST /api/v1/research/drafts` | RESEARCH | Append-only owner contextual AI draft revision; idempotency required |
| `GET /api/v1/research/drafts/{id}` | RESEARCH | Own immutable draft revision |
| `GET /ops/v1/research?campaign_id={optionalUUID}` | OPS | Latest safe metadata projection; no credentials, private files or raw receipts |

Local synthetic `researcher` and `researcher-b` identities are server-side test adapters, separate from CUSTOMER, WORKER and OPS. Supply their local fixture credentials through an owner CLI/runtime environment; do not embed them in dashboard/customer bundles. Existing exact-origin policy is unchanged. Cross-owner RESEARCH lookup returns404; wrong role403; unauthenticated401.

## Observation contract

`ResearchDto.java` is the closed normative record definition; `openapi.json` includes its machine-readable shapes. The approved producer `body.observation` is accepted as `schema_version:"1.0", scope:"research-observation"`, with current question/why/stage/status/hypothesis/latest_result/next_attempt and fixed typed groups/runs. `observed_at` inside this input is the producer report time. Unknown fields, duplicate JSON keys, trailing tokens and private path/secret patterns are rejected before storage. Nothing reads a filesystem path supplied by HTTP.

Group condition text fields explicitly support dataset_version, label_version, exposure, split, sampling, model, thinking_level, metric_version, code_version, timing_scope, alongside typed source hashes/versions/config boundary fields. Per-run variants belong in method/config. Metrics preserve value (including null), unit, scope, population_size, denominator and a `sha256:<64hex>` source. Evidence refs contain only kind and SHA256. Complete hash-identified conditions are needed for registry comparison eligibility; explicit producer false is authoritative. This flag alone proves neither causal validity nor independent human quality. The OPS consumer additionally requires exact matching fixed conditions and metric unit/scope/denominator before displaying any delta. Current imported groups are all ineligible. Missing values remain null, never zero.

Usage counters preserve their reported semantics: per-request, cumulative-session, unavailable or reported. Cumulative counters are not summed into incremental usage. A requested model is not an actual provider identity: a non-null versions.actual_model requires provider-receipt identity evidence hash. The registry validates syntax/provenance references, not the truth of a producer's measurements or the underlying private receipt.

Response clocks are distinct:

- `observed_at`: service PostgreSQL query clock, not worker heartbeat or new inference.
- `producer_observed_at`: original producer report time.
- `source_updated_at`: producer evidence update time, nullable.
- `source_received_at`: DB ingestion clock.

An empty registry returns current:null/groups:[] and nullable source clock. OPS defaults to the globally latest received observation; optional campaign_id selects one. Draft labels are not included in OPS projections.

## Storage and recovery

V3 adds campaign, observation, hypothesis, method/config, comparison_group, run, version, metric, usage, status_event, evidence, feedback and draft tables only. V1/V2 are unchanged. No label/research experiment DB is a migration target. Observations, drafts, usage and status events are append-only; the campaign/run convenience rows reflect the latest accepted report. Campaign owner/key plus caller idempotency key replays the same digest, otherwise409. A previously known source clock cannot regress. Group conditions and run group/method/config are immutable; incompatible provenance returns409 and rolls back the whole observation.

Local bounds: observation256KiB,32 groups/128 runs per snapshot,16 additional metrics/run,32 evidence refs/run,32 counters/run,256 source hashes/group;16 campaigns/owner,32 snapshots/campaign. Feedback16KiB/100campaign, latest20 visible; draft1MiB/100owner. These are a bounded local registry, not an indefinitely streaming ingestion service. Capacity failures413 preserve existing evidence. DB GET run/event limits are not completeness claims for a full campaign analysis.

## Contextual AI draft is a separate domain

`robotable.contextual-ai-draft.v1` contains campaign_id/draft_key/source_sha256/duration_s/sampling_fps=1/draft_state, false human_reviewed/independent_quality_evaluation, requested model/thinking, null provider_actual_model, optional hash-only provenance and ordered frames. Frame identity includes sample_index/frame_sha256/target_time_s/original_pts/original_pts_time_s plus label/description and optional image_read_receipt_sha256. Missing PTS/receipt evidence stays null. Partial coverage is explicit; complete coverage must contain every1fps sample. Revisions append per campaign/source SHA; they never overwrite earlier drafts.

Research duration metadata is bounded600s. It does not supply an input_ref, bypass ownership, change the media60s cap or trigger processing. An actual locally generated107s MP4 uploaded successfully but finalize returned422 media_limit_exceeded in integration testing. A107s partial metadata draft was accepted separately. Neither test used a model.

## Owner import

Set `ROBOTABLE_RESEARCH_USER`/`ROBOTABLE_RESEARCH_PASSWORD` only in the owner runtime, then:

```text
python scripts/import_research_observation.py <explicit-approved-message.json> --campaign model-adaptive-193
```

Only body.observation is read into the request; other message fields/private source paths are excluded. Origin is exactly127.0.0.1:8000, proxies and redirects are disabled, timeout15s, digest-based idempotency key. The service validates every field again. This is manual owner import, not an autonomous model runner or file-watching daemon.

## Actual validation and limits

`ResearchIntegrationTest`:6 tests,0 failures/errors/skips,19.57s. Real isolated PostgreSQL and role HTTP verify idempotency/normalization/nulls/raw cumulative usage, strict unknown/private/duplicate/oversize rejection, group-conflict rollback, draft ownership, malformed feedback, producer-v2 metrics, actual107s finalize rejection, V2 seeded-row additive upgrade and same-DB app recovery. Earlier initial5test version passed19.90s; it is not counted as11 independent checks. Initial compilation caught a Jackson3 API mismatch and was corrected before successful builds.

Actual local V3 rollout retained PG postmaster start2026-10-26T13:02:13.240508Z and unchanged complete row hashes for39requests/30attempts/15artifacts/18operations/26inputs and41file hashes. Two approved model reports imported200; OPS real GET200 returns2groups/5runs, cross-owner404 and other roles403. `docs/handoffs/S15P31E109-214/actual-ops-response.json` is a timestamped snapshot, not continuously refreshed live evidence. No paid call, merge, production auth/storage, EC2 or network/CI change.
