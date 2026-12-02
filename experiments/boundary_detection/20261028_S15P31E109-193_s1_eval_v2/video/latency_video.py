"""Per-10-minute-video time of the short-clip encoders: ffmpeg 8 fps decode + per-second 16-frame clip encoding.

Same code path as extract_video.py. Runs one model at a time on one device; decode is timed separately (4 ffmpeg threads).
CPU runs use torch.set_num_threads(4), fp32; GPU runs use autocast fp16, batch 16, synchronized.
Usage: python latency_video.py --video <mp4> --device cuda|cpu --model s3d|r21d
Output: runs/latency_<model>_<device>.json
"""
import torch
import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np

import extract_video as ev

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--device', choices=['cuda', 'cpu'], required=True)
    ap.add_argument('--model', choices=['s3d', 'r21d'], required=True)
    ap.add_argument('--threads', type=int, default=4)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    t0 = time.perf_counter(); frames = ev.decode(a.video, a.threads); t_dec = time.perf_counter() - t0
    n = (len(frames) - 1) // ev.FPS + 1
    enc = ev.Encoders(a.device, (a.model,))
    ev.encode(enc, frames, min(n, 32))  # warm-up (cuDNN autotune, allocator)
    if a.device == 'cuda':
        torch.cuda.synchronize()
    t0 = time.perf_counter(); r = ev.encode(enc, frames, n)
    if a.device == 'cuda':
        torch.cuda.synchronize()
    t_enc = time.perf_counter() - t0
    out = dict(video=Path(a.video).name, seconds=n, frames8=len(frames), model=a.model, device=a.device, threads=a.threads,
               decode_s=t_dec, encode_s=t_enc, total_s=t_dec + t_enc, per_10min_s=(t_dec + t_enc) * 600 / n,
               gpu=torch.cuda.get_device_name(0) if a.device == 'cuda' else None, cpu=platform.processor(),
               out_shape=list(r[a.model][0].shape), note='features only; boundary scoring on top is ms-scale (see unsup/latency)')
    print(json.dumps(out))
    (HERE / 'runs').mkdir(exist_ok=True)
    (HERE / f'runs/latency_{a.model}_{a.device}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
