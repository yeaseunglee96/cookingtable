# S1 MediaPipe hand features (S13, S15) — S15P31E109-193

Hypothesis: the per-second representation limits S1 (probe_repr.py: "cooking" AUC 0.62-0.71). Actual hand keypoints may
add what colour/motion statistics miss. S9's skin-colour proxy failed because it fired on boards and food.
The reference labels are AI labels (`human_reviewed=false`). No paid model API was called.

## Reproduce

1. Model (not committed, `.gitignore`):
   `hand_landmarker.task` float16 from
   https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
   sha256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` (downloaded 2026-10-28, 7,819,105 bytes).
   `latest` can move; check the sha256.
2. Isolated venv for mediapipe. It pulls numpy 2 / opencv 5, and the shared Python must stay on numpy 1.26.4 /
   sklearn 1.4.0 / scipy 1.12:
   `python -m venv mpvenv && mpvenv/Scripts/python -m pip install mediapipe` (measured with mediapipe 1.2.0)
3. `mpvenv/Scripts/python hand/extract_mphand.py 6` writes `hand/data/<clip>.npz`, 65 clips, 530 s on this PC.
   The npz files are ignored by the repo rule `/experiments/**/*.npz`; regenerate them with this step.
4. Shared Python (torch imported first):
   - `python hand/run_hand.py all`: probe, then S5/S13 bench, then eval
   - `python hand/run_s15.py all`: miss table, then S5/S11/S15 bench, then eval
5. `mpvenv/Scripts/python hand/latency_mphand.py <10-min video> pc_720`

## Reading order

`extract_mphand.py` (`vf_for`, `run_frames`, `static`, `dynamics`, `features`) → `run_hand.py` (`hand_cols`, `probe`, `run_eval`)
→ `run_s15.py` (`s15_hand_state_stack`, `miss`) → `latency_mphand.py`.

## Sampling

- 1 fps uses the bench select filter, so row *i* is the same second as the cached embeddings. The 1 fps frame count equals
  the embedding rows for all 65 clips.
- 4 fps uses `fps=4`, with frame 4*i* ≈ second *i*.
- Both decodes use the audit `crop_xywh` and are scaled to 480 px wide.

## Outputs (`runs/`)

| file | content |
|---|---|
| probe_hand.json | cook vs non-cook per second AUC, same folds as probe_repr.py |
| hand_R4.json, hand_R0.json | bench: S5 (paired re-run), S13 = S5 + hand features |
| eval_hand.json | eval_v2.evaluate on the above |
| hand_miss.json | hand detection by R4 cook / non-cook second, per clip |
| s15_R4.json, s15_R0.json, eval_s15.json | S5, S11, S15 = S11 with hand features in the state classifier input |
| latency_pc_720.json | 10-min 720p stage timings, CPU XNNPACK |
