"""ConvNeXt-Tiny (torchvision ImageNet-1k weights) 1 fps embeddings (hypothesis: MobileNet576 misses fine object /
hand state that a larger backbone's spatial features see, e.g. knife in hand vs on board).

Runs in a separate CPU venv (system torch DLL fails to load on this PC); model code is torchvision's, only the
published weights are downloaded. Decode at 1 fps on the AI100 nominal grid (t = 0, 1, 2 ... s, same crop),
resize 384x224, ImageNet normalisation. Per second: global mean of the last stage (768) + 2x4 grid of that stage (8x768),
stored float16. Output: data/convnext/<clip>.npz with `mean`, `grid`.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torchvision.models import ConvNeXt_Tiny_Weights, convnext_tiny

HERE = Path(__file__).resolve().parent
WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
AUDIT = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs/input_audit_v1/clips.json'
W, H = 384, 224
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def video_path(cid, audit):
    lfs = WS / 'S15P31E109/.git/lfs/objects' / cid[:2] / cid[2:4] / cid
    return lfs if lfs.exists() else WS / 'S15P31E109' / audit[cid]['video_path']


def decode(path, crop):
    x, y, w, h = crop
    vf = f'crop={w}:{h}:{x}:{y},fps=1,scale={W}:{H}:flags=area'
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '4', '-i', str(path), '-vf', vf, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


@torch.inference_mode()
def embed(backbone, frames, batch=16):
    mean, grid = [], []
    for s in range(0, len(frames), batch):
        x = (frames[s:s + batch].astype(np.float32) / 255 - MEAN) / STD
        f = backbone(torch.from_numpy(x).permute(0, 3, 1, 2).contiguous())  # [b, 768, 7, 12]
        mean.append(f.mean((2, 3)).numpy())
        grid.append(F.adaptive_avg_pool2d(f, (2, 4)).flatten(2).transpose(1, 2).numpy())
    return np.concatenate(mean), np.concatenate(grid)


def main():
    torch.set_num_threads(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
    backbone = convnext_tiny(weights=ConvNeXt_Tiny_Weights.IMAGENET1K_V1).features.eval()
    audit = {c['clip_sha256']: c for c in json.loads(AUDIT.read_text('utf-8-sig'))}
    clips = json.loads((HERE / 'data/context_labels.json').read_text('utf8'))['clips']
    t0 = time.perf_counter()
    for c in sorted(clips, key=lambda c: c['duration_s']):
        cid = c['clip_sha256']
        out = HERE / 'data/convnext' / f'{cid}.npz'
        if out.exists():
            continue
        t = time.perf_counter()
        with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
            n = len(z['timestamps_s'])
        frames = decode(video_path(cid, audit), audit[cid]['crop_xywh'])
        frames = np.concatenate([frames, np.repeat(frames[-1:], max(0, n - len(frames)), 0)])[:n]
        mean, grid = embed(backbone, frames)
        out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out, mean=mean.astype(np.float16), grid=grid.astype(np.float16), decoded=len(frames))
        print(cid[:10], n, f'{time.perf_counter() - t:.1f}s', f'total {time.perf_counter() - t0:.0f}s', flush=True)
    print('done', f'{time.perf_counter() - t0:.0f}s')


if __name__ == '__main__':
    main()
