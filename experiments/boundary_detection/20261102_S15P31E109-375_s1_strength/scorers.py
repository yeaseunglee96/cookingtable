"""S15P31E109-375: 임베딩 시퀀스 e[t] → 경계 강도 s[i](초 i-0.5). 모델 호출 없음."""
import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d


def cos_change(e, w=1):
    """369 S1과 같다: 앞 w초 평균과 뒤 w초 평균의 코사인 거리."""
    n = len(e)
    c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0)
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w)
        a = (c[i] - c[a0]) / (i - a0)
        b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


def multi(e, ws=(1, 2, 4), weights=None):
    parts = [zn(cos_change(e, w)) for w in ws]
    weights = weights or [1] * len(ws)
    return sum(wt * p for wt, p in zip(weights, parts)) / sum(weights)


def zn(s):
    s = np.asarray(s, float)
    return (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def local_norm(s, win=31):
    """영상 안 국소 기준선을 뺀다: 활동이 많은 구간·적은 구간의 차이를 줄인다."""
    med = median_filter(s, size=win, mode="nearest")
    mad = median_filter(np.abs(s - med), size=win, mode="nearest") + 1e-6
    return (s - med) / mad


def smooth(s, k=3):
    return uniform_filter1d(s, k, mode="nearest") if k > 1 else s


def foote(e, k=4):
    """자기 유사 행렬 체커보드 커널 새로움 점수(Foote 2000)."""
    n = len(e)
    S = e @ e.T
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - k), min(n, i + k)
        aa = S[a0:i, a0:i].mean(); bb = S[i:b1, i:b1].mean(); ab = S[a0:i, i:b1].mean()
        s[i] = aa + bb - 2 * ab
    return s


def fuse(scores):
    return sum(zn(s) for s in scores) / len(scores)
