"""Sub-second motion + colour features per 1 fps sample (new signal for S1; no model weights, no API).

Decode each AI100 clip at 4 fps (same crop as the AI100 extractor, 128x72), then for every second i aggregate the
frames in [i-0.5, i+0.5]:
  motion   : mean |frame diff| on a 4x4 grid between consecutive 4 fps frames (16 cells, max and mean over window)
  colour   : HSV histogram (H16,S8,V8) of the frame at i, and chi2 distance to the frame at i-1
Output: data/motion/<clip>.npz with array `x` [n_seconds, d] and `names`.
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
AUDIT = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs/input_audit_v1/clips.json'
W, H, FPS = 128, 72, 4


def video_path(cid, audit):
    lfs = WS / 'S15P31E109/.git/lfs/objects' / cid[:2] / cid[2:4] / cid
    return lfs if lfs.exists() else WS / 'S15P31E109' / audit[cid]['video_path']


def decode(path, crop):
    x, y, w, h = crop
    vf = f'crop={w}:{h}:{x}:{y},fps={FPS},scale={W}:{H}:flags=area'
    cmd = ['ffmpeg', '-v', 'error', '-threads', '2', '-i', str(path), '-vf', vf, '-pix_fmt', 'bgr24', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


def hsv_hist(f):
    hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    hs = [cv2.calcHist([hsv], [0], None, [16], [0, 180]), cv2.calcHist([hsv], [1], None, [8], [0, 256]),
          cv2.calcHist([hsv], [2], None, [8], [0, 256])]
    v = np.concatenate([h.ravel() for h in hs])
    return v / v.sum() * 3


def features(frames, n):
    gray = frames.mean(-1).astype(np.float32)
    diff = np.abs(np.diff(gray, axis=0))  # diff[k] between frame k and k+1
    cells = diff.reshape(len(diff), 4, H // 4, 4, W // 4).mean((2, 4)).reshape(len(diff), 16)
    hists = np.array([hsv_hist(f) for f in frames])
    rows = []
    for i in range(n):
        k = i * FPS
        lo, hi = max(0, k - 2), min(len(cells), k + 2)
        win = cells[lo:hi] if hi > lo else np.zeros((1, 16), np.float32)
        hk = hists[min(k, len(hists) - 1)]
        hp = hists[min(max(k - FPS, 0), len(hists) - 1)]
        chi = 0.5 * np.sum((hk - hp) ** 2 / (hk + hp + 1e-6))
        g = win.mean(1)
        rows.append(np.concatenate([win.max(0), win.mean(0), [g.max(), g.mean(), g.std(), chi], hk]))
    names = [f'mot_max{j}' for j in range(16)] + [f'mot_mean{j}' for j in range(16)] + ['mot_gmax', 'mot_gmean', 'mot_gstd', 'hsv_chi2'] + \
            [f'hsv{j}' for j in range(32)]
    return np.array(rows, np.float32), names


def one(c, audit):
    cid = c['clip_sha256']
    out = HERE / 'data/motion' / f'{cid}.npz'
    if out.exists():
        return cid, 'cached', 0
    t = time.perf_counter()
    with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
        n = len(z['timestamps_s'])
    frames = decode(video_path(cid, audit), audit[cid]['crop_xywh'])
    x, names = features(frames, n)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, names=np.array(names), decoded_frames=len(frames))
    return cid, f'{len(frames)} frames n={n}', time.perf_counter() - t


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
