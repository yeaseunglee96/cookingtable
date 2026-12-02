"""Label-blind, fixed-budget S1 pilot of FlowGEBD-inspired PT and FN.

This is an adaptation for long cooking videos, NOT a reproduction of the paper:
PT uses one full-ROI Lucas-Kanade call for all patch points, FN computes one
full-ROI Farneback field, and FN normalization uses a local 10-second window.
Labels enter only after all four videos' candidates have been written.
"""
from __future__ import annotations

import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "flowgebd_pt_fn_results.json"
SIZE = (320, 180)
ROI = (26, 14, 275, 169)
FPS = 4
GAP = 3.0
PT_THRESHOLD = 0.4
FN_THRESHOLD = 0.25
FN_WINDOW_S = 10
RNG_SEED = 20261015


def patches(width, height):
    """5x5 base patches and 4x4 centroid patches, fixed across videos."""
    rects = []
    xs = np.linspace(0, width, 6).round().astype(int)
    ys = np.linspace(0, height, 6).round().astype(int)
    for row in range(5):
        for col in range(5):
            rects.append((xs[col], ys[row], xs[col + 1], ys[row + 1]))
    mids_x = ((xs[:-1] + xs[1:]) / 2).round().astype(int)
    mids_y = ((ys[:-1] + ys[1:]) / 2).round().astype(int)
    for row in range(4):
        for col in range(4):
            rects.append((mids_x[col], mids_y[row], mids_x[col + 1], mids_y[row + 1]))
    return rects


def sample_points(rect, rng, n=20):
    x1, y1, x2, y2 = rect
    # Deterministic uniform random sampling, with a 2-pixel border for LK.
    if x2 - x1 <= 4 or y2 - y1 <= 4:
        return np.empty((0, 2), np.float32)
    xs = rng.uniform(x1 + 2, x2 - 2, n)
    ys = rng.uniform(y1 + 2, y2 - 2, n)
    return np.stack((xs, ys), axis=1).astype(np.float32)


def ranked_peaks(times, score, k, gap=GAP):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    inds.sort(key=lambda i: (-score[i], times[i]))
    picked = []
    for i in inds:
        if all(abs(times[i] - times[j]) >= gap for j in picked):
            picked.append(i)
        if len(picked) == k:
            break
    if len(picked) != k:
        raise RuntimeError(f"only {len(picked)} peaks for {k} candidates")
    return sorted(round(float(times[i]), 3) for i in picked)


def pt_update(prev, cur, states, rects, rng):
    lengths = [len(s) for s in states]
    if sum(lengths) == 0:
        return [sample_points(r, rng) for r in rects], np.ones(len(rects), np.float32)
    all_points = np.concatenate(states).reshape(-1, 1, 2)
    next_pts, status, _ = cv2.calcOpticalFlowPyrLK(
        prev, cur, all_points, None, winSize=(15, 15), maxLevel=2,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, 0.03))
    if next_pts is None:
        next_pts = all_points.copy()
        status = np.zeros((len(all_points), 1), np.uint8)
    flat = next_pts.reshape(-1, 2)
    status = status.reshape(-1).astype(bool)
    ratios = np.zeros(len(rects), np.float32)
    new_states = []
    start = 0
    for j, (length, rect) in enumerate(zip(lengths, rects)):
        end = start + length
        x1, y1, x2, y2 = rect
        p = flat[start:end]
        old = all_points[start:end, 0, :]
        disp = np.linalg.norm(p - old, axis=1)
        good = (status[start:end] & (p[:, 0] >= x1) & (p[:, 0] < x2)
                & (p[:, 1] >= y1) & (p[:, 1] < y2) & (disp > .03))
        # The reference set has 20 points until reseeding; surviving points
        # must remain a fraction of that original set, not of last frame's survivors.
        ratios[j] = good.sum() / 20
        if ratios[j] < PT_THRESHOLD:
            new_states.append(sample_points(rect, rng))
        else:
            new_states.append(p[good].astype(np.float32))
        start = end
    return new_states, ratios


def flow_patch_max(prev, cur, rects):
    flow = cv2.calcOpticalFlowFarneback(prev, cur, None, .5, 3, 15, 3, 5, 1.2, 0)
    mag = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    return np.array([np.max(mag[y1:y2, x1:x2]) for x1, y1, x2, y2 in rects], np.float32)


def stream_signals(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    x1, y1, x2, y2 = ROI
    rects = patches(x2 - x1, y2 - y1)
    rng = np.random.default_rng(RNG_SEED)
    states = None
    prev = None
    ratios, maxflow = [], []
    count = 0
    t0 = time.perf_counter()
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        gray = cv2.GaussianBlur(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY), (3, 3), 0)
        if prev is None:
            states = [sample_points(r, rng) for r in rects]
            ratios.append(np.ones(len(rects), np.float32))
            maxflow.append(np.zeros(len(rects), np.float32))
        else:
            states, rr = pt_update(prev, gray, states, rects, rng)
            ratios.append(rr)
            maxflow.append(flow_patch_max(prev, gray, rects))
        prev = gray
        count += 1
        if count % 1000 == 0:
            print(video.name, "frames", count, flush=True)
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(err)
    runtime = time.perf_counter() - t0
    return np.arange(count) / FPS, np.stack(ratios), np.stack(maxflow), runtime


def score_signals(ratios, maxflow):
    # PT: drops of retained-track ratio, with multi-patch support.
    drop = 1 - ratios
    pt_votes = (ratios < PT_THRESHOLD).sum(axis=1) / ratios.shape[1]
    pt_top = np.sort(drop, axis=1)[:, -3:].mean(axis=1)
    pt_score = .5 * pt_votes + .5 * pt_top

    # FN: paper's per-patch L2 normalization, adapted from whole 10-s clips
    # to a rolling 10-s window for these 3-8 minute videos.
    win = FN_WINDOW_S * FPS
    sq = np.square(maxflow.astype(np.float64))
    cs = np.vstack((np.zeros((1, sq.shape[1])), np.cumsum(sq, axis=0)))
    normed = np.zeros_like(maxflow, np.float64)
    for i in range(len(maxflow)):
        left, right = max(0, i - win // 2), min(len(maxflow), i + win // 2 + 1)
        normed[i] = maxflow[i] / (np.sqrt(cs[right] - cs[left]) + 1e-9)
    fn_votes = (normed > FN_THRESHOLD).sum(axis=1) / normed.shape[1]
    fn_top = np.sort(normed, axis=1)[:, -3:].mean(axis=1)
    fn_score = .5 * fn_votes + .5 * fn_top
    return pt_score, fn_score, {"pt_trigger_frames": int((pt_votes > 0).sum()),
                                "fn_trigger_frames": int((fn_votes > 0).sum())}


def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tol:
            n, err, pairs = dp(i + 1, j + 1)
            choices.append((n + 1, err + error, ((i, j, error),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    n, err, pairs = dp(0, 0)
    return {"found": n, "total": len(gt), "recall": n / len(gt),
            "mean_error_s": err / n if n else None,
            "missed_s": [gt[i] for i in range(len(gt)) if i not in {p[0] for p in pairs}],
            "matches": [{"label_s": gt[i], "candidate_s": pred[j], "error_s": e}
                        for i, j, e in pairs]}


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"video_count": 4, "fps": FPS, "roi_xyxy_after_320x180_resize": ROI,
              "patches": "5x5 base plus 4x4 centroidal", "pt_points_per_patch": 20,
              "pt_threshold": PT_THRESHOLD, "fn_threshold": FN_THRESHOLD,
              "fn_window_s": FN_WINDOW_S, "min_gap_s": GAP,
              "budget_candidates_per_min": 4, "label_used_to_select_candidates": False,
              "paper_reproduction": False,
              "adaptations": ["shared full-ROI LK and Farneback fields instead of per-patch calculation",
                              "rolling 10-second rather than full-video FN normalization",
                              "continuous patch scores ranked to the same fixed candidate budget"]},
              "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        times, ratios, maxflow, runtime = stream_signals(video)
        pt, fn, triggers = score_signals(ratios, maxflow)
        count = block["by_budget"]["4"]["candidate_count"]
        predictions = {"pt": ranked_peaks(times, pt, count),
                       "fn": ranked_peaks(times, fn, count)}
        result["videos"].append({"video": block["video"], "frames": len(times),
                                 "duration_s": block["duration_s"], "runtime_pt_fn_joint_s": runtime,
                                 "candidate_count": count, "trigger_counts": triggers,
                                 "methods": {key: {"candidates_s": val} for key, val in predictions.items()}})
        DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("done", block["video"], "runtime", round(runtime, 1), flush=True)
    # Every prediction list is fixed before labels are read.
    for pred_block, original in zip(result["videos"], source["videos"]):
        gt = original["label_boundary_s"]
        pred_block["label_boundary_s"] = gt
        for item in pred_block["methods"].values():
            item["metrics"] = {str(tol): match(gt, item["candidates_s"], tol)
                               for tol in (.5, 1, 3)}
    result["totals"] = {"labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "frames": sum(v["frames"] for v in result["videos"]),
                         "runtime_pt_fn_joint_s": sum(v["runtime_pt_fn_joint_s"] for v in result["videos"])}
    for name in ("pt", "fn"):
        result["totals"][name] = {}
        for tol in (.5, 1, 3):
            key = str(tol)
            matched = [p for v in result["videos"] for p in v["methods"][name]["metrics"][key]["matches"]]
            result["totals"][name][key] = {"found": len(matched),
                                          "recall": len(matched) / result["totals"]["labels"],
                                          "matched_mae_s": float(np.mean([p["error_s"] for p in matched])) if matched else None}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("totals", json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
