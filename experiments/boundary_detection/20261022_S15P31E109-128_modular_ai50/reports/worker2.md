# Worker 2 — S15P31E109-128

Started 2026-10-22 11:04 KST. Read START_WORKER2, PROTOCOL, repository AGENTS, team-convention and experiments/README. Existing Jira Task is In Progress (Epic -1, Relates -31, assignee 장효준, 5 points); coordinator owns Jira updates. This report is the worker evidence source, local/uncommitted/unshared.

Claimed only model.py, train.py, evaluate.py, tests/test_model.py, runs/, reports/worker2.md with axMap session worker2-ai50-20261022, TTL45m. Other workspace edits preserved. Data/features belong to Worker1; protocol/integration/Jira belong to coordinator.

Plan: implement v1 NPZ adapters, train-only valid normalization, noncausal TCN width32/kernel3/dilations1,2,4; 400 updates × seeds104,205 × three modes. Validate synthetic timestamp/closed-unknown/support masks, maximum-cardinality matching, checkpoint CPU replay before real data. Freeze validation-only threshold choices before test metrics. All scores are unreviewed AI-reference agreement; no review-state changes. Stacking deferred (no strict group OOF). No providers/downloads/push/merge/AWS.

Commands so far: Get-Content instructions; git status --short / branch --show-current (master, preexisting changes); axmap status --cwd . --json; axmap claim <six owned paths> --cwd . --session worker2-ai50-20261022 --task S15P31E109-128 --ttl 45m (success). `axmap brief` is not a supported CLI subcommand (printed help); instructions read directly instead. CUDA interpreter probe started. Real dataset not yet present at start; no training/evaluation result claimed.

## Implementation and first synthetic validation

CUDA interpreter probe: torch2.7.1+cu128, CUDA=True. Implemented model.py, train.py, evaluate.py, tests/test_model.py. Architecture: learned 16-channel adapters with validity channels, concat ->32, residual noncausal convolution kernel3/dilations1,2,4. Adam lr0.001, one uniformly sampled full TRAIN clip/update; deterministic seed-specific clip schedule, 400 updates for each seed104/205 and each of three modes. Same schedules/budget across modes, no epoch selection. Checkpoints preserve normalization/config/optimizer/schedule/code+dataset+feature hashes and masks. Separate evaluate.py command requires frozen selection and unchanged checkpoint/features.

Command: CUDA Python tests/test_model.py. First run: 14 tests, 13 passed, 1 failed (8.154s). Failure exposed floating-point NMS spacing: 5.1-3.1 is slightly below 2, incorrectly suppressing an exactly 2-second-separated peak. Fixed comparison with 1e-9 tolerance. No actual-data scores inspected.

Coordinator review caught embedding-change support incorrectly expanding to previous difference's support ([t-2,t]); corrected to current support plus previous embedding timestamp ([t-1,t]), with a synthetic assertion. Worker1 confirmed atomic data/READY.json (schema modular-ai50-ready-v1, dataset hash) after all 65 NPZ and full tests. Features expected embedding576/difference45, real decoded PTS and first diff invalid. Consumer requires this marker and verifies dataset hash. Full real features still pending; no training launched.

## Synthetic PASS and readiness hardening

Second direct test run passed all14 tests in6.952s. Durable synthetic artifacts: runs/synthetic_validation/run.py, results.json, three mode checkpoints and scores.npy. Each uses3 updates,16 synthetic samples, dimensions9/8 (NOT AI50 results). CUDA→CPU max absolute score error5.960464477539063e-08 for every mode, fixed tolerance1e-5. Peak allocated CUDA memory67,330,048 /67,417,088 /67,435,008 bytes (difference/embedding/fusion); training1.042/.062/.073s, first includes CUDA warmup. Source hashes stored in results.

Commands: CUDA Python runs/synthetic_validation/run.py; CUDA Python tests/test_model.py piped to Tee-Object test_log.txt. All14 tests passed in3.592s, but PowerShell wrapped unittest's stderr progress as NativeCommandError and pipeline exit1 despite test OK. Changed test runner progress to stdout to avoid this shell artifact; original log preserved.

Coordinator integration requests implemented: explicit TF32=False for both matmul/cudnn before real fitting, deterministic algorithms, prefit snapshot of code/protocol/dataset/READY/feature manifests. Complete readiness validation now checks marker/dataset/manifest/extractor hashes, exact frozen source/clip/split membership, extractor source hashes, receipt fingerprint recomputation and embedded NPZ fingerprint/hash agreement. No test metrics computed before selection. Still awaiting final65-cache READY.

Host clock checked via clock tool: 2026-10-22 02:12:40 UTC (11:12:40 KST). Earlier provisional checkpoint headings accidentally used estimated future times; removed them. Measured command durations and stored artifacts above are unchanged. Latest test run: all14 PASS in3.597s, exit0, runs/synthetic_validation/test_log_stdout.txt. Code fingerprints are also checked at final test evaluation, so implementation changes after selection are rejected. Worker1 extraction status22/65 at this checkpoint; full data READY absent. No actual-data model fitting or validation/test scoring yet.

## WAITING_FEATURES

Readiness watcher runs/await_features.py polls every10s without GPU use, writes runs/readiness_watch/status.json, and launches the single fixed-budget training attempt runs/ai50_fixed400_v1 only after atomic full READY. train.py independently verifies all hashes before creating that run. Actual command: CUDA Python runs/await_features.py. Training stdout will be preserved under runs/readiness_watch/training_stdout.log. Watcher stops at selection freeze (does NOT evaluate test). Coordinator requested notification at freeze before separate final evaluation; proceeding after READY needs no new approval.

2026-10-22 02:30:41 UTC checkpoint: features40/65, extraction elapsed1235.911s. Watcher waiting1001.385s, still no actual-data training/scoring. axMap renewed successfully for2h with `axmap renew --cwd . --session worker2-ai50-20261022 --ttl 2h` while waiting. No extra GPU work competed with extraction. Coordinator notifications limited to meaningful milestones; status file continues atomic10s updates.

## Read-only mask preflight finding, before real fitting

Full media verification completed per Worker1. A CPU-only read of41 currently available TRAIN feature caches found3 clips with zero usable supervised samples in EVERY mode: `7a241fdfdf9e89095fb360eae7d0c936b0ffc55601c85da9654b12691459ee85` (4s), `837f4c4da776ca6515e26371540c945d1169f355aa3b7135b359cff9d3e9503b` (4s), `a4af9dc8ac336925ac4fc168863734f8383bc5be3f7e793a6d5dd93c7b82b947` (2.1667s). All have no reference boundaries and edge unknown guards; with closed intervals and previous/current feature support, no sample escapes the guards. This is a data/mask eligibility check, not model scoring. No actual-data run created or failed.

Reported to coordinator before changing sampling semantics. Prepared mask-consistent handling: retain every frozen clip/source and valid observed features in TRAIN normalization, exclude only all-mode-empty clips from the shared SGD drawing pool. All modes/seeds use the same eligible pool and400 updates; record excluded clip IDs and exact mask counts in preregistered.json before fitting. Any mode-specific eligibility discrepancy fails for explicit coordination. No source labels/guards/review flags altered. CPU-only focused regression test passed (1 test,0.010s), proving empty clip exclusion is restricted to SGD and its valid features remain in normalization; branch-specific empty mask raises. Coordinator interpretation pending; full READY still absent.

Coordinator confirmed and independently reproduced exact3 zero-loss clips (coordination/train_mask_preflight.json). Pre-score clarification: common SGD pool requires >=1 valid loss sample in EVERY mode, fail only if the common pool is empty; retain all frozen data and normalize on all valid TRAIN observations. Adjusted helper and regression to this clarified rule (a mode-specific empty clip is excluded from shared SGD pool rather than aborting); full45 mask counts, effective clips/originals/sample totals and excluded IDs/reasons are preregistered before fitting. Each checkpoint now also contains training_clip_ids to map the saved schedule exactly. Budget400×2×3 unchanged. Full READY remains pending.

## TRAINING_STARTED — 2026-10-22 02:41:12 UTC

Worker1 full READY reached at02:41:11.564UTC:50 originals/65clips/21,268 observations, all7 data tests pass/0skips. Dataset SHA256 `c8bdbdd358774effac511864c4bcd7ec8dcfd93ee5b6faf0d275712b5d157544`; feature manifest `46c46a7f1598d222c6c581691d675614b6ef1c671047ae07d502543804db9150`; extractor `bd00967b02744596c098867182d7193304960aed5df5713086d0ef9a580a4e30`. Strict consumer checks passed, run created only afterward. Watcher launched CUDA Python train.py --dataset <experiment>/data/dataset.json --run <experiment>/runs/ai50_fixed400_v1 --device cuda. Code/protocol/data/READY/manifest snapshots and prefit preregistered.json preserved before first update. First difference seed104 completed400 updates in8.479s with104,146,944-byte peak CUDA allocation. No test metrics read. Coordinator notified training started.

## SELECTION_FROZEN — before final test

First actual run completed exit0,400 updates for every seed104/205 and difference/embedding/fusion. Full45 TRAIN clips yield41 common supervised clips from29 original sources,11,917 loss-eligible samples per mode. Four zero-loss clips remain in dataset/features/normalization but not SGD; final fourth is `eb24d00b2bce83bb75597a1b02b7aea6fe1d87677761d020b203118216be5e9a`. All exact counts and IDs/reasons were saved before fitting in preregistered.json. Distinguish frozen50 originals from29 originals contributing supervised gradients.

Selection file SHA256 `d445e3a532b4f1381c99c3b1433a0e41401b3a166ff23958bb35aaa020f4242b`, selected model difference. Validation F1@1s: difference0.4478873, embedding0.1200924, fusion0.4428365; all select threshold0.1. Validation F1@3s:0.5464789/0.1755196/0.5470333. CPU checkpoint replay maximum absolute errors1.1921e-7/2.9802e-7/2.6822e-7, all below fixed1e-5. No test metrics existed when choice froze. Coordinator notified with hash and validation summary before separate final test command. Code/checkpoint/data/test-feature hashes must remain equal to frozen selection; no tuning after test.

## COMPLETE — initial comparison, no post-test changes

Separate final evaluation command completed exit0: CUDA Python evaluate.py --run <experiment>/runs/ai50_fixed400_v1 (inference explicitly CPU). Frozen dataset, checkpoint, source-code and test-feature hashes passed before evaluation. Test results SHA256 `0a707f9815947335776cb0671efb6cccbef73f36aa11e95052fc4ccff3769267` references the frozen selection SHA above. No thresholds, weights, methods or hyperparameters changed after viewing test results. All five methods retained validation-selected threshold0.1; baseline min/max transforms are TRAIN-fitted scores, not calibrated probabilities.

All numbers below are **unreviewed AI-reference agreement**, not human accuracy. Test consists of only4 originals from4 held-out groups with92 eligible AI-reference boundaries.

| Method | Validation F1 ±1s | Test P ±1s | Test R ±1s | Test F1 ±1s | Test F1 ±3s | Test FP ±1s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Difference TCN (selected among TCNs before test) | 44.79% | 14.12% | 53.26% | 22.32% | 27.33% | 298 |
| Embedding TCN | 12.01% | 15.08% | 53.26% | 23.50% | 32.61% | 276 |
| Feature fusion TCN | 44.28% | 21.15% | 47.83% | 29.33% | 33.33% | 164 |
| Nonlearned difference peak | 45.64% | 15.49% | 59.78% | 24.61% | 32.21% | 300 |
| Nonlearned embedding-change peak | 46.54% | 16.55% | 73.91% | 27.04% | 34.59% | 343 |

Feature fusion did not improve the primary validation criterion over difference-only in this fixed run, and both nonlearned baselines exceeded the trained TCNs on validation. Fusion's higher test F1 is a secondary observation and does not replace the pre-test TCN choice. No claim of reliable learned-fusion improvement is supported by this initial comparison.

Short-event subset uses eligible boundaries adjacent to an AI segment <=3s; test has58 such boundaries. Difference/embedding/fusion omissions at±1s are26/58(44.83%),32/58(55.17%),31/58(53.45%); at±3s16/58,21/58,28/58. Selected difference has49TP/298FP/43FN at±1s. Exact predictions, unmatched FP, missed boundaries, deterministic matching pairs, signed shifts, per-clip and per-source results are retained in validation_results.json/test_results.json. Matching maximizes cardinality, with deterministic earliest-feasible pairs; shifts are not minimum-cost alignments.

Measured resource use: extraction decode1762.684s, embedding25.199s, total extraction wall1851.834s (includes overlapping input waits); six training runs total40.840s for2400 gradient updates; maximum CUDA allocated106,231,808 bytes (~101.31MiB). Validation inference+CPU replay0.736/0.669/0.678s for difference/embedding/fusion. Final CPU inference+evaluation0.174s for all five methods, excluding feature loading. End-to-end training subprocess/preflight/selection lasted56.528s after readiness; initial watcher waited1632.195s. No unsupported whole-process peak-memory claim.

Final verification command: CUDA Python tests/test_model.py, all15 tests PASS in9.057s, exit0; model_tests_final.log preserved. This includes fractional timestamps/closed unknown/support/gaps, invalid features, train-only normalization, common empty-loss pool, independent exhaustive matching checks, NMS/threshold guards and all-mode CUDA checkpoint CPU replay. Coordinator independently reported PASS for200 clip/tolerance result rows and6000 synthetic matching cases; its evidence is coordination/evaluation_verification.json. No human review was performed or claimed.

Artifacts (all local, uncommitted, not remotely shared):

- model.py / train.py / evaluate.py / tests/test_model.py.
- runs/ai50_fixed400_v1/preregistered.json and snapshot/ (exact prefit code/protocol/data/feature provenance).
- runs/ai50_fixed400_v1/{difference,embedding,fusion}/seed{104,205}/checkpoint.pt (weights/config/TRAIN normalization/optimizer/schedule/clip IDs/fingerprints); selected TCN uses difference seed104+205 ensemble.
- runs/ai50_fixed400_v1/selection.json, validation_results.json, test_results.json, summary.json, model_tests_final.log and test_stdout.log. summarize.py only derives existing results; no new training/selection.
- runs/readiness_watch/training_stdout.log plus historical watcher status at selection freeze; final run status.json records completed evaluation. Synthetic checkpoints/logs remain separately under runs/synthetic_validation/.

Limits and remaining scope: frozen50 originals differ from29 originals contributing supervised gradients; all45 TRAIN clips still contribute valid observed features to normalization. Training contains one broad collection group; test4 originals are small and out of domain. All methods select the lower grid edge0.1, but no threshold search extension was performed after test. Temporal convolutions use nominal1Hz sample indices; targets/masks/NMS/matching preserve actual fractional PTS. Initial224->96 differences may miss small events. No independent human-reference evaluation, OOF, KTS or stacking executed; strict group OOF remains unavailable and second stage deferred. Initial model/learning/evaluation lane is complete; coordinator owns integration/Jira updates. No providers/encoder downloads/push/merge/AWS changes.
