# Frozen candidate coverage diagnostic

GT is used only for retrospective diagnosis. These oracle subset ceilings are NOT benchmark results of a deployable algorithm. Leaves were chosen from each outer training pool. All four training-choice policies are pooled only to measure available candidate coverage. No test labels chose leaf configurations. The cohort remains development-exposed.

Independent sparse maximum matching agrees with the existing boundary matcher on every row. A one-to-one oracle subset removes every false positive using GT; its precision would be 1 and F1 is 2TP/(TP+Nref). Timestamp adjustment is not allowed. Nearest-candidate rows can reuse the same candidate and must not be read as one-to-one recall.

| Pool, ±1 s, all videos | Candidates | Matched / GT | Coverage | Unfiltered F1 | Oracle subset F1 ceiling |
|---|---:|---:|---:|---:|---:|
| union_boundary_f1_target | 2923 | 346 / 419 | 82.6% | 20.7% | 90.5% |
| union_boundary_f1_density_macro_f1 | 3683 | 371 / 419 | 88.5% | 18.1% | 93.9% |
| selected_boundary_f1 | 504 | 184 / 419 | 43.9% | 39.9% | 61.0% |
| union_interval_iou_target | 5217 | 395 / 419 | 94.3% | 14.0% | 97.1% |
| union_interval_iou_density_macro_f1 | 3683 | 371 / 419 | 88.5% | 18.1% | 93.9% |
| selected_interval_iou | 1160 | 264 / 419 | 63.0% | 33.4% | 77.3% |
| union_all_training_choices | 6807 | 404 / 419 | 96.4% | 11.2% | 98.2% |

Use summary.csv for ±0.5/1/2/3-second and density-specific coverage. Broad candidate unions raise recall by adding proposals; they do not solve selection or demonstrate useful segmentation. All historical GT remains unchanged. Paid calls and new model inference are both zero.
