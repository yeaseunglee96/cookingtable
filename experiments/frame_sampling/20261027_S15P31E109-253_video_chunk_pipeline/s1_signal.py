"""S1 로컬 신호: 2fps로 줄인 회색조 프레임의 인접 차이(전체·3×3 칸 최댓값). 모델 호출 없음, 결과는 tmp 캐시.

  python s1_signal.py            # 16편 전체
값 sig[k]는 (k/2)초 프레임과 바로 앞 프레임의 차이다. 적응 fps 선별(run.py의 adaptive 조건)이 쓴다.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import CACHE, C, ROOT  # noqa: E402

RATE = 2


def signal(video):
    out = CACHE / video['video_id'] / f's1_diff_{RATE}hz.npy'
    if out.exists():
        return np.load(out)
    import cv2
    cap = cv2.VideoCapture(str(ROOT / video['path']))
    native = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = native / RATE
    feats, k, idx = [], 0, 0
    while True:
        target = int(round(k * step))
        if target >= n:
            break
        while idx < target:
            if not cap.grab():
                break
            idx += 1
        ok, img = cap.read()
        idx += 1
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(img, (96, 54), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        feats.append(g)
        k += 1
    cap.release()
    f = np.stack(feats)
    d = np.abs(np.diff(f, axis=0))
    whole = d.mean(axis=(1, 2))
    cells = d.reshape(len(d), 3, 18, 3, 32).mean(axis=(2, 4)).reshape(len(d), 9).max(axis=1)
    sig = np.concatenate([[0.0], 0.5 * whole + 0.5 * cells])
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, sig)
    return sig


if __name__ == '__main__':
    for v in C.load_videos():
        s = signal(v)
        print(v['video_id'], len(s), f'mean={s.mean():.2f} p90={np.percentile(s, 90):.2f}', flush=True)
