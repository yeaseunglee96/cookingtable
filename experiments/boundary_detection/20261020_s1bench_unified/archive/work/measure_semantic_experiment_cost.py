import json
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs"))
from boundary_eval import kts

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"

decode_times = []
for _ in range(3):
    cap = cv2.VideoCapture(VIDEO)
    start = time.perf_counter()
    for t in range(3, 134):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        _crop = frame[10:260, 40:350]
    decode_times.append(time.perf_counter() - start)
    cap.release()

kts_times = {}
for name, path in {
    "clip": ROOT / "work/clip_masked_1fps.npy",
    "dinov3_base": ROOT / "work/dinov3_base_masked_1fps.npy",
}.items():
    features = np.load(path).astype(np.float64)
    kts(features, 16)
    runs = []
    for _ in range(5):
        start = time.perf_counter()
        kts(features, 16)
        runs.append(time.perf_counter() - start)
    kts_times[name] = {
        "median_s": round(statistics.median(runs), 4),
        "min_s": round(min(runs), 4),
        "max_s": round(max(runs), 4),
        "runs": 5,
    }

result = {
    "decode_131_s": {
        "median_s": round(statistics.median(decode_times), 4),
        "min_s": round(min(decode_times), 4),
        "max_s": round(max(decode_times), 4),
        "runs": 3,
        "note": "OpenCV seek+read+crop, no PIL conversion or model preprocessing",
    },
    "kts_16_s": kts_times,
    "note": "Cached features; Python KTS implementation; CPU wall time",
}
(ROOT / "outputs/semantic_experiment_cost.json").write_text(
    json.dumps(result, indent=2), encoding="utf-8"
)
print(json.dumps(result, indent=2))
