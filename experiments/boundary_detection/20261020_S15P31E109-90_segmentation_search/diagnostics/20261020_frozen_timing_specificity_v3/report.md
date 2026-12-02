# Fixed-count timing specificity

Frozen selected predictions only. Same per-video counts; no label merging, parameter selection, model inference or paid calls. Uniform interior spacing and 200 seeded circular shifts are diagnostic timing counterfactuals, not deployable models. Circular shifting preserves count and circular gaps but changes endpoint relationships. Phase ranges are descriptive null distributions, not independent generalization confidence intervals or calibrated significance tests. Original primary metric remains one-to-one boundary F1 at +/-1 second.

| Run / selected policy | Actual F1 | Same-count uniform F1 | Phase mean F1 | Phase 2.5-97.5% range | Actual minus phase mean |
|---|---:|---:|---:|---:|---:|
| 20261020_wave10_context_exemplar_full32 / boundary_f1 | 41.1% | 6.2% | 9.2% | 6.7%-12.2% | +31.9pp |
| 20261020_wave10_context_exemplar_full32 / interval_iou | 36.1% | 9.1% | 11.7% | 9.4%-14.2% | +24.5pp |
| 20261020_wave29_context_neighbors32 / boundary_f1 | 41.5% | 6.2% | 9.0% | 6.2%-11.5% | +32.5pp |
| 20261020_wave29_context_neighbors32 / interval_iou | 36.8% | 8.7% | 11.8% | 9.5%-14.0% | +25.0pp |
| 20261020_wave29_context_neighbors32/neighbor_ablation/k3_inspection / boundary_f1 | 43.9% | 5.9% | 9.4% | 6.6%-11.8% | +34.6pp |
| 20261020_wave29_context_neighbors32/neighbor_ablation/k3_inspection / interval_iou | 35.0% | 8.7% | 11.7% | 9.3%-14.0% | +23.2pp |
| 20261020_wave30_local_mmd32 / boundary_f1 | 36.2% | 9.5% | 10.0% | 7.6%-12.8% | +26.2pp |
| 20261020_wave30_local_mmd32 / interval_iou | 33.6% | 14.3% | 12.8% | 10.6%-15.5% | +20.8pp |

[Density slices](density_slices.csv) keep counts fixed within each video, aggregate TP/counts before computing precision/recall/F1, and compare actual recall with mean phase-control recall. Fractional phase TP is an expectation over saved seeded shifts, not observed detector TP. Excess recall is a descriptive diagnostic, not a substitute primary metric.

Boundary spacing CV includes the first/last intervals and is descriptive; zero means exactly uniform full-video spacing. High CV does not establish semantic correctness. Retain precision, recall, FP/minute, density/rarity slices, interval matching and original-frame inspection alongside this timing diagnostic.
