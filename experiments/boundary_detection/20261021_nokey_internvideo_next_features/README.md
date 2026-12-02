# InternVideo-Next와 학습 모델로 본 S1 경계 검출 (실험 폴더)

Jira: 미지정(nokey) · 정답: 스프레드시트(R 회사 제공) 13편 주 벤치마크, Dataset(B 개인 검수) 보조 · 외부 API 호출 0회 · 로컬 가중치만 사용

**먼저 읽을 것.**

| 문서 | 내용 |
|---|---|
| [보고서](report/report.md) | 질문·결과·사례·제안·한계를 팀 보고서 양식(v2)으로 정리. 그림 13개 |
| [방법 설명](report/METHODS.md) | 입력 특징, 학습 없는 검출기, 학습 모델, 평가 방법 하나씩 설명 |
| [임베딩 목록](EMBEDDINGS.csv) | 이 폴더에서 만든 임베딩·특징 파일 67개(경로, 영상, 배열 모양, SHA-256, 같은 바이트 사본 표시) |
| [그림](report/figures/) · [표](report/data/) | 보고서 그림(PNG·SVG)과 그 숫자 CSV. `python report/make_figures.py`로 다시 만듦 |
| [Gemma 학습 헤드 B/C/D 폴더](../20261021_nokey_egemma_learned_head/README.md) | 사다리 B/C/D, Dataset 32편 결과, 인코더 적응 E/F 계획서 |

**요약.** IVN 4초 클립 벡터에 창 변화(2초)를 쓴 조합이 스프레드시트 13편 분당 4개 ±5초 F1 0.741로 1위입니다(Gemma · PELT 0.675, +0.065 [+0.039, +0.091]). 라벨로 학습한 부스팅 트리는 ±5초에서 같고 ±1초에서 +0.056 [+0.019, +0.099] 높습니다. 학습 곡선상 학습 영상이 늘수록 오릅니다. 모든 영상이 개발에 노출돼 있어 독립 평가는 아닙니다.

**데이터 정리.**
- 이 저장소에 올린 것: IVN 임베딩(초당 중앙 프레임·4초 클립 벡터, 풀링 전 변형), 변화 곡선 특징, 모든 실행의 후보·점수·영수증. `.npz`는 이 폴더 `.gitattributes`로 Git LFS에 저장합니다. `runs/20261021_ivn_sheets13_v1/features`의 10개는 `runs/20261021_ivn_large_v1/features`와 바이트가 같은 사본이라 LFS에 한 번만 저장됩니다(목록의 `identical_to`).
- 저장소 밖에 둔 것(커밋하지 않음): 모델 가중치 캐시 `C:\Users\SSAFY\data\hf_cache`(InternVideo-Next 593 MB, 사용하지 않은 V-JEPA 2 1.24 GB), Ego-Exo4D 표본 2 take와 keystep 주석 `C:\Users\SSAFY\data\egoexo4d`(Ego-Exo4D 라이선스로 공유 저장소에 올리지 않음), EPIC-KITCHENS-100 주석·다운로드 스크립트 `C:\Users\SSAFY\data\epic-kitchens`(CC BY-NC 4.0, 영상은 받지 않음). 이 자료는 탐색용이며 보고서 수치에 쓰지 않았습니다.
- 정리한 것: 실행 폴더 밖에 흩어진 로그를 각 실행 폴더로 옮기고 `__pycache__`를 지웠습니다. 첫 IVN 시험 추출(창 공유 방식, 2초 주기 오류)은 이미 폐기했습니다.

---

아래는 실행 순서대로 쌓은 영어 실행 기록입니다.

## InternVideo-Next video features vs EmbeddingGemma-2 (first run, 15 videos)

**Question.** Is a recent motion-aware video encoder (InternVideo-Next Large, CVPR 2026) a better input than per-frame EmbeddingGemma-2 for step-boundary detection? Everything else is held fixed: the same detectors, the same learned head and the same s1bench scoring.

**Videos.** 15 Dataset videos, 63 minutes, 276 boundaries. At the user's request, the videos labelled by 장효준 and 박재현 and the 필라프_3 video (`sha256-e65db103d9c6`) are excluded. The same subset was used in `20261021_nokey_egemma_learned_head/runs/20261021_bcd_excl15_v1`.

**No held-out test.** All 15 videos were used during development. The learned rows are grouped cross-validation over the -91 source-group folds, not a generalisation estimate.

## Result

Full tables, including ±3 s and the per-video macro F1, are in [runs/20261021_ivn_large_v1/results.md](runs/20261021_ivn_large_v1/results.md). The tables below show pooled F1, and Δ is the difference from **Gemma RBF-PELT** (`ptt_rbf_pelt_budget`) with a source-group bootstrap 95% CI (10,000 resamples).

| Method | 2/min ±5 s | Δ | 4/min ±5 s | Δ | 8/min ±5 s |
|---|---:|---|---:|---|---:|
| **IVN head B (raw 1024)** | **0.594** | **+0.086 [+0.026, +0.144]** | 0.663 | +0.038 [−0.023, +0.087] | 0.534 |
| **IVN head D (TSM + Δ)** | 0.580 | **+0.071 [+0.012, +0.138]** | **0.670** | +0.045 [−0.000, +0.091] | 0.526 |
| IVN head C (TSM only) | 0.454 | −0.054 [−0.100, −0.010] | 0.620 | −0.006 | 0.558 |
| Gemma head D | 0.551 | +0.042 [−0.014, +0.094] | 0.623 | −0.002 | 0.539 |
| Gemma head C | 0.488 | −0.021 | 0.613 | −0.013 | 0.573 |
| Gemma RBF-PELT | 0.508 | — | 0.625 | — | **0.576** |
| Gemma KTS | 0.502 | −0.006 | 0.634 | +0.009 | 0.575 |
| IVN clip KTS / RBF-PELT | 0.493 / 0.487 | −0.016 / −0.022 | 0.620 / 0.620 | −0.006 | 0.580 / 0.580 |
| IVN centre KTS / RBF-PELT | 0.478 / 0.457 | −0.030 / −0.051 | 0.613 / 0.597 | −0.013 / −0.029 | 0.575 / 0.572 |
| uniform | 0.261 | −0.248 | 0.422 | −0.204 | 0.520 |

At ±1 s, 4/min, Gemma RBF-PELT scores 0.509. The InternVideo-Next rows score: head D 0.497 (−0.012 [−0.071, +0.042]); training-free 0.443–0.451, all with CIs below 0.

**Reading.**

1. **Training-free detectors don't benefit from InternVideo-Next.** KTS and PELT on its vectors tie Gemma at ±5 s and are clearly worse at ±1 s. Each vector summarises a 4 s window, so changes get smeared in time.
2. **Learned heads benefit clearly.** With the identical recipe and folds, the head on InternVideo-Next beats Gemma PELT at 2/min ±5 s, for both B and D (CIs above 0). At 4/min, D's gain is just at the edge of the CI (+0.045 [−0.000, +0.091]). This is the first input on which a learned head clearly beats the Gemma PELT baseline. Unlike Gemma, raw InternVideo-Next vectors (B) work as well as the handcrafted similarity inputs (D).
3. **Gains are at low budgets and loose tolerance.** At 8/min every learned head is below PELT. At ±1 s nothing beats Gemma PELT. That suggests better step-level recognition but not better timing.

These are 15 videos with about 7 training videos per fold, all seen in development. Treat this as a direction to verify on more data (e.g. Ego-Exo4D) and on a held-out set, not as a final ranking.

## Spreadsheet answer labels (10 of the 15 videos)

[runs/20261021_ivn_large_v1/results_spreadsheet.md](runs/20261021_ivn_large_v1/results_spreadsheet.md) is produced by `python run.py spreadsheet --run 20261021_ivn_large_v1`. It scores the same candidate files against the transcribed spreadsheet answers (`20261020_s1bench_unified/references/spreadsheet/labels`, row starts after the first). The 10 videos with sheets are 김치우동2, 파스타 ×3, 리조또 ×3 and 불고기 ×3, giving 301 spreadsheet boundaries. The learned heads are still the OOF models trained on Dataset labels.

| Method (4/min) | ±1 s | Δ vs Gemma PELT | ±5 s | Δ vs Gemma PELT |
|---|---:|---|---:|---|
| IVN clip local similarity | **0.602** | **+0.100 [+0.036, +0.167]** | **0.755** | **+0.044 [+0.019, +0.071]** |
| IVN clip KTS / RBF-PELT | 0.594 | +0.092 [+0.038, +0.150] | 0.751 | +0.041 [+0.015, +0.067] |
| IVN centre KTS | 0.571 | +0.069 [+0.021, +0.115] | 0.747 | +0.037 [+0.002, +0.067] |
| IVN head C / D / B | 0.517 / 0.494 / 0.494 | +0.015 / −0.008 / −0.008 | 0.728 / 0.724 / 0.717 | +0.018 / +0.014 / +0.006 (CIs include 0) |
| Gemma local similarity / KTS | 0.548 / 0.513 | +0.046 / +0.011 | 0.724 / 0.717 | +0.014 / +0.006 |
| Gemma RBF-PELT | 0.502 | — | 0.710 | — |
| uniform | 0.138 | −0.364 | 0.475 | −0.235 |

Against the denser spreadsheet labels (about 6 per minute), the **training-free** InternVideo-Next rows beat Gemma PELT at 4/min at both tolerances. That is the reverse of the Dataset-label result, where they lost at ±1 s. The Dataset-trained heads lose their edge.

At 2/min every method is near the ceiling: 109 candidates vs 301 labels, so the best possible F1 is about 0.53. At 8/min the IVN training-free rows lead by +0.01–0.02, with CIs that include 0, and the heads are worse.

On the same 10 videos with Dataset labels, the ranking matches the 15-video tables. A likely reading is that 4 s video features align better with fine-grained "add X / stir" actions than with coarser recipe-step boundaries. With only 10 videos (all labelled by one annotator in the Dataset) and no held-out set, this needs confirmation.

## All embedding methods on InternVideo-Next (runs/20261021_ivn_allmethods_v1)

`all_methods.py` (Robotable/.venv-gpu) runs every embedding-based s1bench method on the L2-normalised InternVideo-Next `centre` and `clip` vectors, giving 44 rows named `ivn_<centre|clip>__<method>`. That covers the 5 `egemma_*` methods, 13 `ptt_*` methods (`ptt_dense` is skipped) and 4 `clip_*` methods. The code is unchanged; it simply sees InternVideo-Next vectors in place of Gemma or CLIP vectors.

Each candidate file also carries all 68 unified methods for that video, copied verbatim, plus the 5 learned-head rows. One `s1bench evaluate` therefore scores the whole list on the same 15 videos (`metrics_starts.json`, `summary_starts.csv`). `run.py spreadsheet --run 20261021_ivn_allmethods_v1 --reps 1000` scores the 88 budgeted methods on the 10 spreadsheet videos (`results_spreadsheet.md`). `chart_data.json` holds the pooled F1 values used for the ranking chart.

No method failed. Preset/raw/dense lists (unbudgeted) are scored by s1bench but left out of the 2/4/8 ranking.

## Spreadsheet-only benchmark, 13 videos (runs/20261021_ivn_sheets13_v1, runs/20261021_ivn_sheets13_all_v1)

At the user's request this benchmark is scored **only against the spreadsheet answers**. It covers all 13 spreadsheet sheets that map to Dataset videos, so 필라프1·2·3 are back in, giving 410 boundaries. The two 김치우동 sheets with no Dataset video are still left out.

**Steps.**
1. `extract.py --include-excluded` adds InternVideo-Next for 필라프1·2·3. The 10 other feature files are copied unchanged from `20261021_ivn_large_v1`.
2. `heads.py` retrains heads B/C/D on both InternVideo-Next and Gemma within these 13 videos, still on **Dataset** labels (the user's choice). It uses -91 folds of 4/4/3/2 videos.
3. `all_methods.py` adds the 44 InternVideo-Next method rows to all 68 unified methods.
4. `run.py spreadsheet --reps 1000` scores everything (`results_spreadsheet.md`, `summary_spreadsheet.csv`, `bootstrap_vs_gemma_pelt_spreadsheet.json`, `chart_data_spreadsheet.json`).

**Results against Gemma RBF-PELT (4/min ±5 s: 0.675, rank 34 of 89).**
- **4/min.** Most training-free InternVideo-Next rows beat Gemma PELT at 4/min. The best is clip vectors + window change: ±5 s 0.723, +0.048 [+0.026, +0.071]; ±1 s 0.589, +0.111 [+0.065, +0.160].
- **8/min.** The leaders (clip + VideoTree 0.727, clip + L2 split tree 0.716) gain about +0.02–0.035, and only the L2 split tree's CI clears 0.
- **2/min.** The ceiling is low, so most rows tie. Centre + TW-FINCH (+0.055 [+0.016, +0.101]) is the exception.
- **Learned heads.** The Dataset-trained heads land mid-table, for example InternVideo-Next head D at 0.685 and Gemma head D at 0.650 (4/min ±5 s). They are worse at 8/min.

All of this is development data, and these 13 videos all have a single Dataset annotator per video. It is not a held-out test.

## Pre-pooling variants (runs/20261022_ivn_variants_v1, runs/20261022_ivn_variants_all_v1)

This tests whether the representation *before* the model's final pooling helps, on the 13-video spreadsheet benchmark.

**Steps.**
1. `extract_variants.py` makes one forward pass per centred 4 s window and saves:
   - the centre-frame token mean after blocks 8/12/16/20/24;
   - the layer-24 centre frame pooled into 2×2 and 4×4 regions;
   - per-patch change scores (1 − cosine between the frames at t−1 s and t+1 s, layers 12/24, over all patches and over the most-changed quarter);
   - the model's own attention-pooled 768-d vector (`clip_projector`).

   Layer 24 reproduces the earlier `centre` vectors exactly (cosine 1.00000).
2. `variants_eval.py` runs 10 training-free methods on each vector variant and peak-picks the scalar scores. It merges these with every earlier row.
3. `run.py spreadsheet --reps 1000` scores the result.

**Results at 4/min ±5 s.** Gemma RBF-PELT scores 0.675. Means are over the 10 methods.

| Variant | Mean F1 | Notes |
|---|---:|---|
| Layer 8 / 12 / 16 / 20 / 24 | 0.672 / 0.664 / 0.667 / 0.681 / 0.688 | Later layers are better; no intermediate layer beats layer 24 |
| Grid 2×2 | 0.675 | About the same as layer 24 |
| Grid 4×4 | 0.642 | Worse at every budget |
| 4 s clip mean (earlier) | — | Its best cell, window change, scores 0.723 |
| Model's pooled 768-d | 0.689 | Best average. Ties the best row with window change (0.723, +0.048 [+0.030, +0.068]) and gives the top 8/min row with VideoTree (0.730) |
| Patch-change scores | 0.50–0.55 | Below Gemma PELT and below frame difference |

**Conclusion.** On these labels, earlier or less-pooled InternVideo-Next features do not help. The most semantic, clip-level representations do best: the last layer averaged over the 4 s clip, or the model's own pooled vector. Development data, 13 videos; not a held-out test.

## Window-change window sweep (runs/20261022_window_sweep_v1)

`window_sweep.py` varies the window-change window w (seconds averaged before and after each second) over 1/2/3/4/5/6/8/10/15. The peak spacing stays fixed at 3 s, and w = 3 is the original method; it reproduces the existing rows exactly (39/39 checks). The sweep runs on four feature sets: InternVideo-Next 4 s clip mean, InternVideo-Next pooled, InternVideo-Next centre, and per-frame Gemma. `run.py spreadsheet --reps 2000` scores the 13 spreadsheet videos, with the Dataset labels as a cross-check.

| Features | Best w at 4/min ±5 s (spreadsheet) | F1 | Δ vs Gemma PELT (0.675) |
|---|---:|---:|---|
| IVN clip mean | 2 | **0.741** | +0.065 [+0.039, +0.091] |
| IVN pooled | 2 | 0.735 | +0.059 [+0.040, +0.082] |
| IVN centre | 4 | 0.726 | +0.051 [+0.022, +0.077] |
| Gemma per-frame | 4 | 0.691 | +0.016 |

**What the sweep shows.**
- **Clip-level features want a shorter window.** They already average 4 s. Per-frame features need w ≈ 4.
- **Denser budgets want shorter windows.** The best window is w = 1–2 at 8/min, w = 2 at 4/min (±1 s: 0.612–0.615, about +0.13 over PELT) and w = 4–6 at 2/min.
- **The Dataset-label cross-check on the same videos agrees.** IVN pooled with w = 2 scores 0.665 against PELT's 0.621 at 4/min ±5 s.

The window was chosen on the evaluation labels, so the best-w numbers are optimistic. The gain over the default w = 3 is small (+0.018 for the clip mean).

## Window-change peak-spacing sweep (runs/20261022_gap_sweep_v1)

`gap_sweep.py` crosses the minimum spacing between selected peaks (gap 1/2/3/4/5/6/8 s) with window w = 1/2/3/4/6 s, on the same four feature sets. w = 3 with gap = 3 reproduces the original rows (13/13). The grid is scored with `run.py spreadsheet --reps 1000`.

- **Gaps of 1 s and 2 s give identical results.** At 1 fps, two local maxima can never be adjacent.
- **A gap of 3 s, the original setting, is best or tied-best almost everywhere.** For the IVN clip mean with w = 2 at 4/min ±5 s, gaps of 1/3/4/5/6/8 s give 0.738 / 0.741 / 0.732 / 0.700 / 0.668 / 0.615.
- **Gaps of 5 s or more hurt.** They suppress true boundaries closer than the gap. At 8/min they also run out of peaks, giving as few as 313–479 candidates out of k = 545.
- **At 2/min the gap barely matters,** because peaks are naturally far apart at this budget.
- **The Dataset-label cross-check agrees.**

The best configuration is unchanged: InternVideo-Next clip mean, w = 2, gap = 3 (0.741 at 4/min ±5 s, +0.065 [+0.039, +0.090] vs Gemma PELT). Parameters were chosen on the evaluation labels.

## KTS and PELT parameter sweep vs window change (runs/20261022_param_sweep_v1)

`param_sweep.py` runs on the InternVideo-Next 4 s clip vectors and sweeps:
- **KTS:** the same DP as s1bench, with a linear or RBF (γ factor 0.5/1/2) gram matrix and minimum segment 1–6 s.
- **PELT:** the kit solver with the s1bench per-budget penalty search, using an L2 or RBF (γ factor 0.25/0.5/1/2) cost and minimum segment 1/2/3/4/6 s.
- **Window change:** w = 1–6 s with a 3 s peak spacing, for comparison.

Defaults reproduce the existing rows (13/13). Scoring uses `run.py spreadsheet --reps 1000`.

| Budget, tolerance | Best KTS | Best PELT | Best window change | Gemma PELT / KTS |
|---|---:|---:|---:|---:|
| 4/min ±5 s | 0.715 (linear, min 3–4) | 0.715 (L2/RBF ≤1, min ≤4) | **0.741** (w 2) | 0.675 / 0.682 |
| 4/min ±1 s | 0.556 | 0.556 | **0.612** (w 2) | 0.478 / 0.489 |
| 8/min ±5 s | 0.710 (min 4) | 0.711 (min 4) | **0.729** (w 1) | 0.691 / 0.689 |
| 2/min ±5 s | 0.472 | 0.475 | **0.487** (w 4) | 0.459 / 0.462 |

**Findings.**
- **KTS and PELT barely move with their parameters.** At 4/min ±5 s every setting sits within 0.694–0.715, all about +0.03–0.04 over Gemma PELT. Only minimum segments of 5–6 s, or RBF γ = 2, hurt slightly.
- **KTS and PELT are effectively the same detector here.** Once both are forced to exactly k cuts, the optimal segmentation under the L2 or linear-kernel cost is nearly identical.
- **Window change beats both at every budget.** The margin at 4/min is +0.026 at ±5 s and +0.056 at ±1 s.
- **The Dataset-label cross-check agrees.** Window change scores 0.650 against 0.630 for KTS/PELT.

Our reading is that the global segmenters spend their budget on the largest changes, whereas the short local contrast in window change matches the dense, short spreadsheet events and localises them better. Parameters were chosen on the evaluation labels; development data only.

## Score fusion with colour, motion, Gemma and CLIP (runs/20261022_fusion_v1)

`fusion.py` builds per-second change curves for five signals:
- **IVN:** window change, w 2 s;
- **Gemma and CLIP:** window change, w 3 s;
- **HSV histogram change:** w 3 s, on the s1bench ROI decode;
- **Motion:** the s1bench frame-difference onset score.

Each curve is robust-standardised per video, and the curves are summed. Fixed combinations use equal weights. `cv_weights` chooses weights in {0, .25, .5, 1} on the other three -91 folds and applies them to the held-out fold. Scoring is `run.py spreadsheet --reps 2000`.

| Row (spreadsheet, 13 videos) | 4/min ±5 s | 4/min ±1 s | 8/min ±5 s | Dataset 4/min ±5 s |
|---|---:|---:|---:|---:|
| IVN alone | **0.741** | **0.612** | **0.723** | 0.650 |
| cv_weights | 0.732 | 0.592 | 0.714 | 0.650 |
| IVN + Gemma | 0.729 | 0.574 | 0.695 | **0.654** |
| IVN + colour | 0.694 | 0.524 | 0.714 | 0.615 |
| IVN + CLIP | 0.685 | 0.515 | 0.672 | 0.611 |
| IVN + colour + motion | 0.676 | 0.524 | 0.712 | 0.626 |
| IVN + motion | 0.665 | 0.515 | 0.695 | 0.619 |
| all five | 0.679 | 0.509 | 0.687 | 0.623 |
| Gemma PELT (reference) | 0.675 | 0.478 | 0.691 | 0.621 |

**Findings.**
- **No fusion beats IVN alone on spreadsheet labels.** Equal-weight mixing with colour, motion or CLIP makes things worse (−0.05 to −0.08 at 4/min ±5 s). The added signals are weaker, so their peaks displace correct IVN peaks.
- **The cross-validated weights tell the same story.** They give only 0.25 to Gemma and to colour (folds 0–2) or nothing (fold 3), and still land slightly below IVN alone.
- **Caveat on the comparison.** The IVN window was itself picked on these labels, which flatters IVN alone.
- **Next options.** Use the extra signals for verification near IVN peaks, or as inputs to a learned head, rather than adding their curves.

## Learned fusion, option A (runs/20261022_learned_fusion_v1)

`learned_fusion.py` uses 21 standardised change curves per second as inputs: window change at w = 1/2/3/4/6 s on IVN clip, Gemma, CLIP and HSV histograms, plus motion onset. The targets are the spreadsheet boundaries, and every model is trained out-of-fold over the -91 source-group folds (13 videos, about 9 for training per fold). Hyper-parameters were fixed before the run.
- **logreg:** curves at t, t±1, t±2 and t±4, 147 features, |t−b| ≤ 1 s target.
- **gbm:** histogram gradient boosting, depth 3, 200 iterations, on the same features.
- **tcn:** the learned-head recipe, 10,049 parameters, soft targets.

| Row (spreadsheet) | 4/min ±5 s | 4/min ±1 s | 8/min ±1 s | 8/min ±5 s | Dataset 4/min ±5 s |
|---|---:|---:|---:|---:|---:|
| IVN window change alone | **0.741** | 0.612 | 0.570 | **0.723** | 0.650 |
| learned gbm | 0.738 | **0.668** | **0.607** | 0.718 | 0.665 |
| learned tcn | 0.738 | 0.650 | 0.574 | 0.697 | 0.665 |
| learned logreg | 0.717 | 0.627 | 0.582 | 0.702 | **0.685** |
| Gemma PELT | 0.675 | 0.478 | 0.530 | 0.691 | 0.621 |

**Paired source-group bootstrap against IVN alone (5,000 resamples).**
- **gbm:** +0.056 [+0.019, +0.099] at 4/min ±1 s; +0.038 [−0.004, +0.077] at 8/min ±1 s; −0.003 [−0.019, +0.015] at 4/min ±5 s.
- **tcn:** +0.038 [−0.011, +0.092] at 4/min ±1 s.

The learned models tie IVN alone at ±5 s, and boosted trees improve timing: more hits fall within ±1 s. Logistic weights put most weight on IVN w2, with Gemma w1/w3, CLIP w6 and the colour curves secondary. On the Dataset-label cross-check the learned models also score higher (0.665–0.685 vs 0.650), even though they were trained on spreadsheet labels.

Only 13 videos were used, and the IVN window and feature set were developed on them. Not a held-out test.

## Learning curve (runs/20261022_learning_curve_v1)

`learning_curve.py` reuses the cached 21-curve features and the fixed learned-fusion settings. For each held-out -91 fold it subsamples the training videos by source group: 1, 2, 4, 6, 8 or all groups, with 3 random repeats. Boosted trees and logistic regression draw from the other three folds; the TCN draws from the other folds except its validation fold, so it reaches at most 6.5 videos. Out-of-fold F1 on spreadsheet labels (13 videos):

| Training videos (fold mean) | 1 | 2 | 4 | 6 | 8 | all |
|---|---:|---:|---:|---:|---:|---:|
| Boosted trees ±1 s | 0.561 | 0.615 | 0.649 | 0.639 | 0.646 | **0.668** (9.75) |
| TCN ±1 s | 0.549 | 0.581 | 0.611 | 0.639 (5.75) | 0.636 (6.5) | 0.633 (6.5) |
| Boosted trees ±5 s | 0.693 | 0.725 | 0.741 | 0.734 | 0.737 | 0.738 |
| TCN ±5 s | 0.669 | 0.692 | 0.719 | 0.727 | 0.725 | 0.735 |

Localisation (±1 s) is still improving at the largest training size, and the TCN rises steadily up to its 6.5-video cap. Detection at ±5 s levels off after about 4 videos. With 13 videos and 3 repeats, this shows the direction of the trend, not its size. See section 5.10 of the report.

## Method

- **Model.** `revliter/internvideo_next_large_p14_res224_f16`, revision `b14495944fe8…`, MIT license. It is linked from OpenGVLab's official InternVideo-Next collection. ViT-L, 24 layers, 1024 dimensions, 16 frames, patch 14, tubelet 1. The weights are 593 MB (SHA in `extract_protocol.json`) and are kept in `C:\Users\SSAFY\data\hf_cache`, outside Git.
- **No flash-attn on Windows.** The model's code was read before it was run; it makes no network, file or subprocess calls. Placeholder modules satisfy its `flash_attn`/`easydict` imports, and the model is built with `use_flash_attn = use_fused_rmsnorm = use_fused_mlp = False`. That is the code's own non-fused path, with the same RMSNorm weights and pre-norm residual stream. GELU is set to the tanh form used by the fused MLP. All 332 weight tensors load with no missing or unexpected keys.
- **Sampling.** The s1bench 4 fps stream is used, so second t is 4 fps frame 4t, the same frame Gemma saw. The shortest edge is resized to 224 and the image centre-cropped to 224×224 (portrait videos lose their top and bottom), with ImageNet normalisation. Every second gets its own 16-frame (4 s) window, centred at window position 8, with edges clamp-padded.
  - Two vectors per second: `centre` (the mean of that frame's 256 patch tokens) and `clip` (the mean over all 16×256 tokens).
  - A first smoke test used a shared sliding window. It created a 2 s periodic artefact: adjacent-frame cosine was 0.936 across windows vs 0.972 within one. That output was deleted and replaced by the centred design. The final features have no parity pattern, and their 1-cosine change curve correlates 0.73 with Gemma's on the smoke video.
- **Cost.** 52.6 GPU-minutes for 4,181 s of video on an RTX 4070 Laptop, in fp16 with plain attention. The run used about 6.6 GB of VRAM.
- **Detectors.** Unchanged s1bench code on L2-normalised vectors: `methods.kts_boundaries`, `ptt.pelt_budget` with `rbf_costs` (minimum 2) and `methods._local_similarity`. Budgets are 2/4/8 per minute, taken from each video's unified `budget_counts`.
- **Learned heads.** B/C/D from `20261021_nokey_egemma_learned_head/run.py`, imported unchanged. That covers the TCN head, soft σ = 1 s targets, -91 source-group folds, seeds 104/205, 480 steps and checkpoint selection on the validation fold. Trainable parameters: B 42,145, C 9,889, D 108,193. The Gemma heads are copied from `20261021_bcd_excl15_v1`, which used the same videos and folds.
- **Evaluation.** `python -m s1bench evaluate --tolerances 0.5,1,3,5` (repository copy), with a bootstrap over Dataset source groups.

## Files

- `extract.py` / `extract_variants.py`: InternVideo-Next feature extraction (Robotable/.venv-gpu).
- `run.py`: candidates (`candidates`), Dataset report (`report`) and spreadsheet scoring (`spreadsheet`), in the computer_vision env.
- `all_methods.py`, `heads.py`, `variants_eval.py`: s1bench methods on IVN vectors, learned heads on the 13 spreadsheet videos, and pre-pooling variant candidates.
- `window_sweep.py`, `gap_sweep.py`, `param_sweep.py`: window-change / peak-spacing / KTS-PELT parameter sweeps.
- `fusion.py`, `learned_fusion.py`, `learning_curve.py`: score fusion, learned fusion and the learning curve.
- `embeddings_manifest.py` → `EMBEDDINGS.csv`; `report/make_figures.py` → `report/figures`, `report/data`.
- `runs/20261021_ivn_large_v1/`:
  - `features/*.npz` (centre and clip vectors, 1 fps, about 32 MB);
  - `receipts.json` and `extract_protocol.json`;
  - `candidates/`, `head_training_receipts.json` and `run_protocol.json`;
  - `metrics_starts.json`, `summary_starts.csv`, `bootstrap_vs_gemma_pelt.json` and `results.md`;
  - logs.

```powershell
$env:HF_HUB_OFFLINE='1'
& ..\..\..\..\Robotable\.venv-gpu\Scripts\python.exe -X utf8 extract.py --run 20261021_ivn_large_v1
$py = 'C:\Users\SSAFY\miniforge3\envs\computer_vision\python.exe'
& $py -X utf8 run.py candidates --run 20261021_ivn_large_v1
cd ..\20261020_s1bench_unified; & $py -X utf8 -m s1bench evaluate --out ..\20261021_nokey_internvideo_next_features\runs\20261021_ivn_large_v1 --tolerances 0.5,1,3,5
cd ..\20261021_nokey_internvideo_next_features; & $py -X utf8 run.py report --run 20261021_ivn_large_v1
```

## Limits and follow-ups

- **Small, dev-seen sample.** 15 videos and 276 boundaries, all used during development, with no held-out test. The spreadsheet-label check covers only 10 videos.
- **One setting.** One clip length (4 s), one crop (centre), one model size (Large), 1 fps output, and no tuning.
- **Faster attention is possible.** PyTorch's memory-efficient SDPA kernel works on this machine; the FlashAttention backend does not. It would cut VRAM and time for larger runs, but it was not used here, so that all 15 videos share one implementation.
- **V-JEPA 2 ViT-L** weights were downloaded (1.24 GB, same cache) but not run; the user stopped that run.
- Registered in `experiments/index.csv` together with the learned-head folder.
