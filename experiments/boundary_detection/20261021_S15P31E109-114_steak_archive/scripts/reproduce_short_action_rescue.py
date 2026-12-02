"""Exploratory short-motion rescue for the steak-video KTS candidate list.

Candidate selection never reads annotated event times. This is a localized
transient-motion proxy, not a trained hand, tool, HOI, or VLM classifier.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
BASE = json.loads((ROOT / "dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))
KTS16 = BASE["conditions"]["16"]["clip"]["candidates_s"]
KTS20 = BASE["conditions"]["20"]["clip"]["candidates_s"]
STEP_FRAMES = 6
EXCLUDE_NEAR_KTS_S = 1.0
MIN_NEW_GAP_S = 1.5
NEW_BUDGET = 4


def read_frames():
    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(VIDEO)
    fps = cap.get(cv2.CAP_PROP_FPS)
    times, gray = [], []
    frame_index = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_index / fps
        if 3 <= t <= 133 and frame_index % STEP_FRAMES == 0:
            # The subtitle column and bottom timer lie outside this crop.
            crop = frame[10:260, 40:350]
            # Central pan/hand interaction area; remove static outer rim.
            roi = crop[25:225, 25:285]
            gray.append(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY))
            times.append(t)
        frame_index += 1
    cap.release()
    return np.asarray(times), gray, fps


def scores(gray):
    n = len(gray)
    magnitude = np.zeros(n)
    active_fraction = np.zeros(n)
    for i in range(1, n):
        flow = cv2.calcOpticalFlowFarneback(
            gray[i - 1], gray[i], None, 0.5, 3, 15, 3, 5, 1.2, 0
        )
        mag = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
        magnitude[i] = np.percentile(mag, 90)
        active_fraction[i] = np.mean(mag > 1.5)

    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0.0, magnitude[i] - np.median(magnitude[max(0, i - 4):i]))

    def scale(values):
        return np.clip(values / (np.percentile(values, 90) + 1e-9), 0, 3)

    # Prefer brief, localized changes over whole-pan displacement. The lower
    # occupancy factor rejects tiny flow noise on otherwise static frames.
    locality = np.minimum(active_fraction / 0.08, 1) * (1 - active_fraction) ** 2
    score = (0.5 * scale(magnitude) + 0.5 * scale(onset)) * locality
    return magnitude, active_fraction, onset, score


def select(times, score):
    peaks = [i for i in range(1, len(score) - 1)
             if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    peaks.sort(key=lambda i: (-score[i], times[i]))
    selected = []
    for i in peaks:
        t = float(times[i])
        if any(abs(t - b) < EXCLUDE_NEAR_KTS_S for b in KTS16):
            continue
        if any(abs(t - float(times[j])) < MIN_NEW_GAP_S for j in selected):
            continue
        selected.append(i)
        if len(selected) == NEW_BUDGET:
            break
    return selected, peaks


def main():
    start = time.perf_counter()
    times, gray, fps = read_frames()
    magnitude, active_fraction, onset, score = scores(gray)
    selected, peaks = select(times, score)
    elapsed = time.perf_counter() - start
    new = sorted(round(float(times[i]), 2) for i in selected)
    result = {
        "video": str(VIDEO),
        "method": "central-ROI sparse transient optical flow + KTS16 rescue",
        "caption_text_used": False,
        "ground_truth_used_in_selection": False,
        "sampled_frames": len(times),
        "sample_rate_fps": round(fps / STEP_FRAMES, 4),
        "roi_original_xyxy": [65, 35, 325, 235],
        "config": {"flow_threshold_px_per_step": 1.5, "active_fraction_floor": 0.08,
                   "exclude_near_kts_s": EXCLUDE_NEAR_KTS_S,
                   "min_new_gap_s": MIN_NEW_GAP_S, "new_budget": NEW_BUDGET},
        "kts16_candidates_s": KTS16,
        "new_candidates_s": new,
        "combined20_candidates_s": sorted(KTS16 + new),
        "comparison_kts20_candidates_s": KTS20,
        "new_candidate_details": [
            {"t_s": round(float(times[i]), 2), "score": float(score[i]),
             "magnitude_p90": float(magnitude[i]),
             "active_fraction": float(active_fraction[i])} for i in selected
        ],
        "top_peaks_before_kts_exclusion": [
            {"t_s": round(float(times[i]), 2), "score": float(score[i]),
             "active_fraction": float(active_fraction[i])} for i in peaks[:30]
        ],
        "runtime_wall_s": round(elapsed, 3),
    }
    out = ROOT / "short_action_rescue_results.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ["sampled_frames", "new_candidates_s", "combined20_candidates_s",
                       "comparison_kts20_candidates_s", "runtime_wall_s"]}, indent=2))


if __name__ == "__main__":
    main()
