"""Caption-free S1 ablation on the steak video; no labels enter selection."""
from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).resolve().parent / "s1_multiscale_results.json"


def peaks(scores, times, gap=3.0):
    local = [i for i in range(1, len(scores) - 1)
             if scores[i] >= scores[i - 1] and scores[i] >= scores[i + 1]]
    ranked = sorted(local, key=lambda i: (-scores[i], times[i]))
    selected = []
    for i in ranked:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def main():
    tic = time.perf_counter()
    cap = cv2.VideoCapture(str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS)
    times, grays, colors = [], [], []
    frame_i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_i / fps
        if frame_i % 6 == 0 and 3 <= t <= 133:
            # Right-hand captions and bottom timer are outside this crop.
            crop = frame[10:260, 40:350]
            gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
            grays.append(gray)
            # Large low-frequency appearance changes, computed from the same frames.
            colors.append(cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2LAB), (24, 20)))
            times.append(t)
        frame_i += 1
    cap.release()
    times = np.asarray(times)
    n = len(times)

    # Published fast-difference baseline, unchanged.
    energy = np.zeros(n)
    for i in range(1, n):
        delta = cv2.absdiff(grays[i], grays[i - 1])
        binary = (delta > 20).astype(np.float32)
        patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
                   for p in np.array_split(row, 4, axis=1)]
        energy[i] = np.mean(sorted(patches)[-4:])
    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0, energy[i] - np.median(energy[max(0, i - 4):i]))
    fast = 0.5 * energy / (np.percentile(energy, 90) + 1e-9)
    fast += 0.5 * onset / (np.percentile(onset, 90) + 1e-9)

    # Fixed 3-second before/after visual-state contrast. Temporal median avoids
    # treating one passing hand frame as a persistent state change.
    slow = np.zeros(n)
    radius = round(3 * fps / 6)
    for i in range(2 * radius, n - radius):
        before = np.median(np.asarray(colors[i - 2 * radius:i - radius], np.float32), axis=0)
        after = np.median(np.asarray(colors[i:i + radius], np.float32), axis=0)
        slow[i] = np.mean(np.abs(after - before))

    fast_order = peaks(fast, times)
    slow_order = peaks(slow, times)
    conditions = {}
    for budget in (12, 16, 20):
        fast_only = fast_order[:budget]
        # Fixed 3:1 quota: preserve most motion candidates; reserve a quarter
        # for persistent appearance changes. No GT or event labels are used.
        quota = budget // 4
        hybrid = fast_order[:budget - quota]
        for i in slow_order:
            if len(hybrid) == budget:
                break
            if all(abs(times[i] - times[j]) >= 3 for j in hybrid):
                hybrid.append(i)
        conditions[str(budget)] = {
            "fast_s": sorted(round(float(times[i]), 2) for i in fast_only),
            "hybrid_s": sorted(round(float(times[i]), 2) for i in hybrid),
            "slow_added_s": sorted(round(float(times[i]), 2) for i in hybrid[budget - quota:]),
        }
    result = {
        "video": str(VIDEO), "crop_xyxy": [40, 10, 350, 260],
        "fps_sampled": fps / 6, "frames_scanned": n,
        "label_used_in_selection": False, "caption_used": False,
        "fast": "4x4 patch frame difference + onset",
        "slow": "3-second before/after temporal-median LAB appearance contrast",
        "hybrid": "fixed 3:1 fast/slow candidate quota, min 3-second gap",
        "conditions": conditions, "runtime_total_s": time.perf_counter() - tic,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
