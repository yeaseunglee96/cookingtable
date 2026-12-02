# Flora/Gemini interim comparison — S15P31E109-187

Completed offline report at `C:/Users/SSAFY/Desktop/Flora_Gemini_Comparison_20261023/report.html`. This is a local, unshared artifact; no Git push or external publication was performed.

The report uses only the 47 successful clips from `runs/batch-1fps-context/`, preserving five failures and 77 pending clips separately. The compared duration is 1,694.759864 seconds (28.25 minutes), only 2.42% of all source duration. Clips were processed shortest first; the successful range is 2.17–117.5 seconds. Native 4fps and separate smoke-test outputs are excluded.

Gemini labels/project state come from data commit `90e15f32a6e3949afbb45c3e1654f5f25088fdf7`. None of the compared segments has `reviewed: true`; these are AI draft references, not human ground truth. Flora outputs have no semantic action names. The historical requested Gemini model is retained, while actual provider identity is explicitly unverified in this report.

Measured AI-output agreement: Gemini215 segments vs Flora258; internal boundaries168 vs223. Maximum one-to-one matching gives52 boundary pairs within2 seconds (26.60% symmetric agreement). Interval IoU≥0.5 gives63 matched pairs (26.64% symmetric agreement). Covered-time union IoU96.41% does not establish matching internal segmentation. Exact-adjacent-same-label merging is reported as a sensitivity check, not substituted for the original labels.

`build_report.py --out C:/Users/SSAFY/Desktop/Flora_Gemini_Comparison_20261023` builds the Korean self-contained HTML (Pretendard embedded), per-clip CSV, raw source snapshots, review audit with full OIDs/label paths, input hashes and summary JSON. All47 source/project/result clocks and interval bounds were checked. The matching implementations were independently checked against SciPy bipartite/assignment solvers in282 cases. Headless Chrome overview and timeline renderings were visually inspected; QA screenshots are local. Report links include original source offsets for manual inspection.

Execution task S15P31E109-182 remains unfinished. User requested GPU use stop within two hours; Pod `6gs0l28f69sb8y` was stopped and read back EXITED at6085 seconds. Prepared frames for17 clips and all inference checkpoints are retained on the network volume. CPU frame preparation was implemented; GPU microbatching was not implemented or verified before the budget stop. No paid compute was restarted for this report.
