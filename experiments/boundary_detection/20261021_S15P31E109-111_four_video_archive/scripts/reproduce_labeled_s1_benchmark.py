"""S1 change-point benchmark on locally labeled cooking videos.

The label CSV is opened only after all candidate lists have been generated.
Labels are provisional; this is an exploratory, not held-out, benchmark.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
OUT = Path(__file__).resolve().parent / "labeled_s1_benchmark.json"
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SIZE = (320, 180)
ROI = (26, 14, 275, 169)  # common central cooking area, fixed for all videos
RATES_PER_MIN = (2, 4, 8)


def ranked_peaks(times, score, gap=3.0):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    ordered = sorted(inds, key=lambda i: (-score[i], times[i]))
    selected = []
    for i in ordered:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def peak_score(energy, frames_per_second):
    onset = np.zeros_like(energy)
    span = max(1, round(frames_per_second))
    for i in range(1, len(energy)):
        onset[i] = max(0., energy[i] - np.median(energy[max(0, i - span):i]))
    return (0.5 * energy / (np.percentile(energy, 90) + 1e-9)
            + 0.5 * onset / (np.percentile(onset, 90) + 1e-9))


def diff_energy(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def flow_energy(a, b):
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    patches = [float(np.percentile(p, 90)) for row in np.array_split(magnitude, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def decode_and_compute(video):
    args = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
            "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frame_bytes = SIZE[0] * SIZE[1] * 3
    times4, gray1, images1 = [], [], []
    fast4, flow4 = [], []
    prev4 = prev_flow = None
    t0 = time.perf_counter()
    i = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError(f"partial frame from ffmpeg: {len(buf)} bytes")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        crop = frame[y1:y2, x1:x2]
        gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        small = cv2.resize(gray, (128, 80))
        fast4.append(diff_energy(gray, prev4) if prev4 is not None else 0.)
        flow4.append(flow_energy(small, prev_flow) if prev_flow is not None else 0.)
        times4.append(i / 4.)
        if i % 4 == 0:
            gray1.append(gray)
            images1.append(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        prev4, prev_flow = gray, small
        i += 1
    stderr = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(stderr)
    decode_s = time.perf_counter() - t0
    fast1 = np.zeros(len(gray1))
    for j in range(1, len(gray1)):
        fast1[j] = diff_energy(gray1[j], gray1[j-1])
    return np.asarray(times4), np.asarray(fast4), np.asarray(flow4), fast1, images1, decode_s


def clip_features(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            batch = processor(images=images[i:i+16], return_tensors="pt")
            batch = {k: v.to("cuda") for k, v in batch.items()}
            feature = model.get_image_features(**batch)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def kts_boundaries(features, k, min_len=3):
    n = len(features)
    gram = features @ features.T
    prefix = np.zeros((n + 1, n + 1), np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    # Segment cohesion for every i<j.
    cohesion = np.zeros((n + 1, n + 1), np.float64)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        cohesion[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int32)
    dp[0, 0] = 0.
    for segment in range(1, k + 2):
        for j in range(segment * min_len, n + 1):
            ii = np.arange((segment - 1) * min_len, j - min_len + 1)
            values = dp[segment - 1, ii] + cohesion[ii, j]
            best = int(np.argmax(values))
            dp[segment, j] = values[best]
            back[segment, j] = ii[best]
    j, result = n, []
    for segment in range(k + 1, 0, -1):
        j = int(back[segment, j])
        if j > 0:
            result.append(float(j))
    if len(result) != k:
        raise RuntimeError(f"KTS expected {k}, got {len(result)}")
    return sorted(result)


def match(boundaries, candidates, tolerance):
    gt = tuple(sorted(boundaries))
    pred = tuple(sorted(candidates))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tolerance:
            count, total, pairs = solve(i + 1, j + 1)
            options.append((count + 1, total + err, ((gt[i], pred[j], err),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    count, err, pairs = solve(0, 0)
    return {"found": count, "total": len(gt), "recall": count / len(gt),
            "mean_error_s": err / count if count else None,
            "missed_s": [g for g in gt if g not in {p[0] for p in pairs}],
            "matches": [{"label_boundary_s": a, "candidate_s": b, "error_s": e}
                        for a, b, e in pairs]}


def main():
    label_files = sorted(ROOT.rglob("labels*.csv"))
    assert len(label_files) == 4, [str(x) for x in label_files]
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"design": {"fps_diff_flow": 4, "fps_clip_kts": 1,
              "roi_xyxy_after_320x180_resize": ROI,
              "rates_candidates_per_min": RATES_PER_MIN,
              "min_candidate_gap_s": 3, "kts_min_segment_s": 3,
              "tolerances_s": (1, 3, 5), "labels_used_for_candidate_selection": False},
              "videos": []}
    for label_file in label_files:
        video, = label_file.parent.glob("*.mp4")
        print("Processing", video.name, flush=True)
        times4, fast4, flow4, fast1, images1, decode_s = decode_and_compute(video)
        features, clip_s = clip_features(images1, processor, model)
        duration = len(times4) / 4
        times1 = np.arange(len(fast1), dtype=float)
        ranks = {
            "frame_difference_4fps": (times4, ranked_peaks(times4, peak_score(fast4, 4))),
            "frame_difference_1fps": (times1, ranked_peaks(times1, peak_score(fast1, 1))),
            "optical_flow_4fps": (times4, ranked_peaks(times4, peak_score(flow4, 4))),
        }
        # The labels are deliberately read after all signal/ranking computation.
        rows = list(csv.DictReader(label_file.open(encoding="utf-8-sig", newline="")))
        boundaries = [float(row["start_s"]) for row in rows[1:]]
        block = {"video": video.name, "label_file": label_file.name,
                 "duration_s": duration, "label_boundary_s": boundaries,
                 "label_count": len(rows), "frames_4fps": len(times4),
                 "runtime_decode_and_motion_s": decode_s,
                 "runtime_clip_features_s_excluding_load": clip_s,
                 "by_budget": {}}
        for rate in RATES_PER_MIN:
            k = round(rate * duration / 60)
            condition = {}
            for name, (times, rank) in ranks.items():
                if len(rank) < k:
                    raise RuntimeError(f"{video.name} {name}: {len(rank)} peaks < {k}")
                condition[name] = sorted(round(float(times[i]), 3) for i in rank[:k])
            t0 = time.perf_counter()
            condition["clip_kts_1fps"] = kts_boundaries(features, k)
            kts_s = time.perf_counter() - t0
            condition["uniform"] = [round(float(x), 3) for x in np.linspace(0, duration, k + 2)[1:-1]]
            block["by_budget"][str(rate)] = {"candidate_count": k, "kts_compute_s": kts_s,
                "methods": {name: {"candidates_s": candidates,
                                  "metrics": {str(tol): match(boundaries, candidates, tol)
                                              for tol in (1, 3, 5)}}
                            for name, candidates in condition.items()}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, "labels", len(boundaries), "seconds", round(duration, 1), flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
