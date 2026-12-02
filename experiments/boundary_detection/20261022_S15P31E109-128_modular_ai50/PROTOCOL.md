# S15P31E109-128: modular AI50 development protocol

Status: implementation starting; no result claimed. User authorized using AI-complete unreviewed labels in this experiment on 2026-10-22. Preserve reviewed:false; do not modify source annotations or call providers. No AWS deployment or Git push/merge.

## Frozen input and split

- Repository root: `C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109`.
- Dataset commit: `c19dd00720751f2aae3b950cce6f8ad67b04e1dd` on `origin/data/S15P31E109-120-ai-training-checkpoints`.
- Dataset root at that commit: `data/ai_training_100_20261021`.
- Read its current manifest and boundary-supervision.json; do not glob excluded historical clips.
- Select 30 sources in `playlist-cooking-20261021` sorted by original_sha256 (train), all 16 sources in `PLhDx3db4BL5DflM1T5tJun_XUg28pEXAz` (validation), all 4 remaining sources (test). Assert exactly 50 original identities and 6 recorded groups. Include all current primary clips of each selected source. Never split original/source groups across partitions.
- Selection is frozen before feature extraction and model scores. It preserves recorded broad collection groups conservatively. Test has only 4 originals from 4 groups and differs from training domains; report this limitation.
- Preserve original SHA, clip SHA, source identity/URL/group, offsets, crop, label/project hashes, annotation policy and provider provenance. Verify video bytes against clip SHA.
- Apply closed unknown intervals from boundary-supervision.json to BOTH positive and negative loss/evaluation. No computational seam or clip edge may become an artificial target. Ignore unlabeled gaps. Clip boundaries are not events.
- Targets are unreviewed AI candidates, not human ground truth. Human review flags remain unchanged. Any legacy-human evaluation must be separate and explicitly approved by protocol amendment.
- Coordinator independently audited the exact selection in `coordination/input_selection.json` and `coordination/input_audit.json`. Worker 1 should compare its selection against that file; it is metadata only, not a feature cache. Actual video bytes still need verification.

## Shared data contract (v1)

Worker 1 writes `data/dataset.json`:

```json
{"schema":"modular-ai50-v1","dataset_commit":"...","reference_status":"unreviewed_ai_only","videos":[{"id":"<full clip SHA>","original_sha256":"...","source_identity":"...","source_group":"...","split":"train|validation|test","duration_s":123.0,"feature_path":"features/<clip SHA>.npz","boundary_times_s":[12.0],"unknown_intervals_closed_s":[[0,1]],"segments":[{"start_s":0,"end_s":12,"label":"...","reviewed":false}]}]}
```

Paths in dataset.json are relative to this experiment directory. Additional provenance fields are encouraged. Write atomically. Each NPZ is allow_pickle=False and includes:

- `timestamps_s`: float64 [T], actual decoded timestamps where available; otherwise explicitly record nominal-time limitation. One target sample per second initially, no repeated padding frames.
- `embedding`: float32 [T,D_e], frozen existing MobileNet V3 Small features (existing local weights; no new encoder download).
- `difference`: float32 [T,D_d], low-cost 3x3 spatial difference features; do not reduce the whole frame to one number. Document dimensions, frame comparisons and resolution. First unavailable difference must have a valid mask.
- `embedding_valid`, `difference_valid`: bool [T].
- `support_intervals_s`: float64 [T,2], union of observations used for the features. No cross-clip differencing.

Readiness handshake: Worker1 writes `data/READY.json` atomically after complete65 feature caches, all hashes and data tests pass, containing status READY, dataset_sha256, feature_manifest_sha256, extractor_config_sha256, clips and samples. Worker2 checks these against actual files and does not train on an incremental dataset. Shared support already includes both adjacent observations; embedding-change baseline must not expand it a second time.

Cache fingerprint includes media SHA, extractor code/weights hashes, sampling, resolution, crop and preprocessing; caches never silently reused after mismatch. Raw features contain no labels. A matching length alone is not cache validity.

## Training and evaluation contract

- Offline VOD model, initial noncausal TCN, frozen encoder. Source-group split fixed above.
- First finite comparison: difference-only, embedding-only, feature-fusion TCN; one architecture width32, kernel3, dilations[1,2,4], learned branch adapters then concat. Same steps/seeds/target/split; seeds104 and205. Initial 400 updates per seed/model, train clips only. This budget is fixed before seeing scores.
- Pre-score mask clarification (2026-10-22): a short clip may retain continuous unguarded time but have no usable discrete1Hz feature-support sample. Preserve such clips in the frozen dataset/features and TRAIN-only normalization; do not relax masks. Build one COMMON supervised sampling pool of TRAIN clips with at least one valid loss sample in every compared mode. Exclude zero-loss clips from update sampling only, preserve identical seeded schedules/budget across modes, fail if the common pool is empty. Recompute on full45 TRAIN caches and preregister excluded IDs/reasons, effective clip/original/sample counts before fitting. Dataset50 and actually supervised source counts must be reported separately. Coordinator independently reproduced three zero-loss short clips on41 available TRAIN caches in coordination/train_mask_preflight.json; final full-set count is pending.
- Feature normalization fits TRAIN ONLY, valid observed samples only. No label information in raw features or inputs. Freeze normalization in checkpoint.
- Boundary target: triangular soft target max(0,1-distance/1.0s); preserve fractional timestamps. Unknown closed intervals and uncovered labels mask losses; invalid features handled explicitly.
- Do not read final test metrics to choose epochs, threshold, features or model. Select seed-ensemble threshold from validation only: thresholds [0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9], local maxima + 2s NMS. Evaluate BOTH fixed 1s and 3s tolerances using maximum-cardinality one-to-one boundary matching. Primary validation criterion: micro F1 at 1s; tie breaks lower FP then higher threshold. Freeze this choice before test.
- Include simple nonlearned diff peak and embedding-change peak baselines, threshold selected by same validation rule. Do not interpret min-max transformed values as calibrated probabilities.
- Main reporting: AI-reference P/R/F1, per-clip/per-source results, short-event omission (duration<=3s adjacent boundary subset), false positives, exact boundary shifts, extraction/training/inference runtime. No human accuracy claim.
- CPU checkpoint replay must reproduce saved scores within declared tolerance, record maximum error and peak memory where measurable. Save checkpoint: config, normalization, weights, data/split/code/feature fingerprints, label and mask version, optimizer state.
- Output-score stacking/KTS is a second stage after feature baselines, using out-of-fold TRAIN predictions only (never train-on-own-fit predictions or validation/test targets). Do not claim it executed until it has.
- Current conservative training partition has just one broad recorded collection group. Strict recorded-group OOF inside TRAIN is therefore not currently available. Do not silently split that group for stacking; defer stacking or propose a versioned, provenance-supported group refinement before it.

## Ownership and communication

- Coordinator: this protocol, README/PROGRESS, dispatch instructions, independent verification/integration, Jira updates. No worker code edits without coordination.
- Worker 1: `data/`, `features/`, `prepare_data.py`, `extract_features.py`, `tests/test_data.py`, `reports/worker1.md`.
- Worker 2: `model.py`, `train.py`, `evaluate.py`, `tests/test_model.py`, `runs/`, `reports/worker2.md`.
- All workers read workspace/repo instructions, use Jira S15P31E109-128 in narrow axMap claims, preserve other work, no provider calls/push/merge. Do not claim the entire experiment root. Workers can read each other's outputs.
- Reports include actual commands, hashes, measured counts/times, failures, limitations and remaining tasks. Atomic status files under each owned area may be used for coordinator polling. Existing sessions are not assumed awake until their report/claim appears.
- Both existing sessions are now verified and directly reachable with Codex `read_thread`, `send_message_to_thread`, `wait_threads`; stable IDs are in `coordination/threads.json`. Use this existing-thread transport for coordinator/worker messages. Never create replacement threads/subagents. Coordinator owns Jira updates. Report files remain durable execution evidence.
- GPU Python: `tmp/cooking_temporal_pilot_20261020/.venv-cuda/Scripts/python.exe` (torch2.7.1+cu128, torchvision0.22.1+cu128, CUDA available). Default python is CPU torch; do not replace system packages.
- Local existing weights: `C:/Users/SSAFY/.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth`.
