"""MediaPipe Hand Landmarker features per 1 fps sample (S13; replaces the skin-colour proxy of S9, which fired on boards/food).

Hypothesis: the per-second representation is the bottleneck (probe_repr.py: "cooking" AUC 0.62-0.71); real hand keypoints
say whether hands are present, where they are and whether they grip, which colour/motion statistics cannot.

Two decodes per clip, both cropped like extract_motion.py (audit crop_xywh), 480 px wide:
  1 fps  the bench sampling filter (Task128 extract_features.FILTER select: first frame of every second), so row i is the
         same second as the cached embeddings; landmarks in IMAGE mode -> static features at t=i
  4 fps  extract_motion.decode timing (fps=4, frame 4i ~ second i); landmarks in VIDEO mode (tracking) -> dynamics in
         [i-0.5, i+0.5]: wrist speed before/after, direction change, pinch change, detection rate
Coordinates are normalised to the crop (0..1). Missing hands -> 0 with explicit presence columns (no NaN).
Model: hand_landmarker.task float16 (sha256 in each npz). CPU only (mediapipe Python on Windows), no API.
Run with the isolated venv (mediapipe pulls numpy 2 / opencv 5, which must not touch the shared Python):
  <scratchpad>/mpvenv/Scripts/python.exe hand/extract_mphand.py [workers]
Output: hand/data/<clip>.npz with `x` [n_seconds, d], `names`, timing.
"""
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

HERE = Path(__file__).resolve().parent
PREV = HERE.parent.parent / '20261028_S15P31E109-193_s1_context_f1'
WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
AUDIT = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs/input_audit_v1/clips.json'
MODEL = HERE / 'hand_landmarker.task'
SELECT = "setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)'"  # FILTER without scale/showinfo
OW = 480
FPS = 4


def video_path(cid, audit):  # same as extract_motion.video_path
    lfs = WS / 'S15P31E109/.git/lfs/objects' / cid[:2] / cid[2:4] / cid
    return lfs if lfs.exists() else WS / 'S15P31E109' / audit[cid]['video_path']


def out_size(crop):
    w, h = crop[2], crop[3]
    return OW, int(round(OW * h / w / 2)) * 2


def decode(path, vf, w, h, threads=2):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-threads', str(threads), '-i', str(path), '-an', '-vf', vf, '-vsync', '0',
           '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def vf_for(crop, rate):
    c = '' if crop is None else f'crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]},'
    w, h = (OW, None) if crop is None else out_size(crop)
    scale = f'scale={OW}:-2:flags=area' if crop is None else f'scale={w}:{h}:flags=area'
    return (SELECT + ',' + c + scale) if rate == 1 else f'{c}fps={FPS},{scale}'


def landmarker(mode):
    opt = vision.HandLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(MODEL)), running_mode=mode, num_hands=2,
                                       min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5,
                                       min_tracking_confidence=0.5)
    return vision.HandLandmarker.create_from_options(opt)


def hands_of(res):
    """List of (label, 21x2 array, score) per detected hand."""
    out = []
    for lm, hd in zip(res.hand_landmarks, res.handedness):
        out.append((hd[0].category_name, np.array([[p.x, p.y] for p in lm], np.float32), hd[0].score))
    return out


def run_frames(frames, mode, rate):
    lk = landmarker(mode)
    res = []
    for k, f in enumerate(frames):
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(f))
        r = lk.detect(img) if mode == vision.RunningMode.IMAGE else lk.detect_for_video(img, int(k * 1000 / rate))
        res.append(hands_of(r))
    lk.close()
    return res


def static(hs):
    """Per-frame description: count, mean wrist/centroid, pinch, size, two-hand distance, per-side presence."""
    if not hs:
        return np.zeros(12, np.float32)
    pts = [h[1] for h in hs]
    size = [np.linalg.norm(p[0] - p[9]) + 1e-6 for p in pts]  # wrist -> middle MCP
    pinch = [np.linalg.norm(p[4] - p[8]) / s for p, s in zip(pts, size)]
    cen = np.mean([p.mean(0) for p in pts], 0)
    wr = np.mean([p[0] for p in pts], 0)
    ext = np.mean([np.ptp(p, 0).prod() for p in pts])
    two = np.linalg.norm(pts[0].mean(0) - pts[1].mean(0)) if len(pts) > 1 else 0.0
    lab = {h[0] for h in hs}
    return np.array([len(hs), cen[0], cen[1], wr[0], wr[1], min(pinch), np.mean(pinch), np.mean(size), ext, two,
                     float('Left' in lab), float('Right' in lab)], np.float32)


STATIC_NAMES = ['n_hands', 'cen_x', 'cen_y', 'wrist_x', 'wrist_y', 'pinch_min', 'pinch_mean', 'hand_size', 'bbox_area',
                'two_hand_dist', 'has_left', 'has_right']


def track(res4):
    """Per 4 fps frame: wrist position of the Left/Right hand (nan when absent) and per-frame static row."""
    n = len(res4)
    wr = np.full((n, 2, 2), np.nan, np.float32)
    pin = np.full((n, 2), np.nan, np.float32)
    st = np.zeros((n, 12), np.float32)
    for k, hs in enumerate(res4):
        st[k] = static(hs)
        for lab, p, _ in hs:
            j = 0 if lab == 'Left' else 1
            wr[k, j] = p[0]
            pin[k, j] = np.linalg.norm(p[4] - p[8]) / (np.linalg.norm(p[0] - p[9]) + 1e-6)
    return wr, pin, st


def vel(wr, a, b):
    """Mean wrist velocity over frames a..b per side (nan if fewer than 2 detections), then side-max speed."""
    out = []
    for j in range(2):
        seg = wr[a:b + 1, j]
        ok = ~np.isnan(seg[:, 0])
        if ok.sum() < 2:
            out.append(np.full(2, np.nan)); continue
        idx = np.flatnonzero(ok)
        out.append((seg[idx[-1]] - seg[idx[0]]) / ((idx[-1] - idx[0]) / FPS))
    return np.array(out)  # [2 sides, 2]


def dynamics(wr, pin, st, i, n4):
    k = i * FPS
    a, b = max(0, k - 2), min(n4 - 1, k + 2)
    vb, va = vel(wr, a, min(k, n4 - 1)), vel(wr, min(k, n4 - 1), b)
    sb, sa = np.linalg.norm(vb, axis=1), np.linalg.norm(va, axis=1)
    cos = np.sum(vb * va, 1) / (sb * sa + 1e-6)
    turn = np.nanmax(np.where(np.isnan(cos), np.nan, 1 - cos)) if np.any(~np.isnan(cos)) else 0.0
    rev = float(np.nanmin(cos) < 0) if np.any(~np.isnan(cos)) else 0.0
    spd_b = np.nanmax(sb) if np.any(~np.isnan(sb)) else 0.0
    spd_a = np.nanmax(sa) if np.any(~np.isnan(sa)) else 0.0
    pw = pin[a:b + 1]
    dpin = np.nanmax(np.nanmax(pw, 0) - np.nanmin(pw, 0)) if np.any(~np.isnan(pw)) else 0.0
    w = st[a:b + 1]
    det = (w[:, 0] > 0).mean()
    dn = w[-1, 0] - w[0, 0]
    dcen = np.linalg.norm(w[-1, 1:3] - w[0, 1:3]) if w[-1, 0] > 0 and w[0, 0] > 0 else 0.0
    return np.array([spd_b, spd_a, spd_a - spd_b, turn, rev, dpin, det, w[:, 0].mean(), dn, dcen], np.float32)


DYN_NAMES = ['wspd_before', 'wspd_after', 'wspd_delta', 'wturn', 'wreverse', 'pinch_range', 'det_rate4', 'n_hands4',
             'n_hands_delta', 'cen_jump']


def features(res1, res4, n):
    wr, pin, st4 = track(res4)
    rows = []
    for i in range(n):
        s = static(res1[i]) if i < len(res1) else np.zeros(12, np.float32)
        rows.append(np.concatenate([s, dynamics(wr, pin, st4, i, len(res4))]))
    return np.nan_to_num(np.array(rows, np.float32)), STATIC_NAMES + DYN_NAMES


def one(c, audit, model_sha):
    cid = c['clip_sha256']
    out = HERE / 'data' / f'{cid}.npz'
    if out.exists():
        return cid, 'cached', 0.0
    with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
        n = len(z['embedding'])
    crop = audit[cid]['crop_xywh']
    w, h = out_size(crop)
    path = video_path(cid, audit)
    t0 = time.perf_counter()
    f1 = decode(path, vf_for(crop, 1), w, h)
    f4 = decode(path, vf_for(crop, 4), w, h)
    t1 = time.perf_counter()
    r1 = run_frames(f1, vision.RunningMode.IMAGE, 1)
    r4 = run_frames(f4, vision.RunningMode.VIDEO, FPS)
    t2 = time.perf_counter()
    x, names = features(r1, r4, n)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, names=np.array(names), frames_1fps=len(f1), frames_4fps=len(f4), n_seconds=n,
                        decode_s=t1 - t0, landmark_s=t2 - t1, model_sha256=model_sha, mediapipe=mp.__version__)
    return cid, f'1fps {len(f1)} (n={n}) 4fps {len(f4)} det1 {np.mean(x[:, 0] > 0):.2f} dec {t1 - t0:.1f}s lm {t2 - t1:.1f}s', t2 - t0


def main():
    audit = {c['clip_sha256']: c for c in json.loads(AUDIT.read_text('utf-8-sig'))}
    clips = json.loads((PREV / 'data/context_labels.json').read_text('utf-8-sig'))['clips']
    model_sha = hashlib.sha256(MODEL.read_bytes()).hexdigest()
    t0 = time.perf_counter()
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as ex:
        for cid, msg, s in ex.map(lambda c: one(c, audit, model_sha), clips):
            print(cid[:10], msg, f'{s:.1f}s', flush=True)
    print('done', f'{time.perf_counter() - t0:.0f}s')


if __name__ == '__main__':
    main()
