"""고전 컴퓨터 비전 특징 (임베딩·모델 호출 없음). 원본을 4fps로 읽어 프레임마다 손·움직임 특징을 만든다.

  python cv_features.py             # 16편 특징 계산 (캐시: tmp/video_chunk_pipeline/<id>/cv_4hz.npz)

특징 (4Hz, 값 i는 i/4초 프레임과 바로 앞 프레임 사이):
  coarse   20×12로 줄인 회색조의 인접 차이 평균 — 거품 같은 작은 움직임은 평균되어 사라지고 도구·손의 큰 움직임만 남는다
  fine     160×90 회색조 인접 차이 평균
  flow     160×90 Farneback 광류 크기의 90분위
  flowc    광류 방향 일관성(평균 벡터 크기 ÷ 평균 크기) — 젓기는 크고 일관된 흐름
  skin     YCrCb 피부색 화소 비율 — 손이 화면에 있는지
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import CACHE, C, ROOT  # noqa: E402

RATE = 4


def features(video):
    out = CACHE / video['video_id'] / f'cv_{RATE}hz.npz'
    if out.exists():
        z = np.load(out)
        return {k: z[k] for k in z.files}
    import cv2
    cv2.setNumThreads(4)
    cap = cv2.VideoCapture(str(ROOT / video['path']))
    native = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = native / RATE
    F = {k: [] for k in ('coarse', 'fine', 'flow', 'flowc', 'skin')}
    prev_c = prev_f = None
    k = idx = 0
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
        small = cv2.resize(img, (160, 90), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        c = cv2.resize(g, (20, 12), interpolation=cv2.INTER_AREA).astype(np.float32)
        ycc = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
        skin = ((ycc[..., 1] > 135) & (ycc[..., 1] < 180) & (ycc[..., 2] > 85) & (ycc[..., 2] < 135)).mean()
        if prev_f is None:
            F['coarse'].append(0.0); F['fine'].append(0.0); F['flow'].append(0.0); F['flowc'].append(0.0)
        else:
            F['coarse'].append(float(np.abs(c - prev_c).mean()))
            F['fine'].append(float(np.abs(g.astype(np.float32) - prev_f.astype(np.float32)).mean()))
            fl = cv2.calcOpticalFlowFarneback(prev_f, g, None, 0.5, 2, 9, 2, 5, 1.1, 0)
            mag = np.hypot(fl[..., 0], fl[..., 1])
            F['flow'].append(float(np.percentile(mag, 90)))
            F['flowc'].append(float(np.hypot(fl[..., 0].mean(), fl[..., 1].mean()) / (mag.mean() + 1e-6)))
        F['skin'].append(float(skin))
        prev_c, prev_f = c, g
        k += 1
    cap.release()
    F = {k: np.array(v, dtype=np.float32) for k, v in F.items()}
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(out, **F)
    return F


if __name__ == '__main__':
    from concurrent.futures import ThreadPoolExecutor
    vids = C.load_videos()
    with ThreadPoolExecutor(4) as ex:
        for v, f in zip(vids, ex.map(features, vids)):
            print(v['video_id'], len(f['coarse']), flush=True)
