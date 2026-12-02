# Fixed-count timing specificity

Frozen selected predictions only. Same per-video counts; no label merging, parameter selection, model inference or paid calls. Uniform interior spacing and 200 seeded circular shifts are diagnostic timing counterfactuals, not deployable models. Circular shifting preserves count and circular gaps but changes endpoint relationships. Phase ranges are descriptive null distributions, not independent generalization confidence intervals or calibrated significance tests. Original primary metric remains one-to-one boundary F1 at +/-1 second.

| Run / selected policy | Actual F1 | Same-count uniform F1 | Phase mean F1 | Phase 2.5-97.5% range | Actual minus phase mean |
|---|---:|---:|---:|---:|---:|
| 20261020_wave10_context_exemplar_full32 / boundary_f1 | 41.1% | 6.2% | 9.2% | 6.7%-12.2% | +31.9pp |
| 20261020_wave10_context_exemplar_full32 / interval_iou | 36.1% | 9.1% | 11.7% | 9.4%-14.2% | +24.5pp |
| 20261020_wave27_spatial_context32 / boundary_f1 | 40.6% | 6.2% | 9.1% | 6.5%-11.8% | +31.6pp |
| 20261020_wave27_spatial_context32 / interval_iou | 36.6% | 9.1% | 11.6% | 9.4%-14.2% | +25.0pp |
| 20261020_wave28_absolute_context32 / boundary_f1 | 40.6% | 6.2% | 9.1% | 6.5%-11.8% | +31.6pp |
| 20261020_wave28_absolute_context32 / interval_iou | 36.6% | 9.1% | 11.6% | 9.4%-14.2% | +25.0pp |

[Density slices](density_slices.csv) keep counts fixed within each video, aggregate TP/counts before computing precision/recall/F1, and compare actual recall with mean phase-control recall. Fractional phase TP is an expectation over saved seeded shifts, not observed detector TP. Excess recall is a descriptive diagnostic, not a substitute primary metric.

Boundary spacing CV includes the first/last intervals and is descriptive; zero means exactly uniform full-video spacing. High CV does not establish semantic correctness. Retain precision, recall, FP/minute, density/rarity slices, interval matching and original-frame inspection alongside this timing diagnostic.
