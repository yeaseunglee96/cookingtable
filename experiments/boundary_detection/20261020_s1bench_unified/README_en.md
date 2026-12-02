# S1 transition-candidate benchmark on S15P31E109/Dataset

This folder benchmarks label-blind transition-timestamp detectors on the 32 human-reviewed videos in `S15P31E109/Dataset` (`Dataset/manifest.csv`, 451 intervals, 419 boundary timestamps). Every method is scored the same way: on the same videos, against the same ground truth, at the same candidate budgets, and with the same matcher.

```text
s1_methods/
  docs/                 S1 method guide and full code archive (verbatim copies)
  archive/outputs, work 64 archived S1 experiment scripts, SHA-256 verified against docs/
  s1bench/              benchmark package: dataset, decoding, methods, evaluation
  tools/                audit, run.py wrapper and import, spreadsheet comparison, tables
  tests/                unit tests (matcher, KTS, PELT budget search, time parsing)
  results/unified/      main result: candidates/, metrics_starts.json, summary_starts.csv
  results/e109_run_all32/        장효준's run.py on all 32 videos (protocol, scores, rankings)
  results/ablation_egemma_roi_bf16/  same benchmark with the earlier crop/bf16 EmbeddingGemma input
  results/xlsx_compare/ scores against the separate 정답 spreadsheet (13 videos)
  results/viz/, logs/   figures and run logs
  cache/                per-video feature caches (not versioned; rebuilt on demand)
```

`archive/` is kept byte-identical for provenance. Its scripts still hard-code the old 4-video layout, so don't run them against Dataset.

## Protocol

- **Ground truth:** every interval start except each video's first, taken from `Dataset/annotations/*/labels_*.csv`. Each CSV is checked against `annotation_sha256` in the manifest. Only timestamps are evaluated; label text is never used. All 32 videos count as equal truth, whatever their provenance. The intervals have no gaps, so interval ends add nothing.
- **Budgets:** k = round(rate × duration / 60) candidates, for 2, 4 and 8 per minute. Fixed-setting methods report under `preset`; FlowGEBD's unbudgeted set is `raw`, and every-second coverage is `dense`.
- **Matching:** one-to-one, maximizing matches and then minimizing total error, at ±0.5/1/3/5 s. Precision, recall and F1 are pooled over videos; `macro_f1` averages per-video F1.
- **Label-blind:** the predict phase writes `candidates/<video_id>.json` without opening any label. Only the evaluate phase reads labels.
- **Inputs:**
  - Pixel and CLIP methods use the caption-free central ROI of a 320×180 decode (180×320 for portrait), as in the archive. The ROI fractions were tuned on landscape layouts.
  - EmbeddingGemma-2 methods use full frames at native resolution, 1 fps, FP32, with a 280-token image cap, matching how `portable-transition-tests` embedded its cooking video. `cache/*.egemma2_280tok_full_1fps_fp32.npz` holds the features; the tag is recorded in each candidate file.
  - Every 1 fps signal is every 4th frame of the fps=4 stream, so all methods share timestamps.

## Run

| Environment | Used for |
|---|---|
| `miniforge3/envs/computer_vision` | pixel methods, evaluation, tools |
| `Robotable/.venv-gpu` (transformers 5) | EmbeddingGemma and CLIP methods |
| `Robotable/.venv-e109run` (adds `ruptures`, `imageio-ffmpeg`, `openpyxl`) | 장효준's `run.py` and the spreadsheet reader |

`ffmpeg` must be on PATH, or set `S1_FFMPEG`. The dataset repo is found automatically, or set `S1_DATASET_REPO`. Videos still stored as Git LFS pointers are skipped; fetch them with `git lfs pull --include="Dataset/videos/**" --exclude=""` in the dataset repo.

```powershell
$cv  = 'C:\Users\SSAFY\miniforge3\envs\computer_vision\python.exe'
$gpu = '..\.venv-gpu\Scripts\python.exe'
& $cv -m s1bench run --out results/unified --methods default            # pixel/flow/FlowGEBD methods
$env:S1_EGEMMA_INPUT='full'; $env:S1_EGEMMA_DTYPE='float32'
& $gpu -m s1bench run --out results/unified --methods egemma,ptt,clip --predict-only
& $cv tools/import_e109_candidates.py --run-dir results/e109_run_all32 --out results/unified
& $cv -m s1bench evaluate --out results/unified --tolerances 0.5,1,3,5
& $cv tools/report_table.py results/unified/summary_starts.csv --tol 5
& $cv tools/audit.py --out results/unified --e109-run results/e109_run_all32 --egemma-cache egemma2_280tok_full_1fps_fp32
& $cv -m unittest discover -s tests -v
```

Candidate files act as a cache, so only missing methods are computed unless you pass `--force`. Method groups for `--methods` are `default`, `clip`, `egemma`, `ptt` and `all`.

## Methods (59)

| Group | Methods | Source |
|---|---|---|
| Baseline | `uniform` | archive |
| Frame difference / flow | `frame_difference_1fps`, `_4fps`, `_4fps_160`, `_6fps_160`, `_4fps_refined`, `optical_flow_4fps`, `multiscale_hybrid_4fps` | archive `reproduce_*` scripts |
| FlowGEBD (independent, not official) | `flowgebd_pt`, `_fn`, `_ensemble` (+ `raw`) | `reproduce_flowgebd_paper_near.py` |
| CLIP ViT-B/32 | `clip_kts_1fps`, `clip_local_similarity_1fps`, `clip_pelt_budget`, `clip_rbf_pelt_budget` | archive; PELT from `reproduce_pelt.py` |
| EmbeddingGemma-2 | `egemma_kts_1fps`, `egemma_local_similarity_1fps`, `egemma_window_change_1fps`, `egemma_grouping_1fps`, `egemma_tree_1fps` | `robotable_videotree` |
| portable-transition-tests on EmbeddingGemma | `ptt_rbf_tree`, `ptt_l2_tree`, `ptt_kmeans_tree`, `ptt_flat_kmeans_ranked`, `ptt_twfinch`, `ptt_visual_peaks`, `ptt_l2_pelt_budget`, `ptt_rbf_pelt_budget` (budgeted); `ptt_kmeans`, `ptt_time_kmeans`, `ptt_l2_pelt`, `ptt_rbf_pelt`, `ptt_binary_seg`, `ptt_bottomup_seg`, `ptt_rtp`, `ptt_sliding_window`, `ptt_graph` (kit cooking presets); `ptt_dense` | the kit's own code, imported unchanged |
| 장효준 weekend `run.py` | 21 `e109_*` rankers: Lab/HSV/PMSC/feature windows, ABD/Foote-style, entry proxies, fixed-grid PELT | run unmodified, then imported at s1bench budgets |

- **Budget-matched PELT** searches the penalty per video and budget until the cut count is closest to k, preferring fewer. This is the archive's rule; labels are never read, and the chosen penalties are stored under `meta`.
- **Some methods return fewer than k by design:** `egemma_grouping` and `egemma_tree` (cluster or leaf changes only) and `e109_pelt_lab_fixed_grid`.
- **TW-FINCH can exceed k slightly,** because clusters can be non-contiguous.
- **The tree methods report the midpoint between frames,** 0.5 s earlier than the others. That only matters at ±0.5 s.

### 장효준's run.py

`tools/run_e109_weekend_dataset32.py` imports `experiments/boundary_detection/20261016_S15P31E109-31_weekend/run.py` unmodified; its SHA-256 is recorded in `protocol.json`. It changes input selection only:
- Inputs come from `Dataset/manifest.csv` alone, without the extra `video/` scan.
- `--all-reviewed` admits all 32 human-reviewed videos, not only `human` / `human_reviewed_ai` provenance. It relabels provenance in a private copy of the `json` module, and `protocol.json` keeps the true type.

No model is called; `embed.py` and `s2_probe.py` are not run. Since 장효준's own run, `run.py` has changed only in input-path handling (commit `457cc7b2`). Rerunning it on his 13 videos reproduced all 858 candidate scores and 132 aggregate rows exactly. The rankings of the 13 shared videos are identical in the 32-video run (286/286 lists). `ranked_candidates.json` stores the label-blind rankings that the import uses.

## Results (`results/unified`, 32 videos, 4 per minute, ±5 s)

| Method | P | R | F1 |
|---|---|---|---|
| egemma_kts_1fps | 0.493 | 0.697 | **0.578** |
| ptt_rbf_tree | 0.493 | 0.697 | **0.578** |
| ptt_l2_pelt_budget | 0.493 | 0.690 | 0.575 |
| ptt_rbf_pelt_budget | 0.493 | 0.687 | 0.574 |
| ptt_l2_tree | 0.485 | 0.685 | 0.568 |
| egemma_window_change_1fps | 0.471 | 0.666 | 0.552 |
| egemma_local_similarity_1fps | 0.470 | 0.663 | 0.550 |
| clip_rbf_pelt_budget | 0.451 | 0.630 | 0.525 |
| clip_kts_1fps | 0.446 | 0.630 | 0.522 |
| e109_lab_tw5 (best run.py ranker) | 0.439 | 0.621 | 0.514 |
| frame_difference_4fps | 0.424 | 0.599 | 0.496 |
| uniform | 0.346 | 0.489 | 0.406 |

`results/unified/summary_starts.csv` has every method, budget and tolerance.

How to read these:
- **Methods are selected and scored on the same 32 videos, with no held-out split.** Treat differences under about 0.01 as ties.
- **F1 depends on how the per-minute budget compares with each video's label density.** Recipe-step labels (about 1–2 boundaries per minute) cap precision, and tightly clustered "adding → cooking" boundaries cap recall.
- **The separate spreadsheet answers** (`tools/compare_xlsx_answers.py`) are about 1.7× denser. They contain 93% of the Dataset boundaries on the shared videos. Against them, `egemma_kts` scores F1 0.682 (P 0.853), but uniform rises by a similar amount. Compare methods by their gap over uniform at the same budget.

## Verification

- `tools/audit.py` checks four things:
  - **Candidate lists:** sorted, no duplicates, finite and in range; counts against the budget; method coverage.
  - **Ground truth:** label totals, and `starts-distinct` against `run.py`'s references.
  - **Matcher and import:** s1bench's matcher reproduces `run.py`'s own true-positive counts, and the `e109_*` lists equal its rankings.
  - **Features:** feature-cache lengths, KTS recomputed from caches, and that the PELT penalties are recorded.
- `tests/` covers the matcher (against an exhaustive search), KTS, the 3 s peak spacing, the budget search and the spreadsheet time parser.
- On the kit's own cooking embeddings, the `ptt_*` wrappers reproduce `portable_runner.py` predictions exactly (13/13 presets).

Not covered: 560-token embeddings, FLUSS/FLOSS, BOCPD, trained UBoCo, TransNet V2, query-guided VideoTree, DINOv3 (gated model), and the steak-specific archive experiments (recipe text, HOI, fusion, adaptive sampling).
