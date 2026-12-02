"""ASOT(Xu & Gould, CVPR 2024, arXiv 2404.01518) 추론 단계의 numpy 재구현. 모델 호출 없음.

목적식: 0.5 * FGW(T; C, alpha, radius) + lambda_actions * KL(T^T 1 || 1/K) - eps * H(T)
제약: 프레임 쪽 주변분포는 1/N로 고정(ub_frames=False), 동작 쪽은 KL 벌점으로 느슨하게(ub_actions=True).
풀이: 거울 하강(곱셈 갱신) 후 프레임 쪽으로 행 정규화. 기본값은 공식 코드 segment_asot와 같다.

  python asot_own.py   # 합성 계단 특징으로 경계 복원 점검
"""
from __future__ import annotations

import numpy as np


def band_sum(x, r):
    """각 행 i에 대해 sum_{0<|i-j|<=r} x[j] (프레임 축 띠 합, 가장자리는 자름)."""
    c = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
    n = len(x)
    i = np.arange(n)
    lo, hi = np.clip(i - r, 0, n), np.clip(i + r + 1, 0, n)
    return c[hi] - c[lo] - x


def asot(cost, eps=0.07, alpha=0.3, radius=0.04, lambda_actions=0.05, iters=25):
    """cost: (N, K) 프레임-원형 비용. 반환: 행 합이 1인 소프트 배정 (N, K)."""
    n, k = cost.shape
    r = max(1, int(n * radius))
    dx, dy = 1.0 / n, 1.0 / k
    t = np.full((n, k), dx * dy)
    step = None
    for _ in range(iters):
        t_ck = t.sum(1, keepdims=True) - t                     # Ck = 1 - I (다른 동작끼리 비용 1)
        g = alpha * band_sum(t_ck, r) / radius + (1 - alpha) * cost  # FGW 기울기(시간상 가까운 프레임이 다른 동작이면 벌점)
        g = g + eps * np.log(t + 1e-12)                        # 엔트로피 항
        g = g + lambda_actions * (np.log(t.sum(0, keepdims=True) / dy + 1e-12) + 1)  # 동작 쪽 불균형 KL
        if step is None:
            step = 4.0 / np.abs(g).max()  # 공식 코드는 g.max(). 비용이 작으면 걸음이 커져 터져서 절댓값으로 바꿈(config_asot.yaml)
        t = t * np.exp(-step * g)
        t = np.nan_to_num(t / t.sum(1, keepdims=True), posinf=0.0, neginf=0.0) * dx
    return t * n


def prototypes(x, k, rho, seed):
    """k-평균 중심을 원형으로, 비용 = 1 - cos. rho > 0이면 중심을 평균 시각 순으로 정렬하고 시간 사전을 더한다."""
    from sklearn.cluster import KMeans

    km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)
    cent = km.cluster_centers_
    if rho > 0:
        order = np.argsort([np.mean(np.where(km.labels_ == j)[0]) if np.any(km.labels_ == j) else 1e9 for j in range(k)])
        cent = cent[order]
    cent = cent / np.maximum(np.linalg.norm(cent, axis=1, keepdims=True), 1e-12)
    cost = 1.0 - x @ cent.T
    cost = (cost - cost.min()) / max(cost.max() - cost.min(), 1e-12)  # 영상마다 0~1로 재조정(asot_v2)
    if rho > 0:
        n = len(x)
        cost = cost + rho * np.abs(np.arange(n)[:, None] / n - np.arange(k)[None, :] / k)
    return cost


def change_score(p, w=2):
    """앞 w초와 뒤 w초 평균 배정의 전체 변동 거리."""
    s = np.zeros(len(p))
    for i in range(1, len(p)):
        s[i] = 0.5 * np.abs(p[max(0, i - w):i].mean(0) - p[i:i + w].mean(0)).sum()
    return s


def _selftest():
    rng = np.random.default_rng(0)
    bounds = [0, 40, 75, 130, 160, 220]                        # 마지막 원형은 첫 원형의 반복(요리의 되풀이 동작 흉내)
    protos = rng.normal(size=(4, 64))
    seq = [0, 1, 2, 3, 0]
    x = np.vstack([protos[seq[j]] + 0.6 * rng.normal(size=(bounds[j + 1] - bounds[j], 64)) for j in range(5)])
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    for rho in (0.0, 0.15):
        p = asot(prototypes(x, 4, rho, 1))
        s = change_score(p)
        top = sorted(np.argsort(-s)[:40])
        found = [b for b in bounds[1:-1] if any(abs(b - t) <= 2 for t in top)]
        hard = np.argmax(p, 1)
        print(f"rho={rho}: 원형 쪽 경계 {np.flatnonzero(np.diff(hard)) + 1} / 정답 {bounds[1:-1]} / 점수 상위에서 찾은 경계 {found}")


if __name__ == "__main__":
    _selftest()
