"""Optical-flow direction features per 1 fps sample (hypothesis: phase changes such as reach -> lift -> transport
-> pour are changes of motion direction, which 1 fps appearance embeddings do not see).

Decode at 4 fps, 128x72 gray (same crop as extract_motion.py), Farneback flow between consecutive frames.
For second i: magnitude-weighted 8-bin direction histogram of the half-window before i ([i-0.5, i]) and after
i ([i, i+0.5]), their L1 change, mean flow (dx, dy) before/after, magnitude before/after, and the
cosine change of the 4x4-cell mean flow field before vs after.
Output: data/flow/<clip>.npz with `x` [n_seconds, d] and `names`.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_motion import AUDIT, HERE, WS, FPS, decode, video_path  # noqa: E402


def flows(frames):
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in frames]
    out = []
    for a, b in zip(gray[:-1], gray[1:]):
        out.append(cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 2, 9, 2, 5, 1.1, 0))
    return np.array(out, np.float32)  # [k, H, W, 2]; flow k is frame k -> k+1


def summarize(fl):
    if len(fl) == 0:
        return np.zeros(8), np.zeros(2), 0.0, np.zeros(32)
    dx, dy = fl[..., 0], fl[..., 1]
    mag = np.hypot(dx, dy)
    ang = (np.arctan2(dy, dx) + np.pi) / (2 * np.pi) * 8
    hist = np.bincount(np.clip(ang.astype(int), 0, 7).ravel(), weights=mag.ravel(), minlength=8)
    tot = hist.sum() + 1e-6
    k, h, w, _ = fl.shape
    cell = fl.reshape(k, 4, h // 4, 4, w // 4, 2).mean((0, 2, 4)).reshape(32)
    return hist / tot, np.array([dx.mean(), dy.mean()]), float(mag.mean()), cell


def features(fl, n):
    rows = []
    for i in range(n):
        k = i * FPS
        hb, mb, gb, cb = summarize(fl[max(0, k - 2):k])
        ha, ma, ga, ca = summarize(fl[k:k + 2])
        cos = 1 - float(cb @ ca / (np.linalg.norm(cb) * np.linalg.norm(ca) + 1e-6))
        rows.append(np.concatenate([hb, ha, [np.abs(hb - ha).sum(), cos, gb, ga, ga - gb], mb, ma, ma - mb]))
    names = [f'dir_before{j}' for j in range(8)] + [f'dir_after{j}' for j in range(8)] + \
            ['dir_l1_change', 'cell_cos_change', 'mag_before', 'mag_after', 'mag_delta',
             'dx_before', 'dy_before', 'dx_after', 'dy_after', 'ddx', 'ddy']
    return np.array(rows, np.float32), names


def one(c, audit):
    cid = c['clip_sha256']
    out = HERE / 'data/flow' / f'{cid}.npz'
    if out.exists():
        return cid, 'cached', 0
    t = time.perf_counter()
    with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
        n = len(z['timestamps_s'])
    fl = flows(decode(video_path(cid, audit), audit[cid]['crop_xywh']))
    x, names = features(fl, n)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, names=np.array(names))
    return cid, f'{len(fl)} flows n={n}', time.perf_counter() - t


def main():
    audit = {c['clip_sha256']: c for c in json.loads(AUDIT.read_text('utf-8-sig'))}
    clips = json.loads((HERE / 'data/context_labels.json').read_text('utf8'))['clips']
    t0 = time.perf_counter()
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as ex:
        for cid, msg, s in ex.map(lambda c: one(c, audit), clips):
            print(cid[:10], msg, f'{s:.1f}s', flush=True)
    print('done', f'{time.perf_counter() - t0:.0f}s')


if __name__ == '__main__':
    main()
