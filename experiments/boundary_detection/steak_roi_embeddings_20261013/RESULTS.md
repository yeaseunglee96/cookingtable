# Steak video: region-focused embeddings and full transition suite

Date: 2026-10-13. Video: `U84grB8u_-k`, 137.28 playback seconds.
Source: [local steak video](../../../video/스테이크_352p_02m17s_10b48d988190/스테이크_352p_02m17s_10b48d988190.mp4).

## Goal and definitions

The project goal is to select cooking-transition evidence for efficient downstream VLM recipe
generation. This experiment evaluates transition timestamps before recipe labeling.

- **Total reference answer count: 36 transition timestamps.** These mark starts and ends of
  actions/states; they are not a count of 36 recipe steps. They are an assistant-reviewed draft,
  pending independent human verification.
- **138 sampled frames:** one frame per second across the source video.
- **552 saved embeddings:** four input representations of those same 138 timestamps.
- **Manual crop:** a rectangle chosen by assistant visual inspection once, then applied at
  identical coordinates to every sampled frame before embedding. On the 640×352 source its
  half-open pixel bounds are `[38, 3, 423, 289]` (`x0, y0, x1, y1`). This is manual region
  initialization, not manually selected transition timestamps.
- **YOLOE crop:** a pan rectangle automatically initialized from the strongest sufficiently
  confident calibration detection. Padded bounds are `[49, 0, 440, 296]`.
- **YOLOE masked crop:** that same crop, with the background blurred outside a fixed filled
  pan contour. Food holes in the raw container mask were filled to retain the food.
- **Candidates:** predicted transition timestamps. K-means K means cluster count, so it does
  not necessarily equal the number of candidates.
- **Matched:** one-to-one reference matches within the stated timing tolerance. The main
  tolerance is ±2 seconds; ±1 and ±5 seconds were also scored.
- **Unmatched:** candidate count minus matches. Precision is matched/candidates, recall is
  matched/36, and F1 is their harmonic mean.

## Main results

The highest exploratory F1 is **83.8%**, with manual crop + numeric time-weighted K-means
(`K=32`, `n_init=30`, time weight `2`, random seed `42`): 31/36 references matched,
38 candidates, 7 unmatched, 81.6% precision, 86.1% recall, and 0.481-second mean error
among matched predictions.

The best YOLOE-crop result is **83.3%**, using visual K-means (`K=16`, `n_init=10`, seed `42`):
30/36 references matched, 36 candidates, and 6 unmatched. Its best K=24 setting reached
79.5% F1 (`n_init=30`).

At a 30-candidate limit, manual crop + RBF temporal tree matched 27/36 with 30 candidates:
90% precision, 75% recall, 81.8% F1. At a 20-candidate limit, ranked time-weighted switches
on the YOLOE crop matched 19/36 with 20 candidates: 95% precision, 52.8% recall.

Best F1 by representation: whole frame 81.6%, manual crop 83.8%, YOLOE crop 83.3%,
YOLOE masked crop 78.9%. Masking showed no consistent improvement.

## Encoder and localization setup

EmbeddingGemma 2, maximum image-token cap 280, full 768 dimensions, normalized FP32 stored
vectors, bfloat16 inference on an NVIDIA RTX 4070 Laptop GPU. Effective image tokens for the
first frame were 264 for whole frames and 266 for each crop condition. Token cap is a local
encoder setting, separate from downstream VLM API billing.

YOLOE checkpoint: `yoloe-11s-seg.pt`, Ultralytics 8.4.93. Object-name prompts:
`["frying pan", "wok", "cooking pot"]`. It found a qualifying pan on only 1/8 calibration
frames, at 90 seconds (confidence 0.483). The automatic region is a static clear-view seed;
it does not track pan movement, remove occluding hands, or segment individual ingredients.
Single-name probes for `pan`, `grill pan`, `frying pan`, and `skillet` did not provide
consistent per-frame localization.

The suite reuses these cached GPU embeddings. Its four CPU algorithm sweeps totaled
approximately 99 seconds. No new embeddings, VLM calls, neural training, or recipe outputs
were generated during the full suite.

## Full suite detail

Completed 3,632 comparisons: 908 settings on each of four cached ROI representations, across 20 algorithm/control categories. 138 frames at 1 FPS, image-token cap 280, 768-dimensional EmbeddingGemma 2 vectors. No re-embedding, neural training, or VLM calls.

Matching: maximum one-to-one count at ±1/±2/±5 seconds. Main table uses ±2 seconds and 36 assistant-reviewed reference points. Winners are selected and scored on the same video; these are exploratory results.

## Best setting per algorithm/control

Each row selects across all four representations and its entire parameter grid. Candidate counts differ; use the budget-limited table for a constrained comparison.

| Method | Input | Candidates | Matched | Unmatched | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| Timestamp-weighted K-means | Manual crop | 38 | 31 | 7 | 81.6% | 86.1% | 83.8% |
| K-means | YOLOE crop | 36 | 30 | 6 | 83.3% | 83.3% | 83.3% |
| RBF kernel PELT | Manual crop | 36 | 30 | 6 | 83.3% | 83.3% | 83.3% |
| RBF temporal tree | Manual crop | 30 | 27 | 3 | 90.0% | 75.0% | 81.8% |
| RBF optimal fixed-count segmentation | Whole frame | 40 | 31 | 9 | 77.5% | 86.1% | 81.6% |
| L2 temporal tree | YOLOE crop | 40 | 30 | 10 | 75.0% | 83.3% | 78.9% |
| K-means temporal tree | Whole frame | 40 | 30 | 10 | 75.0% | 83.3% | 78.9% |
| Bottom-up segmentation | Manual crop | 28 | 25 | 3 | 89.3% | 69.4% | 78.1% |
| L2 PELT | YOLOE crop | 26 | 24 | 2 | 92.3% | 66.7% | 77.4% |
| Uniform candidates | Identical across inputs | 50 | 33 | 17 | 66.0% | 91.7% | 76.7% |
| Flat K-means, ranked switches | YOLOE crop | 30 | 25 | 5 | 83.3% | 69.4% | 75.8% |
| Ranked time-weighted cluster switches | YOLOE crop | 25 | 23 | 2 | 92.0% | 63.9% | 75.4% |
| Binary segmentation | YOLOE crop | 25 | 23 | 2 | 92.0% | 63.9% | 75.4% |
| Ranked visual cluster switches | YOLOE crop | 31 | 25 | 6 | 80.6% | 69.4% | 74.6% |
| TW-FINCH | Whole frame | 30 | 24 | 6 | 80.0% | 66.7% | 72.7% |
| RTP-inspired | Whole frame | 60 | 34 | 26 | 56.7% | 94.4% | 70.8% |
| Sliding-window detection | YOLOE crop | 21 | 20 | 1 | 95.2% | 55.6% | 70.2% |
| Visual-change peaks | Manual crop | 20 | 19 | 1 | 95.0% | 52.8% | 67.9% |
| Graph g.SBS + ep-BIC | YOLOE crop | 10 | 10 | 0 | 100.0% | 27.8% | 43.5% |
| Every sampled interior boundary | Identical across inputs | 137 | 36 | 101 | 26.3% | 100.0% | 41.6% |

## Best per representation

| Input | Method | Parameters | Candidates | Matched | F1 |
|---|---|---|---:|---:|---:|
| Whole frame | RBF optimal fixed-count segmentation | {"budget": 40, "gamma_factor": 0.5, "minimum_frames": 2} | 40 | 31 | 81.6% |
| Manual crop | Timestamp-weighted K-means | {"k": 32, "n_init": 30, "time_weight": 2} | 38 | 31 | 83.8% |
| YOLOE crop | K-means | {"k": 16, "n_init": 10} | 36 | 30 | 83.3% |
| YOLOE masked crop | RBF kernel PELT | {"minimum_frames": 2, "penalty": 0.35, "gamma_factor": 2} | 40 | 30 | 78.9% |

## Candidate-budget limits

Settings must produce at most the cap. These are best-of-grid estimates on the same video, and candidate budgets do not equal selected-image counts or VLM billing tokens.

| Cap | Input | Method | Actual candidates | Matched | Precision | Recall | F1 |
|---:|---|---|---:|---:|---:|---:|---:|
| 10 | YOLOE crop | Graph g.SBS + ep-BIC | 10 | 10 | 100.0% | 27.8% | 43.5% |
| 20 | YOLOE crop | Ranked time-weighted cluster switches | 20 | 19 | 95.0% | 52.8% | 67.9% |
| 30 | Manual crop | RBF temporal tree | 30 | 27 | 90.0% | 75.0% | 81.8% |
| 40 | Manual crop | Timestamp-weighted K-means | 38 | 31 | 81.6% | 86.1% | 83.8% |
| 50 | Manual crop | Timestamp-weighted K-means | 38 | 31 | 81.6% | 86.1% | 83.8% |

## Parameters of every method winner

- **Timestamp-weighted K-means / Manual crop**: `{"k": 32, "n_init": 30, "time_weight": 2}`
  Timestamps (seconds): 3, 13, 18, 21, 23, 24, 29, 30, 40, 47, 48, 50, 52, 55, 56, 58, 62, 71, 72, 74, 75, 76, 79, 80, 81, 82, 84, 85, 87, 90, 93, 94, 104, 105, 106, 112, 125, 135
- **K-means / YOLOE crop**: `{"k": 16, "n_init": 10}`
  Timestamps (seconds): 3, 5, 11, 12, 13, 18, 21, 24, 25, 29, 30, 40, 47, 48, 52, 53, 55, 56, 58, 71, 72, 74, 75, 79, 82, 84, 86, 90, 93, 94, 104, 105, 106, 107, 125, 135
- **RBF kernel PELT / Manual crop**: `{"minimum_frames": 1, "penalty": 0.2, "gamma_factor": 0.5}`
  Timestamps (seconds): 3, 13, 18, 21, 23, 24, 29, 30, 40, 47, 48, 50, 52, 55, 56, 58, 62, 71, 72, 74, 75, 76, 79, 80, 82, 84, 87, 90, 93, 104, 105, 106, 111, 125, 129, 135
- **RBF temporal tree / Manual crop**: `{"budget": 30, "minimum_frames": 2, "gamma_factor": 0.5}`
  Timestamps (seconds): 3, 13, 18, 21, 24, 30, 40, 47, 50, 52, 55, 58, 62, 71, 73, 75, 77, 79, 82, 84, 86, 88, 90, 93, 104, 106, 111, 125, 129, 135
- **RBF optimal fixed-count segmentation / Whole frame**: `{"budget": 40, "gamma_factor": 0.5, "minimum_frames": 2}`
  Timestamps (seconds): 3, 5, 7, 10, 13, 18, 21, 24, 28, 30, 34, 40, 42, 46, 48, 50, 52, 54, 56, 58, 60, 62, 69, 71, 73, 75, 79, 82, 84, 87, 89, 91, 93, 98, 104, 106, 111, 123, 129, 135
- **L2 temporal tree / YOLOE crop**: `{"budget": 40, "minimum_frames": 1, "gamma_factor": null}`
  Timestamps (seconds): 3, 13, 18, 21, 23, 24, 29, 30, 36, 40, 47, 48, 50, 52, 53, 55, 56, 58, 62, 71, 72, 74, 75, 76, 79, 80, 82, 84, 87, 90, 93, 94, 98, 104, 105, 106, 107, 125, 129, 135
- **K-means temporal tree / Whole frame**: `{"budget": 40, "minimum_frames": 2, "gamma_factor": null}`
  Timestamps (seconds): 3, 6, 10, 13, 15, 17, 19, 24, 28, 30, 34, 40, 42, 46, 48, 50, 53, 55, 58, 60, 62, 69, 71, 73, 75, 77, 79, 82, 84, 87, 89, 91, 93, 95, 104, 107, 111, 123, 128, 135
- **Bottom-up segmentation / Manual crop**: `{"minimum_frames": 1, "penalty": 0.1}`
  Timestamps (seconds): 3, 13, 18, 23, 24, 29, 30, 40, 48, 50, 55, 56, 58, 71, 72, 74, 75, 79, 80, 82, 84, 87, 93, 104, 105, 106, 125, 135
- **L2 PELT / YOLOE crop**: `{"minimum_frames": 1, "penalty": 0.1}`
  Timestamps (seconds): 3, 13, 18, 21, 23, 24, 29, 30, 40, 52, 55, 58, 71, 72, 75, 79, 82, 84, 86, 90, 93, 104, 105, 106, 125, 135
- **Uniform candidates / YOLOE crop**: `{"budget": 50}`
  Timestamps (seconds): 3, 5, 8, 11, 13, 16, 19, 21, 24, 27, 30, 32, 35, 38, 40, 43, 46, 48, 51, 54, 56, 59, 62, 64, 67, 70, 73, 75, 78, 81, 83, 86, 89, 91, 94, 97, 99, 102, 105, 107, 110, 113, 116, 118, 121, 124, 126, 129, 132, 134
- **Flat K-means, ranked switches / YOLOE crop**: `{"budget": 30, "minimum_frames": 1, "k": 31}`
  Timestamps (seconds): 3, 13, 18, 23, 24, 29, 30, 40, 48, 50, 52, 53, 55, 56, 58, 71, 72, 74, 75, 79, 80, 81, 82, 84, 90, 93, 104, 105, 106, 135
- **Ranked time-weighted cluster switches / YOLOE crop**: `{"budget": 30, "novelty_radius_frames": 4, "separation_seconds": 2, "minimum_score": 0}`
  Timestamps (seconds): 3, 13, 18, 21, 24, 30, 40, 48, 50, 52, 56, 58, 62, 71, 73, 75, 79, 82, 84, 87, 90, 93, 106, 125, 135
- **Binary segmentation / YOLOE crop**: `{"minimum_frames": 1, "penalty": 0.1}`
  Timestamps (seconds): 3, 13, 18, 21, 23, 24, 29, 30, 40, 47, 58, 71, 72, 75, 79, 82, 84, 87, 90, 93, 104, 105, 106, 125, 135
- **Ranked visual cluster switches / YOLOE crop**: `{"budget": 40, "novelty_radius_frames": 4, "separation_seconds": 2, "minimum_score": 0}`
  Timestamps (seconds): 3, 6, 10, 13, 18, 21, 24, 30, 40, 42, 47, 50, 52, 56, 58, 60, 71, 75, 77, 79, 82, 84, 87, 90, 93, 98, 104, 106, 126, 128, 135
- **TW-FINCH / Whole frame**: `{"mode": "author requested-cluster merge", "target_clusters": 31, "effective_target": 31, "actual_clusters": 31}`
  Timestamps (seconds): 3, 6, 10, 13, 18, 24, 30, 34, 40, 42, 48, 50, 53, 55, 58, 60, 62, 71, 75, 79, 82, 84, 87, 89, 93, 105, 111, 123, 128, 135
- **RTP-inspired / Whole frame**: `{"half_window_frames": 5, "minimum_frames": 2, "gap_threshold": 0.04}`
  Timestamps (seconds): 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45, 47, 49, 51, 53, 55, 57, 59, 61, 63, 65, 67, 69, 71, 73, 75, 77, 79, 81, 83, 85, 87, 89, 91, 93, 95, 111, 113, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133, 135
- **Sliding-window detection / YOLOE crop**: `{"radius_frames": 3, "gain_threshold": 0.1, "separation_frames": 1}`
  Timestamps (seconds): 3, 13, 18, 21, 24, 30, 40, 47, 52, 55, 58, 71, 75, 79, 82, 84, 87, 90, 93, 106, 135
- **Visual-change peaks / Manual crop**: `{"budget": 20, "novelty_radius_frames": 4, "separation_seconds": 2, "minimum_score": 0}`
  Timestamps (seconds): 3, 13, 17, 24, 30, 40, 46, 50, 52, 58, 71, 75, 79, 82, 88, 93, 105, 125, 129, 135
- **Graph g.SBS + ep-BIC / YOLOE crop**: `{"graph": "paper", "minimum_interval": 10, "alpha": 0.05, "penalty_c": 1, "selection": "ep-BIC"}`
  Timestamps (seconds): 13, 24, 30, 40, 58, 76, 93, 103, 128, 135
- **Every sampled interior boundary / YOLOE crop**: `{}`
  Timestamps (seconds): 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137

## Interpretation

Cropping, masking, and algorithm hyperparameters interact. The method table tunes all of these on one video and does not isolate crop effects. The CSV permits comparison of identical settings across input conditions.

K-means K denotes clusters; tree/fixed-count budgets denote boundaries. Numeric timestamp weighting adds a normalized time feature; it does not embed timestamp text. A winning time weight of zero is a visual-only result.

RTP and temporal-tree methods are adaptations. TW-FINCH uses vendored author code plus explicit adapters. The graph method substitutes 999-permutation scan thresholds and excludes singular covariance splits; adjacent-frame dependence prevents interpreting its p-values as semantic confidence.

The steak recording is time-compressed with readable cooking overlays, title cards, and closed lids. The reference is an assistant draft rather than independent human ground truth. Neither recipe quality nor actual VLM token savings is measured.

Validation independently checks all 10,896 score rows through a separate augmenting-path matcher; 516 PELT objectives agree with unpruned DP. Input hashes, candidate timestamps, actual hierarchy geometry, and complete setting coverage pass.

All results: all-results.json / all-scores.csv. Method/input winners and cap curves: summary.json. Hierarchies and graph traces are retained in each condition folder.

## All methods by input

Every cell selects parameters on the same steak video at ±2 seconds; candidate counts can differ.

| Method | Whole frame | Manual crop | YOLOE crop | YOLOE masked crop |
|---|---:|---:|---:|---:|
| Timestamp-weighted K-means | 79.5% | 83.8% | 83.3% | 78.0% |
| K-means | 78.9% | 76.5% | 83.3% | 75.0% |
| RBF kernel PELT | 81.0% | 83.3% | 80.6% | 78.9% |
| RBF temporal tree | 76.3% | 81.8% | 78.9% | 78.9% |
| RBF optimal fixed-count segmentation | 81.6% | 78.9% | 78.8% | 78.9% |
| L2 temporal tree | 76.3% | 78.9% | 78.9% | 76.7% |
| K-means temporal tree | 78.9% | 78.8% | 78.8% | 76.7% |
| Bottom-up segmentation | 75.8% | 78.1% | 77.4% | 71.6% |
| L2 PELT | 71.9% | 76.2% | 77.4% | 68.8% |
| Uniform candidates | 76.7% | 76.7% | 76.7% | 76.7% |
| Flat K-means, ranked switches | 74.4% | 71.1% | 75.8% | 71.1% |
| Ranked time-weighted cluster switches | 64.4% | 63.3% | 75.4% | 61.3% |
| Binary segmentation | 71.9% | 72.4% | 75.4% | 66.7% |
| Ranked visual cluster switches | 73.0% | 73.8% | 74.6% | 66.7% |
| TW-FINCH | 72.7% | 72.7% | 69.7% | 69.7% |
| RTP-inspired | 70.8% | 66.7% | 67.5% | 69.4% |
| Sliding-window detection | 65.5% | 63.0% | 70.2% | 65.5% |
| Visual-change peaks | 65.6% | 67.9% | 65.6% | 65.6% |
| Graph g.SBS + ep-BIC | 28.6% | 40.0% | 43.5% | 40.0% |
| Every sampled interior boundary | 41.6% | 41.6% | 41.6% | 41.6% |


## Recorded artifacts

- [Selected settings and transition timestamps](selected_predictions.json)
- [Validation record](validation.json)
- Original complete numeric outputs remain in
  `C:/Users/SSAFY/projects/Robotable/outputs/roi_embeddings/steak/full-suite/`:
  `all-results.json`, `all-scores.csv`, `config.json`, `summary.json`, and per-condition
  hierarchies/graph traces. The four NPZ embedding caches remain in its parent `features/`.
- Experiment code and setup remain in
  `C:/Users/SSAFY/projects/Robotable/experiments/roi_embeddings/`.

This Git snapshot contains the Markdown result tables, winning parameter/timestamp exports,
and validation record. It does not embed the model checkpoints or raw video.
