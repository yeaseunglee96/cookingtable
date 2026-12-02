# Fixed-count timing specificity

Frozen selected predictions only. Same per-video counts; no label merging, parameter selection, model inference or paid calls. Uniform interior spacing and 200 seeded circular shifts are diagnostic timing counterfactuals, not deployable models. Circular shifting preserves count and circular gaps but changes endpoint relationships. Phase ranges are descriptive null distributions, not independent generalization confidence intervals or calibrated significance tests. Original primary metric remains one-to-one boundary F1 at +/-1 second.

| Run / selected policy | Actual F1 | Same-count uniform F1 | Phase mean F1 | Phase 2.5-97.5% range | Actual minus phase mean |
|---|---:|---:|---:|---:|---:|
| 20261020_wave33_relative_context32/p / boundary_f1 | 46.8% | 7.1% | 9.8% | 7.1%-12.9% | +37.1pp |
| 20261020_wave33_relative_context32/p / interval_iou | 41.7% | 11.7% | 12.5% | 10.1%-15.1% | +29.2pp |
| 20261020_wave35_activity_fusion32 / boundary_f1 | 49.7% | 8.4% | 10.2% | 7.2%-13.5% | +39.5pp |
| 20261020_wave35_activity_fusion32 / interval_iou | 42.8% | 10.4% | 11.3% | 8.5%-13.9% | +31.5pp |
| 20261020_wave35_activity_fusion32/h / boundary_f1 | 50.2% | 7.2% | 10.1% | 7.0%-13.8% | +40.1pp |
| 20261020_wave35_activity_fusion32/h / interval_iou | 43.4% | 10.4% | 11.4% | 9.0%-14.4% | +32.0pp |

[Density slices](density_slices.csv) keep counts fixed within each video, aggregate TP/counts before computing precision/recall/F1, and compare actual recall with mean phase-control recall. Fractional phase TP is an expectation over saved seeded shifts, not observed detector TP. Excess recall is a descriptive diagnostic, not a substitute primary metric.

Boundary spacing CV includes the first/last intervals and is descriptive; zero means exactly uniform full-video spacing. High CV does not establish semantic correctness. Retain precision, recall, FP/minute, density/rarity slices, interval matching and original-frame inspection alongside this timing diagnostic.
