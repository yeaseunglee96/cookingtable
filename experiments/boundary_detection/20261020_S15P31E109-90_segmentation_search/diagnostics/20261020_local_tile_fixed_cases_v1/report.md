# Fixed-case local spatial feature traces

Four previously agent-reviewed W43 contact sheets reused by exact hashes. No new human review,full playback or decoding. This is a post-hoc feature diagnostic,not segmentation performance.

| Scene | Native sample | All16 control | Center4 | Top4 | Positive center-outer |
|---|---:|---:|---:|---:|---:|
| 237df28acd31 / 233s | 233s | 0.009926 | 0.006376 | 0.018294 | 0.000000 |
| dccab305e722 / 65s | 65s | 0.328334 | 0.444702 | 0.553865 | 0.155158 |
| 1664b84896bf / 61.5s | 61.5s | 0.072073 | 0.082576 | 0.160282 | 0.014003 |
| 42eb79bb7b8d / 9s | 9s | 0.066506 | 0.081666 | 0.145330 | 0.020213 |

![Raw curves and tile costs](traces.svg)

Fixed comparison is1s windows with1s central gap. Raw cosine costs are not probabilities or accuracy. Cyan box marks fixed center4 indices,not detected pan boundaries. All descriptors can retain global context. Do not infer population error reduction or F1 from these four cases.
