# Worker 1 — data and features

Status: READY (2026-10-22). Started earlier on the same date. Jira S15P31E109-128 is in progress; coordinator owns Jira updates. No new issue or subagent.

Purpose: independently freeze 50 original identities at c19dd00720751f2aae3b950cce6f8ad67b04e1dd, verify selected media and extract frozen MobileNet V3 Small plus spatial differences.

Owned paths: data/, features/, prepare_data.py, extract_features.py, tests/test_data.py, reports/worker1.md. axMap claim succeeded under session worker1-ai50-20261022 (2h TTL). Coordinator paths untouched.

Validation planned: independent selection vs coordination/input_selection.json; label/project/mask and media hashes; split/group isolation; decode timestamps and finite NPZ contract; cache fingerprints and meaningful data tests.

Dependencies: frozen Git input, selected LFS objects, existing local encoder weights, CUDA Python. Worker 2 consumes dataset.json only after READY. AI candidates remain unreviewed; no source edits, providers, encoder downloads, push/merge or AWS changes.

Commands: read START_WORKER1.txt, PROTOCOL.md, repository AGENTS.md and docs/team-convention.md; git status/branch; axmap status and narrow claim; read Jira task and coordinator input audit.

All deliverables in this experiment are local/uncommitted. No result or READY claimed yet.

## Selection frozen; selective LFS fetch running

Independent prepare_data.py selection agrees exactly with coordinator: 50 originals, 65 clips, 6 groups (train30/45, validation16/16, test4/4). data/selection.json was frozen before extraction. Git blobs copied under data/frozen: manifest, boundary supervision, each clip labels/project/provider receipts/validation/cautions and media pointers. These preserve provenance bytes, not new provider calls. Initial local LFS cache held 21/65 selected objects; fetching only 44 missing paths at the frozen commit. Actual full-byte verification remains pending.

Implementation: raw features are label-free, ImageNet-normalized RGB letterbox224 MobileNet features+pool576; differences resize to96, nine32x32 tiles, RGB abs means plus gray abs mean/std =45D. Actual FFmpeg decoded PTS normalized to first frame; first frame per integer-second bucket, no fps synthesis. First difference invalid; support hull previous/current PTS. Fingerprint binds media, code, weights, ffmpeg, sampling/resolution/crop and preprocessing; mismatch fails. Full READY marker data/READY.json agreed with Worker2, emitted only after65 features and final tests.

Coordinator and Worker2 ACKed via existing session messages. No new agent created.

## Extraction in progress

Selective download is progressing (25/65 selected LFS objects available at checkpoint; about1.08GB). GPU extraction overlaps it, with 21/65 NPZ complete at this checkpoint. Media bytes are hashed before each decode. No READY marker yet. Six current tests passed, one full-dataset test explicitly skipped pending completion. Fractional-rate synthetic decode returned actual PTS [0,1.2,2.4] rather than synthesized [0,1,2]. CPU replay of first4 observed embeddings versus GPU cache max absolute error=7.62939453125e-06, tolerance1e-4 (passed).

Spatial differences use224->96 downsampling; this is an initial baseline resolution limitation and gives no small-event recovery guarantee. The support interval is a hull of two discrete observations, not a claim of dense temporal coverage. Actual feature timing includes decode and embedding separately in per-clip receipts.

A preparation log was initially redirected at experiment root by mistake; it will be relocated under owned data/ after the still-running process closes it. No preexisting file was overwritten. Other deliverables remain within the claimed paths.

Checkpoint: streaming extraction has 25 verified NPZ / 4704 observations. Features and per-clip receipts are written atomically. The complete dataset remains unavailable while selected LFS bytes download; no partial set is READY. Preliminary tests and CPU replay remain distinct from the later TCN replay contract.

## All selected media verified

prepare_data.py completed with MEDIA_VERIFIED_FEATURES_PENDING:50 originals,65 clips,6 recorded groups,2241 unreviewed segments; duration=21250.833197279s (354.18min); bytes=5340378492. Fetched44 missing LFS objects only. All65 cached byte sizes and full SHA256 hashes match frozen Git LFS pointers; experiment copies independently hashed. Metadata/CSV/project/closed masks verified and all reviewed:false unchanged. Known AI boundaries train1018/validation322/test92. Preparation elapsed=940.856s including download/copy/hash.

Command: CUDA Python prepare_data.py --fetch. PowerShell redirected native stderr (normal Git LFS 'Fetching reference') as NativeCommandError and shell returned1 despite the Python successful completion receipt; no traceback or LFS failure occurred. Receipt validates actual completion, not shell status. Original log preserved and relocated from unclaimed root into data/preparation.log; the mistaken root log is no longer present.

Features30/65 complete at checkpoint. Remaining long/high-resolution clips continue. No complete READY yet.

## Forty-feature milestone

40/65 verified feature caches, 12787 actual observations. All selected media already verified; no failure or partial READY. data/finish_data.py is waiting for complete extraction, then runs the full7-test suite with0 skips required before atomically publishing data/READY.json. No further approval needed.

## READY — complete data and features

All65 clips /50 original identities /6 groups are complete, with 21268 actual decoded observations. Data is READY for Worker2; atomic marker: data/READY.json (schema modular-ai50-ready-v1).

- dataset.json SHA256: `c8bdbdd358774effac511864c4bcd7ec8dcfd93ee5b6faf0d275712b5d157544`
- features/manifest.json SHA256: `46c46a7f1598d222c6c581691d675614b6ef1c671047ae07d502543804db9150`
- features/extractor.json SHA256: `bd00967b02744596c098867182d7193304960aed5df5713086d0ef9a580a4e30`
- Ready time UTC: 2026-10-22T02:41:11.564451+00:00
- Duration: 21250.833197279s; verified media bytes: 5340378492.
- Measured extraction decode: 1762.683814s; embedding: 25.198832s; extraction wall (including overlapped transfer wait): 1851.833955s. Preparation including selective transfer: 940.856030s. These overlap; do not sum as elapsed wall time.
- Final verification:7 tests PASS,0 skipped; data/tests_final.log and data/final_validation.json. Full NPZ schema/dtypes, media+feature hashes, fingerprint mismatch rejection, source isolation, immutable labels/masks, actual PTS and locality verified. Final test wall: 22.285746s.
- CPU encoder replay first4 samples max absolute error: 7.62939453125e-06 (tolerance1e-4). This is encoder verification, separate from Worker2's TCN replay1e-5 contract.

Commands: CUDA Python prepare_data.py --fetch; CUDA Python extract_features.py --stream; CUDA Python data/finish_data.py (runs unittest discovery, publishes marker only after full pass). Code snapshots and environment versions are in data/source_snapshot/ and data/environment.json. Per-clip extraction commands, times, PTS endpoints and SHA/fingerprint receipts are in features/<clipSHA>.json. Raw NPZ features contain no labels. data/frozen/ preserves original source JSON/CSV/provider receipts and pointers. All source human-review flags remain false.

Limitations: unreviewed AI-reference experiment, not human accuracy; test is4 originals from4 external recorded groups; TRAIN has one broad group and strict group OOF is unavailable; first/current spatial differences downsample224->96 and have no small-event recovery guarantee; support intervals are endpoint hulls of discrete observations. Original full-source identities are preserved, while bytes verified are the65 retained clips; untrimmed originals were not downloaded. No new encoder/provider call, push/merge or AWS change. Local uncommitted/unshared artifacts only.

Worker1 data/features scope complete. Worker2 owns training/evaluation; coordinator owns integration and Jira completion. No protocol/ownership expansion question remains.

## Final handoff and discrete-support limitation

Coordinator and Worker2 were notified of full READY, hashes,7 passing tests and released GPU after extractor process exit0. Observed extractor Python peak working set:1,840,689,152 bytes (Windows process peak, excludes FFmpeg child/OS cache); GPU peak was not measured. See data/runtime_observations.json.

Coordinator preflight found these TRAIN clips have no valid discrete1Hz supervised support under unchanged closed masks: `7a241fdfdf9e89095fb360eae7d0c936b0ffc55601c85da9654b12691459ee85`, `837f4c4da776ca6515e26371540c945d1169f355aa3b7135b359cff9d3e9503b`, `a4af9dc8ac336925ac4fc168863734f8383bc5be3f7e793a6d5dd93c7b82b947`. They remain in the65-clip dataset/cache unchanged. Worker2 records their exclusion only from common supervised update sampling, keeping the fixed400-update budget and reporting effective originals. See coordination/train_mask_preflight.json; its preliminary checked count is not a claim of complete final audit. No source or mask was changed.
