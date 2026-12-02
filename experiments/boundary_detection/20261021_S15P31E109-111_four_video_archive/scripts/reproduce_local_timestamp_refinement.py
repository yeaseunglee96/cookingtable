"""Label-blind local timestamp refinement of fixed 4 fps S1 candidates.

The source benchmark JSON supplies candidate times. Labels are loaded only
after all refinements are complete. This is an exploratory comparison against
provisional labels, not a trained or paper-reproduction model.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
FFPROBE = FFMPEG.with_name("ffprobe.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "local_timestamp_refinement_results.json"
ROI = (26, 14, 275, 169)
SIZE = (320, 180)
LOCAL_RADIUS = 1.5


def source_fps(video):
    raw = subprocess.check_output([str(FFPROBE), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "stream=avg_frame_rate",
                                   "-of", "default=noprint_wrappers=1:nokey=1", str(video)], text=True)
    return float(Fraction(raw.strip()))


def decode_candidate_windows(video, candidates):
    """One native-fps sequential decode, storing only local visual features."""
    fps = source_fps(video)
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
               "-i", str(video), "-an", "-sn", "-vf", "scale=320:180",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    windows = [[] for _ in candidates]
    j = 0
    frame_idx = 0
    decoded = kept = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        t = frame_idx / fps
        frame_idx += 1
        decoded += 1
        while j < len(candidates) and t > candidates[j] + LOCAL_RADIUS:
            j += 1
        if j >= len(candidates):
            # Last candidate has passed, so there is no reason to decode further.
            proc.kill()
            break
        if t < candidates[j] - LOCAL_RADIUS:
            continue
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        gray = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (96, 64), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        feat = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        # A 3 s exclusion gap in the source benchmark makes these local windows disjoint.
        windows[j].append((t, gray, feat))
        kept += 1
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.poll() is None:
        proc.wait()
    if proc.returncode not in (0, -9, 1):
        raise RuntimeError(err)
    return windows, fps, decoded, kept


def top_patch_difference(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    vals = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
            for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(vals)[-4:]))


def normal(s):
    p = np.percentile(s, 90)
    return s / (p + 1e-6)


def refine_one(window, candidate, fps):
    if len(window) < 15:
        return candidate, {"reason": "too_few_frames"}
    t = np.array([x[0] for x in window])
    frames = [x[1] for x in window]
    feats = np.stack([x[2] for x in window])
    n = len(t)
    energy = np.zeros(n)
    for i in range(1, n):
        energy[i] = top_patch_difference(frames[i], frames[i - 1])
    # Coarse pass: 15 fps, before/after appearance + motion onset.
    step = 2 if fps > 20 else 1
    inds = np.arange(2, n - 2, step)
    energies = energy[inds]
    onset = np.array([max(0., energy[i] - np.median(energy[max(0, i - round(.5 * fps)):i]))
                      for i in inds])
    span = max(2, round(.4 * fps))
    context = np.array([np.mean(np.abs(np.median(feats[max(0, i - span):i], axis=0)
                                          - np.median(feats[i:min(n, i + span)], axis=0)))
                        for i in inds])
    score = .45 * normal(energies) + .35 * normal(onset) + .20 * normal(context)
    score *= np.exp(-.5 * ((t[inds] - candidate) / .8) ** 2)
    center = int(inds[np.argmax(score)])
    # Fine pass: native fps, first appreciable movement preceding the local peak.
    lo = max(1, center - round(.35 * fps))
    hi = min(n, center + round(.15 * fps) + 1)
    peak = int(lo + np.argmax(energy[lo:hi]))
    baseline = float(np.median(energy[max(0, lo - round(.3 * fps)):lo]))
    threshold = baseline + .35 * max(0., energy[peak] - baseline)
    start = peak
    for i in range(lo, peak + 1):
        if energy[i] >= threshold and (i + 1 > peak or energy[i + 1] >= threshold):
            start = i
            break
    refined = float(t[start])
    return refined, {"coarse_s": float(t[center]), "peak_s": float(t[peak]),
                     "baseline": baseline, "threshold": float(threshold),
                     "shift_s": refined - candidate}


def match(gt, pred, tol):
    gt = tuple(sorted(gt))
    pred = tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tol:
            count, total, pairs = dp(i + 1, j + 1)
            choices.append((count + 1, total + err, ((i, j, err),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    return dp(0, 0)[2]


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"candidate_source": str(SOURCE), "budget_per_min": 4,
              "candidate_method": "frame_difference_4fps", "roi_xyxy_after_320x180_resize": ROI,
              "local_radius_s": LOCAL_RADIUS, "coarse_pass_fps": "native fps / 2",
              "fine_pass_fps": "native", "labels_used_in_refinement": False,
              "timestamp_method": "multi-scale local contrast plus first sustained difference",
              "caveat": "exploratory evaluation on provisional labels"}, "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        candidates = block["by_budget"]["4"]["methods"]["frame_difference_4fps"]["candidates_s"]
        t0 = time.perf_counter()
        windows, fps, decoded, kept = decode_candidate_windows(video, candidates)
        refined_rows = []
        for cand, window in zip(candidates, windows):
            refined, details = refine_one(window, cand, fps)
            refined_rows.append({"candidate_s": cand, "refined_s": round(refined, 3), **details})
        runtime = time.perf_counter() - t0
        result["videos"].append({"video": block["video"], "fps": fps,
                                 "duration_s": block["duration_s"], "decoded_frames": decoded,
                                 "kept_frames": kept, "runtime_s": runtime,
                                 "candidate_count": len(candidates), "candidates": refined_rows})
        print("refined", block["video"], len(candidates), "runtime", round(runtime, 1), flush=True)
    # Labels become available only after every video has a complete prediction list.
    for target, source_video in zip(result["videos"], source["videos"]):
        gt = source_video["label_boundary_s"]
        before = [x["candidate_s"] for x in target["candidates"]]
        after = [x["refined_s"] for x in target["candidates"]]
        target["label_boundary_s"] = gt
        target["metrics"] = {}
        for tol in (.5, 1., 3.):
            a = match(gt, before, tol)
            b = match(gt, after, tol)
            target["metrics"][str(tol)] = {
                "before_found": len(a), "after_found": len(b),
                "before_mae_s": float(np.mean([x[2] for x in a])) if a else None,
                "after_mae_s": float(np.mean([x[2] for x in b])) if b else None}
        # Fixed original correspondence within 3 s, including predictions that drift beyond 3 s.
        fixed = match(gt, before, 3.)
        cases = []
        for gi, pi, old_err in fixed:
            new_err = abs(gt[gi] - after[pi])
            cases.append({"label_s": gt[gi], "before_s": before[pi], "after_s": after[pi],
                          "before_error_s": round(old_err, 3), "after_error_s": round(new_err, 3),
                          "delta_error_s": round(new_err - old_err, 3)})
        target["fixed_pair_cases"] = cases
    result["totals"] = {"videos": len(result["videos"]),
                         "labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "runtime_s": sum(v["runtime_s"] for v in result["videos"]),
                         "decoded_frames": sum(v["decoded_frames"] for v in result["videos"]),
                         "kept_frames": sum(v["kept_frames"] for v in result["videos"])}
    for tol in (.5, 1., 3.):
        key = str(tol)
        result["totals"][key] = {"before_found": sum(v["metrics"][key]["before_found"] for v in result["videos"]),
                                 "after_found": sum(v["metrics"][key]["after_found"] for v in result["videos"])}
    fixed = [c for v in result["videos"] for c in v["fixed_pair_cases"]]
    result["totals"]["fixed_pairs_3s"] = {
        "count": len(fixed),
        "before_mae_s": float(np.mean([c["before_error_s"] for c in fixed])),
        "after_mae_s": float(np.mean([c["after_error_s"] for c in fixed])),
        "improved": sum(c["delta_error_s"] < -.05 for c in fixed),
        "worsened": sum(c["delta_error_s"] > .05 for c in fixed),
        "near_tie": sum(abs(c["delta_error_s"]) <= .05 for c in fixed)}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", DEST, json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
