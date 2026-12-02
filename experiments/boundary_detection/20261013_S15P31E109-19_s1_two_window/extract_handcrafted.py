"""팀원 제안 1의 수작업 특징(2fps): 전체 화면과 웍 ROI 각각.
Lab 평균·표준편차, 밝기 엔트로피, LBP 질감 히스토그램, 에지 밀도, 고주파 시간 변화량, ROI 움직임량."""
import sys, subprocess, time
import numpy as np, cv2, imageio_ffmpeg
from pathlib import Path

VID = Path(sys.argv[1]); OUT = Path(sys.argv[2]); FPS = 2
import os
LAND = os.environ.get('ORIENT') == 'landscape'
W, H = (392, 224) if LAND else (224, 392)
# 사선 탑뷰 웍 위치(세로 영상 중하단). extract.py의 DINO ROI와 같은 영역.
ROI = ((slice(int(H * 2 / 16), int(H * 14 / 16)), slice(int(W * 4 / 28), int(W * 24 / 28))) if LAND
       else (slice(int(H * 11 / 28), int(H * 25 / 28)), slice(0, int(W * 15 / 16))))


def lbp_hist(g):
    """균일 LBP(P=8,R=1) 10구간 히스토그램."""
    c = g[1:-1, 1:-1]
    nb = [g[:-2, :-2], g[:-2, 1:-1], g[:-2, 2:], g[1:-1, 2:], g[2:, 2:], g[2:, 1:-1], g[2:, :-2], g[1:-1, :-2]]
    bits = np.stack([(n >= c) for n in nb], 0).astype(np.uint8)
    trans = np.abs(np.diff(np.concatenate([bits, bits[:1]], 0).astype(np.int8), axis=0)).sum(0)
    ones = bits.sum(0)
    code = np.where(trans <= 2, ones, 9)
    h = np.bincount(code.ravel(), minlength=10).astype(np.float32)
    return h / h.sum()


def feats(f, prev_hp):
    lab = cv2.cvtColor(f, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
    hL = np.bincount((g // 8).ravel(), minlength=32).astype(np.float32); hL /= hL.sum()
    ent = float(-(hL[hL > 0] * np.log2(hL[hL > 0])).sum())
    edge = float((cv2.Canny(g, 60, 150) > 0).mean())
    hp = g.astype(np.float32) - cv2.GaussianBlur(g, (0, 0), 2).astype(np.float32)  # 고주파 성분
    hf = 0.0 if prev_hp is None else float(np.abs(hp - prev_hp).mean())
    return np.concatenate([lab.mean(0), lab.std(0), [ent, edge, hf]]).astype(np.float32), lbp_hist(g), hp, g


cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-hwaccel', 'cuda', '-i', str(VID),
       '-vf', f'fps={FPS},scale={W}:{H}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=10**8)
fs = W * H * 3
S = {k: [] for k in ('full_scalar', 'full_lbp', 'roi_scalar', 'roi_lbp', 'roi_motion')}
php = {'full': None, 'roi': None}; pg = None; t0 = time.time(); n = 0
while True:
    buf = p.stdout.read(fs)
    if len(buf) < fs: break
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    a, b, php['full'], g = feats(f, php['full'])
    S['full_scalar'].append(a); S['full_lbp'].append(b)
    a, b, php['roi'], gr = feats(np.ascontiguousarray(f[ROI]), php['roi'])
    S['roi_scalar'].append(a); S['roi_lbp'].append(b)
    S['roi_motion'].append(0.0 if pg is None else float(np.abs(gr.astype(np.float32) - pg).mean() / 255))
    pg = gr.astype(np.float32); n += 1
p.wait()
np.savez_compressed(OUT, **{k: np.array(v, np.float32) for k, v in S.items()})
print('done', VID.stem, n, f'{time.time()-t0:.0f}s', flush=True)
