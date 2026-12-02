# Plan: adapting EmbeddingGemma-2 itself (handoff ladder rows E and F)

Status: **proposal, not run, no team decision yet** · Written 2026-10-21 · Follows the B/C/D result in this folder · Model API calls: 0 (local weights only)

## 1. Question and decision rule

Rows B–D froze EmbeddingGemma-2 and trained a small head on its vectors. At ±5 s that head only ties `ptt_rbf_pelt_budget` (Gemma RBF-PELT) at 4/min. It beats PELT at 2/min (D, +0.049 [+0.004, +0.095]) and loses at 8/min. Rows E/F ask the next question:

> Does changing the embedding geometry — so frames in the same human step are close and frames across a boundary are far — make boundaries easier to find than in the frozen embedding?

| Row | Encoder change | Labels used | What it isolates |
|---|---|---|---|
| E1 | Standard temporal contrastive: nearby frames positive, in-batch negatives (`MultipleNegativesRankingLoss`-style) | none | Generic temporal smoothing of the space |
| E2 | Standard supervised fine-tune: head-D boundary loss backpropagated into the encoder | boundaries | Plain end-to-end supervision |
| F1 | Boundary-aware contrastive (handoff §6): same-segment positives, cross-boundary hard negatives, weighted by distance to the boundary | boundaries | The proposed contribution |
| F2 | F1 + head-D boundary loss jointly (`L = L_boundary + λ·L_contrast`, handoff §7) | boundaries | Whether the two objectives add up |

**What counts as success.** Fix this before any run:

- **Primary claim.** Gemma RBF-PELT on F1-adapted vectors beats Gemma RBF-PELT on frozen vectors at **4/min, ±5 s (Dataset labels, 32 videos)**. The lower end of the source-group bootstrap 95% CI must be above 0.
- **"Boundary-aware" is the reason.** F1 must also have a higher point estimate than both E1 and E2 under the same detector. The F1 − E2 CI should be reported even if it crosses 0.
- **Secondary results.** Report 2/8 per minute, ±1 s, spreadsheet labels, and the share of the maximum possible F1 at each budget.
- **If F1 doesn't beat frozen PELT,** record the row as "no gain on this data". Don't tune further on the same 32 videos to get a gain.

## 2. Model facts this plan relies on

Checked on 2026-10-21 in `Robotable/.venv-gpu`:

- **Weights.** `google/embeddinggemma-2`, local snapshot `914f7f89…`, `model.safetensors` 1.49 GB (bf16, about 0.75 B parameters in total, including an unused audio tower and a 262k-token embedding table).
- **Image path** (`modeling_embedding_gemma2.py`): vision tower (16 layers, width 768, patch 16) → `embed_vision` projector → **24-layer bidirectional text encoder (width 512)** → mean pool over tokens → projection to 768 → L2 normalize. One frame is 280 image tokens.
- **Libraries.** transformers 5.19.0, sentence-transformers 6.1.0, peft 0.15.2, accelerate 1.7.0, bitsandbytes 0.46.0 are all installed.
- **Hardware.** RTX 4070 Laptop, 8 GB.
- **Measured cost of the current extraction.** 4,547 s for all 8,881 frames of the 32 videos at FP32 full frame, including decode. That's about 0.51 s per frame, or 76 minutes per full pass.

## 3. How the encoder is adapted

**Freeze the vision tower and projector. Put LoRA on the text encoder.**

1. **Cache the projector output once.** For every 1fps frame, store the 280×512 `embed_vision` output: about 290 KB per frame in bf16, roughly 2.5 GB for 32 videos. It stays in a local cache outside Git. After this, training never touches pixels or the vision tower.
2. **Add LoRA adapters** (rank 8–16, α = 2r) to the attention q/k/v/o and MLP projections of the 24 text-encoder layers. That's about 1–3 M trainable parameters; the exact count is recorded from `peft`. Everything else stays frozen.
3. **Forward pass for one frame:** cached tokens → LoRA text encoder → pool → 768 → normalize. Use gradient checkpointing to fit a batch of 32–64 frames in 8 GB. This has to be measured in step 0.

Why this choice:
- It is the cheapest option that still changes the encoder.
- The text encoder is where all image tokens mix into one vector, so it controls the geometry PELT sees.
- Re-embedding a video only needs the text encoder, not the vision tower.

Two variants exist only as fallbacks. If LoRA turns out to be too weak, try unfreezing the top 4 vision-tower layers. Full fine-tuning is not planned: it's too big for 8 GB, and we have far too little data for it.

**Step-1 gate: adapter-only versions (E0/F0).** Train a 2-layer residual MLP on the cached 768-d frozen vectors with the same E1/F1 losses. It runs in minutes and needs no re-embedding. It shows whether a geometry change trained on these labels helps PELT at all. It doesn't replace E/F, because LoRA can change things a post-hoc adapter can't.

## 4. Loss construction for F1 (boundary-aware contrastive)

Inside each training video, the human intervals give segments separated by boundaries b.

- **Anchor i:** a random frame.
- **Positive j:** a frame in the same segment, |i − j| ≤ 8 s.
- **Hard negatives:** frames on the other side of the nearest boundary, within 8 s of it.
- **Easy negatives:** other segments of the same video, and frames from other videos in the batch.
- **Weighting (handoff §6):** w(i, j) = exp(−(d(i, b) + d(j, b)) / τ), with τ = 2 s, so pairs right next to a boundary count most.
- **Loss:** weighted InfoNCE with temperature 0.05, the same form as `MultipleNegativesRankingLoss` with per-pair weights.
- **Anchor regulariser:** λ_keep · (1 − cos(e_adapted, e_frozen)) on every frame, to keep the vectors close to the frozen semantics and prevent collapse. λ_keep is fixed at 0.1 and not tuned.

The other rows use the same pipeline:

- **E1:** positive = a frame within ±2 s; negatives = in-batch. No labels.
- **E2:** the head-D architecture on top of the LoRA encoder, with soft Gaussian targets (σ = 1 s) and positive weight ≤ 30, all exactly as in B–D. Gradients flow into the LoRA.
- **F2:** the F1 loss plus the E2 loss, λ = 1.

All rows train with AdamW (lr 1e-4 for LoRA, 1e-3 for any head), for a fixed number of epochs chosen from the step-0 throughput. Early stopping uses the validation fold, as in B–D.

## 5. Data, folds and the held-out problem

- **Folds.** The same -91 source-group folds as B–D (test k, validation k+1, train on the other two). Each fold trains its own LoRA. Its test videos are re-embedded with that fold's encoder only, so every video gets out-of-fold vectors.
- **Seeds.** Two per fold.
- **Labels.** Dataset `starts`, all 32 videos treated as equal truth. The 15-video exclusion set from the B–D run should be reported as a secondary view if the user wants it.
- **No clean test set inside these 32.** Every one of them was used to pick PELT/KTS and design -91. Before any E/F run, fix a separate evaluation set and don't look at it until the configuration is frozen:
  - **Best option:** the 6 final-evaluation videos from the specification, once released.
  - **Interim:** human-reviewed videos outside `Dataset/` (for example the 9 extra -91 videos, or the 김치우동 1/3 videos that have spreadsheet labels). Record their OIDs and labels in a frozen list first, and say clearly that -91 already saw some of them.
- **No frame-level splits.** Never mix frames of one video, or one source, across train and test.

## 6. Evaluation

- **Detectors on the adapted vectors, using unchanged s1bench code:**
  - `ptt_rbf_pelt_budget` and `egemma_kts_1fps` (training-free detectors; this is the primary claim);
  - head D retrained on the adapted vectors (secondary). A head trained on the encoder's own training videos would see over-separated vectors, so train it only on validation-fold embeddings, or use the F2 joint model directly.
- **Protocol.** Write `candidates/<video_id>.json` at 2/4/8 per minute and run `python -m s1bench evaluate --tolerances 0.5,1,3,5`. No new metric.
- **Reporting.**
  - Pooled and per-video macro F1, the share of maximum possible F1, and spreadsheet-label F1.
  - A source-group bootstrap (10,000 resamples) for F1 − frozen PELT, F1 − E1 and F1 − E2.
  - Trainable parameters, GPU-hours, peak VRAM, and the re-embedding cost.
- **Diagnostic (cheap, no labels needed at test time).** Mean cosine similarity within segments vs across boundaries, for frozen and adapted vectors. Does the geometry actually change the way F1 intends?

## 7. Steps and rough cost

| Step | Work | Estimate |
|---|---|---|
| 0 | Wire `peft` LoRA into the text encoder. Cache `embed_vision` outputs for 32 videos (one vision pass, ≈ 40–76 min). Check that cached-path vectors match the stored FP32 cache (cosine ≥ 0.999 per frame). Measure step time and VRAM for batch 32/64 with checkpointing. | 0.5 day |
| 1 | E0/F0 adapter-only gate on cached 768-d vectors, all folds, PELT/KTS evaluate | 0.5 day (minutes of GPU) |
| 2 | E1, E2, F1 with LoRA: 4 folds × 2 seeds each, plus OOF re-embedding of each fold's test videos (text encoder only) | 1–2 days; GPU time depends on step 0 |
| 3 | F2 joint run, head D on adapted vectors, diagnostics, report and README | 0.5–1 day |
| 4 | Single scoring on the frozen evaluation set, only after steps 1–3 are frozen | 0.5 day |

Stop rules:
- If F0 shows no gain over frozen PELT, still run F1 once, because LoRA can do what an adapter can't. If F1 also shows no gain, stop and report.
- Don't start step 2 until step 0 shows that a fold trains in a reasonable time on this GPU. Otherwise, request a larger GPU before going further.

## 8. Risks

- **Overfitting.** Each fold trains on about 16 videos, about 200 boundaries. LoRA with 1–3 M parameters can memorise them. The validation fold and λ_keep are the guards, and the result must be read as a development result.
- **Label noise and adjacent same-label segments.** For example, consecutive "stir" intervals: F1 would push apart frames that look identical. Optionally treat adjacent same-label boundaries as weak (half weight). Decide this before running.
- **Semantic drift.** Adapted vectors may lose general meaning. Report the frozen-vs-adapted cosine and the within/across diagnostic.
- **1 fps.** Localisation is limited to whole seconds. The handoff's 2/4 fps question is separate and is being handled in the linked 4fps session; don't mix it into E/F.
- **Windows/GPU.** 8 GB may force batch sizes too small for contrastive learning. Mitigate with a memory bank of frozen-teacher negatives, or a larger GPU.

## 9. Deliverables and bookkeeping

- **New folder:** `experiments/boundary_detection/<YYYYMMDD>_<JiraKey>_egemma_encoder_adaptation/`, containing README.md, run.py, config.yaml and runs/<id>/, following experiments/README.md. Claim it with axMap, and keep LoRA weights and caches out of Git or in LFS as the team decides.
- **Suggested Jira Task:** `[실험] EmbeddingGemma 경계 인지 대조 적응(E/F) 비교`, parent: the S1 Epic, Relates: the S1 story. Story points: **5**, an initial agent estimate covering multiple stages, an encoder change and uncertain compute.
- **Results to record in the Task:** the per-row conclusion (adopt / hold / drop / undecided), the CI table, cost, and the note that the result is development-only until it has been scored on the frozen evaluation set.
