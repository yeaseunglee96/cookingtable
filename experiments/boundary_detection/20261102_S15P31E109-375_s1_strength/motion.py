"""S15P31E109-375 움직임 특징(가설: 1fps 사진 임베딩에 없는 손 움직임 시작·멈춤이 행위 경계를 알려 준다). 모델 호출 없음.

입력: local-data/ek100_work/frames_4fps_320g/<영상>/<n>.jpg (n/4초, 320px 흑백)
특징(초 t마다, 4개 표본 [t-0.5, t+0.5) 안에서):
- 4×4 칸별 이웃 프레임 절대 차이 평균(16) + 전체 평균(1)
- Farneback 광류 크기 평균·90분위(2), 광류 방향 히스토그램 8칸(크기 가중)
출력: [n초, 27] 배열 (local-data/ek100_work/motion4/<영상>.npy)
"""
import pathlib
import sys

import cv2
import numpy as np

import lab

SRC = lab.WORK / "frames_4fps_320g"
OUT = lab.WORK / "motion4"


def features(vid):
    p = OUT / f"{vid}.npy"
    if p.exists():
        return np.load(p)
    files = sorted((SRC / vid).glob("*.jpg"))
    g = [cv2.imread(str(f), cv2.IMREAD_GRAYSCALE).astype(np.float32) for f in files]
    H, W = g[0].shape
    per = []
    for a, b in zip(g[:-1], g[1:]):
        d = np.abs(b - a)
        cells = d[: H // 4 * 4, : W // 4 * 4].reshape(4, H // 4, 4, W // 4).mean((1, 3)).ravel()
        flow = cv2.calcOpticalFlowFarneback(a.astype(np.uint8), b.astype(np.uint8), None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        hist = np.bincount((ang.ravel() / (2 * np.pi) * 8).astype(int) % 8, weights=mag.ravel(), minlength=8) / mag.size
        per.append(np.concatenate([cells, [d.mean(), mag.mean(), np.percentile(mag, 90)], hist]))
    per = np.array(per)
    n = len(g) // 4
    out = np.stack([per[max(0, 4 * t - 2):4 * t + 2].mean(0) for t in range(n)])
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(p, out.astype(np.float32))
    return out


if __name__ == "__main__":
    vids = [d.name for d in SRC.iterdir() if (d / "00000.jpg").exists()] if len(sys.argv) < 2 else sys.argv[1:]
    for v in vids:
        features(v)
    print(len(vids), "videos")



OUT_H = lab.WORK / "motion4_hand"


def hand_features(vid):
    """21회차: 1인칭 손 작업 영역(가로 20~80%, 세로 35~100%) 광류만. 크기 평균·90분위, 8방향, 가로 4칸 크기(=14)."""
    p = OUT_H / f"{vid}.npy"
    if p.exists():
        return np.load(p)
    files = sorted((SRC / vid).glob("*.jpg"))
    g = [cv2.imread(str(f), cv2.IMREAD_GRAYSCALE) for f in files]
    H, W = g[0].shape
    y0, x0, x1 = int(H * .35), int(W * .2), int(W * .8)
    per = []
    for a, b in zip(g[:-1], g[1:]):
        a_, b_ = a[y0:, x0:x1], b[y0:, x0:x1]
        flow = cv2.calcOpticalFlowFarneback(a_, b_, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        hist = np.bincount((ang.ravel() / (2 * np.pi) * 8).astype(int) % 8, weights=mag.ravel(), minlength=8) / mag.size
        cols = mag[:, : mag.shape[1] // 4 * 4].reshape(mag.shape[0], 4, -1).mean((0, 2))
        per.append(np.concatenate([[mag.mean(), np.percentile(mag, 90)], hist, cols]))
    per = np.array(per)
    n = len(g) // 4
    out = np.stack([per[max(0, 4 * t - 2):4 * t + 2].mean(0) for t in range(n)])
    OUT_H.mkdir(parents=True, exist_ok=True)
    np.save(p, out.astype(np.float32))
    return out
