"""Training-free local self-similarity boundary proxy inspired by UBoCo/DDM.

This is not a reproduction of UBoCo's trained encoder or DDM-Net.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from labeled_s1_benchmark import ROOT, FFMPEG, ROI, match, ranked_peaks

OUT = Path(__file__).resolve().parent / "local_similarity_boundary_results.json"
BASE = json.loads((Path(__file__).resolve().parent / "labeled_s1_benchmark.json").read_text(encoding="utf-8"))


def frames_1fps(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=1,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frames = []
    t0 = time.perf_counter()
    size = 320 * 180 * 3
    while True:
        raw = process.stdout.read(size)
        if not raw:
            break
        if len(raw) != size:
            process.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(raw, np.uint8).reshape(180, 320, 3)
        x1, y1, x2, y2 = ROI
        rgb = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
        frames.append(Image.fromarray(rgb))
    error = process.stderr.read().decode("utf-8", errors="replace")
    if process.wait() != 0:
        raise RuntimeError(error)
    return frames, time.perf_counter() - t0


def features_for(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            inputs = processor(images=images[i:i+16], return_tensors="pt")
            inputs = {name: value.to("cuda") for name, value in inputs.items()}
            feature = model.get_image_features(**inputs)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def window_score(sim, width):
    n = len(sim)
    values = np.zeros(n)
    for t in range(width, n - width):
        left = sim[t-width:t, t-width:t]
        right = sim[t:t+width, t:t+width]
        # Exclude the identity diagonal when measuring same-side cohesion.
        same_left = (left.sum() - np.trace(left)) / (width * (width - 1))
        same_right = (right.sum() - np.trace(right)) / (width * (width - 1))
        cross = sim[t-width:t, t:t+width].mean()
        values[t] = max(0., (same_left + same_right) / 2 - cross)
    return values


def main():
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"method": "local within-side minus cross-side CLIP similarity at 3s and 8s; training-free proxy, not UBoCo/DDM-Net implementation",
              "label_used_for_candidate_selection": False, "fps": 1,
              "crop": list(ROI), "min_gap_s": 3, "videos": []}
    for baseline in BASE["videos"]:
        video = ROOT / baseline["video"].removesuffix(".mp4") / baseline["video"]
        print("Processing", video.name, flush=True)
        images, decode_s = frames_1fps(video)
        features, feature_s = features_for(images, processor, model)
        sim = features @ features.T
        components = [window_score(sim, w) for w in (3, 8)]
        # Fixed equal-weight multiscale aggregation; no labels used.
        score = sum(c / (np.percentile(c[c > 0], 90) + 1e-9) for c in components) / 2
        times = np.arange(len(score), dtype=float)
        ranked = ranked_peaks(times, score, gap=3)
        block = {"video": video.name, "frames": len(images),
                 "decode_s": decode_s, "feature_s_excluding_load": feature_s,
                 "by_budget": {}}
        for rate in (2, 4, 8):
            k = baseline["by_budget"][str(rate)]["candidate_count"]
            candidates = sorted(float(times[i]) for i in ranked[:k])
            block["by_budget"][str(rate)] = {
                "candidate_count": k, "candidates_s": candidates,
                "metrics": {str(tol): match(baseline["label_boundary_s"], candidates, tol)
                            for tol in (1, 3, 5)}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
