"""Hand-proxy features per 1 fps sample (hypothesis: most context boundaries are hand phase changes such as
reach -> lift -> transport, i.e. changes of where skin-coloured pixels move).

Decode at 4 fps, 128x72 (same crop as extract_motion.py). Skin mask = YCrCb range (Cr 135-180, Cb 85-135).
Per 4 fps frame: skin area, skin centroid, skin-pixel motion (|diff| inside the mask).
For second i: centroid velocity before ([i-0.5, i]) and after ([i, i+0.5]), the angle and magnitude change between
them, skin area change, and masked motion before/after.
Output: data/hand/<clip>.npz with `x` [n_seconds, d] and `names`.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_motion import AUDIT, HERE, WS, FPS, W, H, decode, video_path  # noqa: E402

YY, XX = np.mgrid[0:H, 0:W]


def per_frame(frames):
    rows = []
    prev = None
    for f in frames:
        ycc = cv2.cvtColor(f, cv2.COLOR_BGR2YCrCb)
        mask = ((ycc[..., 1] >= 135) & (ycc[..., 1] <= 180) & (ycc[..., 2] >= 85) & (ycc[..., 2] <= 135))
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
        area = mask.mean()
        cy, cx = (YY[mask].mean() / H, XX[mask].mean() / W) if mask.sum() > 8 else (np.nan, np.nan)
        g = f.mean(-1)
        mot = float(np.abs(g - prev)[mask].mean()) if prev is not None and mask.sum() > 8 else 0.0
        prev = g
        rows.append((area, cx, cy, mot))
    a = np.array(rows, np.float32)
    for j in (1, 2):  # carry centroid through frames without skin
        col = a[:, j]
        ok = ~np.isnan(col)
        col[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), col[ok]) if ok.any() else 0.5
    return a


def features(a, n):
    rows = []
    for i in range(n):
        k = min(i * FPS, len(a) - 1)
        b0, a1 = max(0, k - 2), min(len(a) - 1, k + 2)
        vb = a[k, 1:3] - a[b0, 1:3]
        va = a[a1, 1:3] - a[k, 1:3]
        nb, na = np.linalg.norm(vb), np.linalg.norm(va)
        cos = float(vb @ va / (nb * na)) if nb > 1e-4 and na > 1e-4 else 1.0
        rows.append([a[k, 0], a[a1, 0] - a[b0, 0], nb, na, na - nb, 1 - cos, *vb, *va,
                     a[b0:k + 1, 3].mean(), a[k:a1 + 1, 3].mean(), a[k:a1 + 1, 3].mean() - a[b0:k + 1, 3].mean()])
    names = ['skin_area', 'skin_area_delta', 'hand_speed_before', 'hand_speed_after', 'hand_speed_delta', 'hand_turn',
             'vx_before', 'vy_before', 'vx_after', 'vy_after', 'skin_motion_before', 'skin_motion_after', 'skin_motion_delta']
    return np.nan_to_num(np.array(rows, np.float32)), names


def one(c, audit):
    cid = c['clip_sha256']
    out = HERE / 'data/hand' / f'{cid}.npz'
    if out.exists():
        return cid, 'cached', 0
    t = time.perf_counter()
    with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
        n = len(z['timestamps_s'])
    x, names = features(per_frame(decode(video_path(cid, audit), audit[cid]['crop_xywh'])), n)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, names=np.array(names))
    return cid, f'n={n} skin_area_mean={x[:, 0].mean():.3f}', time.perf_counter() - t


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
