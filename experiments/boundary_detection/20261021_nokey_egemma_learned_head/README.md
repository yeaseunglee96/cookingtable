# Learned head on frozen EmbeddingGemma-2 features (handoff rows B/C/D)

Jira: none (nokey) · Reference labels: personal human-reviewed Dataset labels · Model API calls: 0 · New feature extraction: none

> **종합 보고서:** 이 폴더(사다리 B/C/D)와 이어진 InternVideo-Next·학습 융합 실험은 [보고서](../20261021_nokey_internvideo_next_features/report/report.md)와 [방법 설명](../20261021_nokey_internvideo_next_features/report/METHODS.md)에 함께 정리했습니다. 인코더 적응(E/F)은 [계획서](PLAN_rows_EF.md)만 있고 실행하지 않았습니다.

**Question.** Does the -91 learned TCN head beat label-blind EmbeddingGemma PELT/KTS when it is trained on the frozen EmbeddingGemma-2 1fps features we already have? These are rows B/C/D of the ablation ladder in §11 of `GEBD_EmbeddingGemma2_Research_Handoff.md`. The answer decides whether encoder fine-tuning (rows E–H) is worth trying.

**Answer (development data, no held-out test): no, not overall.** The best variant, D, beats `ptt_rbf_pelt_budget` only at 2 per minute. Across all 32 videos at 2/min, ±5 s, pooled F1 is +0.049 with 95% CI [+0.004, +0.095]. At ±1 s the difference is +0.014 [−0.039, +0.062]. At 4 per minute the head ties PELT at ±5 s and loses at ±1 s. At 8 per minute it is clearly worse. The raw-embedding head (B) is worse than PELT almost everywhere. The handcrafted similarity inputs (C, D) do much better than raw embeddings, but they still don't beat the training-free EmbeddingGemma baselines.

## Runs

| Run | Videos | Purpose |
|---|---|---|
| [runs/20261021_bcd_v1](runs/20261021_bcd_v1/results.md) | all 32 (419 boundaries) | Main result, as the task asked |
| [runs/20261021_bcd_excl15_v1](runs/20261021_bcd_excl15_v1/results.md) | 15 (276 boundaries) | Added at the user's request on 2026-10-21: drops the videos labelled by 장효준 and 박재현 (manifest `annotator`) and 필라프_3 (`sha256-e65db103d9c6`), from both training and scoring |

Each run directory holds `protocol.json`, `training_receipts.json` (one entry per fold × seed, with ids, best step and validation curve), `oof_scores_<variant>.npz`, `candidates/<video_id>.json`, `metrics_starts.json`, `summary_starts.csv`, `bootstrap_vs_pelt.json`, `observation_A_matched.json`, `results.md` and logs.

## Key numbers (32 videos, pooled F1; full tables in results.md)

| Method | Params | 2/min ±1 s | 2/min ±5 s | 4/min ±1 s | 4/min ±5 s | 8/min ±1 s | 8/min ±5 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| B: raw 768 → TCN | 33,953 | 0.343 | 0.533 | 0.324 | 0.552 | 0.248 | 0.432 |
| C: TSM ±8 (16) → TCN | 9,889 | 0.402 | 0.510 | 0.425 | 0.574 | 0.331 | 0.459 |
| D: TSM + Δ1/2/4 → TCN | 83,617 | **0.446** | **0.591** | 0.423 | **0.594** | 0.302 | 0.444 |
| ptt_rbf_pelt_budget | 0 | 0.433 | 0.542 | **0.461** | 0.574 | **0.381** | **0.472** |
| egemma_kts_1fps | 0 | 0.413 | 0.530 | 0.455 | 0.578 | 0.363 | 0.466 |
| uniform | 0 | 0.063 | 0.293 | 0.092 | 0.406 | 0.140 | 0.452 |

The baseline rows reproduce the unified benchmark exactly (PELT 0.461 / 0.574, KTS 0.455 / 0.578 at 4/min). `results.md` also has ±0.5/3 s, macro F1 per video, and the supplementary BC row (raw + TSM).

**D minus PELT (group bootstrap, 22 source groups, 10,000 resamples), pooled F1 [95% CI]:**
- 2/min: ±1 s +0.014 [−0.039, +0.062]; ±5 s +0.049 [+0.004, +0.095]. D wins 17 videos and loses 7 at ±5 s.
- 4/min: ±1 s −0.037 [−0.083, −0.000]; ±5 s +0.019 [−0.012, +0.044].
- 8/min: ±1 s −0.078 [−0.115, −0.051]; ±5 s −0.028 [−0.060, −0.005].

**15-video subset:** the pattern is the same and slightly weaker for the head. D minus PELT at 2/min ±5 s is +0.042 [−0.014, +0.094]. At 4/min the CIs straddle zero at ±5 s; at ±1 s D and C lose. Every learned variant is worse at 8/min. KTS and PELT stay within ±0.02 of each other.

**-91 observation metric A, at -91's exact per-video frame counts** (native DINO PELT controls, common 32):

| Cap/min | Frames | native DINO PELT | -91 DINO fusion TCN | B | C | D |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 322 | 12.8% | 20.2% | 13.3% | 15.2% | 17.8% |
| 3 | 908 | 24.0% | 39.7% | 20.2% | 28.8% | 33.2% |
| 6 | 1781 | 36.4% | 53.4% | 25.3% | 37.2% | 39.5% |
| 12 | 3414 | 55.6% | 63.1% | 39.0% | 53.4% | 49.3% |

On A, the EmbeddingGemma heads beat native DINO PELT at low budgets (C, D) but stay well below the -91 heads. This comparison is structurally unfavourable to them. A rewards a 2fps pair that brackets the boundary, but a 1fps score can only place pairs at fixed half-integer positions, whereas -91 scored every 2fps step. The -91 inputs also include pixel frame differences. Read it as a relative check only, not a verdict on the encoder.

## Spreadsheet answer labels (added 2026-10-21)

[runs/20261021_spreadsheet_v1](runs/20261021_spreadsheet_v1/results.md) (`spreadsheet.py`) rescores every candidate list against the 로보터블 spreadsheet answers. That covers all unified s1bench methods plus heads B/C/D/BC from both head runs. It uses the 13 sheets that map to Dataset videos, with 410 boundaries; the Dataset labels on the same videos have 241. The two 김치우동 sheets have no Dataset video. The labels come from `references/spreadsheet/labels/*.csv`, which already include the 리조또3 correction. Each cell also shows the Dataset-label F1 on the same videos. `excl10` drops 장효준, 박재현 and 필라프_3. The bootstrap uses 2,000 resamples.

- **4/min, ±5 s, all 13 videos:** the EmbeddingGemma training-free methods lead. `egemma_local_similarity_1fps` scores 0.694, KTS 0.682 and PELT RBF 0.675. The top ~8 methods fall within ±0.02 of PELT, a tie. Head C scores 0.671 (−0.005) and D 0.662 (−0.014); both CIs include 0. B is worse (−0.081 [−0.144, −0.025]).
- **2/min:** D ranks 2nd at 0.465, a tie with PELT (+0.006 [−0.025, +0.047]). **8/min:** C −0.017 and D −0.040 [−0.065, −0.015].
- The heads were trained on Dataset labels. A target mismatch with the denser spreadsheet labels could explain part of this.
- ±0.5 s is not meaningful here. The spreadsheet gives whole seconds, so a 1fps candidate needs an exact match, while methods reporting half-seconds (`egemma_tree_1fps`, 2fps `e109_*`) can match either neighbouring second.

## Method

- **Inputs.** The existing `egemma2_280tok_full_1fps_fp32` caches (LFS copies in `20261020_s1bench_unified/runs/20261019_unified/features`), L2-normalized. All 32 files are SHA-identical to `Robotable/s1_methods/cache`.
  - B: the raw 768-dim embedding.
  - C: cosine to the ±1…±8 neighbours, 16 dims (edge indices clamped).
  - D: C plus signed centred differences e[t+d] − e[t−d] for d = 1, 2, 4, giving 16 + 2,304 dims.
  - BC (supplementary): B and C together.
- **Head.** The -91 `train_v2.Head` with `temporal=True`, unchanged: 32 channels, a 1×1 input layer, three residual k=3 convolutions with dilation 1/2/4, and a 1×1 output. At 1fps its receptive field is 15 s.
- **Training.** As in -91: 480 steps of 8 random 128-frame windows, AdamW (lr 1e-3, weight decay 5e-3), seeds 104 and 205 averaged, normalization fitted on the training folds only. The parameter counts above are all trainable parameters.
- **Target.** A soft Gaussian (σ = 1 s) around the s1bench `starts` boundaries of the training-fold videos, BCE with pos_weight ≤ 30. This was fixed before the run and not tuned.
- **Folds.** The -91 fold assignment, mapped through video oid → -91 cohort `source_group` (consistent 1:1 with Dataset `source_group`). Test fold k, validation fold (k+1)%4, train on the other two; whole source groups stay together. The best checkpoint is chosen on the validation fold by pooled s1bench F1, averaged over 2/4/8 per minute × ±1/3 s.
- **Candidates.** The s1bench score-method rule: `take(times, ranked_peaks(score, gap=3), budget_counts)`, the same rule as `egemma_local_similarity`/`window_change`, without fill. Labels of the test fold are never read during prediction. The baseline lists are copied verbatim from the unified run's candidate files; their source SHA is recorded in each file's `meta`.
- **Evaluation.** Unchanged `python -m s1bench evaluate --tolerances 0.5,1,3,5`, using the repository copy in `20261020_s1bench_unified` (byte-identical to `Robotable/s1_methods/s1bench`).
- **Bootstrap.** Dataset source groups are resampled with replacement, and pooled and macro F1 are recomputed for each method and for PELT.

## Limits

- **No held-out test.** All 32 videos were already used to develop and select the s1bench methods, including the PELT/KTS baselines and the -91 recipe. These numbers are grouped cross-validation on development data, not a generalization estimate.
- Each fold trains on 2 of the 4 folds: about 16 videos in the 32-video run and 6–8 in the 15-video run. The heads are small for that reason, and the results may not hold with more data.
- One target and one selection rule were tried, with no hyperparameter search. A better peak/NMS rule, or a fill-to-k step, could change the 8/min numbers.
- In the 15-video run, the -91 A numbers are the published per-video values restricted to those 15 videos. Those -91 models were trained with the excluded videos still in, so that column is not a matched retraining.
- `20261021_bcd_v1` was produced by an earlier revision of `run.py`; `protocol.json` records that file's SHA. The only later change adds the exclusion options and the per-video restriction of the -91 A columns. For all 32 videos the report output is identical; the training path is unchanged.

## Reproduce

Use the `computer_vision` conda environment (Python 3.10, torch 2.7.1+cu128, RTX 4070 Laptop). A run takes about 10 minutes.

```powershell
$py = 'C:\Users\SSAFY\miniforge3\envs\computer_vision\python.exe'
& $py -X utf8 run.py train --run 20261021_bcd_v1
& $py -X utf8 run.py train --run 20261021_bcd_excl15_v1 --exclude-annotators 장효준 박재현 --exclude-videos sha256-e65db103d9c6
cd ..\20261020_s1bench_unified
& $py -X utf8 -m s1bench evaluate --out ..\20261021_nokey_egemma_learned_head\runs\<run> --tolerances 0.5,1,3,5
cd ..\20261021_nokey_egemma_learned_head
& $py -X utf8 run.py report --run <run>
```

Registered in `experiments/index.csv`. The `.npz` score arrays are stored in Git LFS through this folder's `.gitattributes`.
