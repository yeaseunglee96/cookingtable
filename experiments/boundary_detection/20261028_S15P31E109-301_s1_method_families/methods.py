"""라벨 없이 후보를 만드는 새 방법 계열(N01~N21). cache/<key>/{low_4hz,gpu}.npz 만 읽는다.

각 방법은 (feats, counts) -> {"2": [...], "4": [...], "8": [...]} 이며 시각은 초.
"""
from __future__ import annotations

import numpy as np
import yaml

from common import CACHE, HERE, kts_boundaries, ranked_peaks

CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
M = CFG["methods"]
GAP = CFG["candidates"]["peak_gap_s"]
SEED = 20261028


# --- 신호 도구 ---------------------------------------------------------------

def zscore(x):
    x = np.asarray(x, np.float64)
    sd = x.std(0)
    keep = sd > 1e-8
    return (x[:, keep] - x[:, keep].mean(0)) / sd[keep]


def to_1hz(x, fps):
    n = len(x) // fps
    return x[: n * fps].reshape(n, fps, *x.shape[1:]).mean(1)


def maxpool_1hz(s, fps):
    n = int(np.ceil(len(s) / fps))
    return np.array([s[i * fps:(i + 1) * fps].max() for i in range(n)])


def smooth(s, n):
    if n <= 1:
        return s
    k = np.ones(n) / n
    return np.convolve(np.pad(s, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")


def window_contrast(x, w):
    """앞 w개 평균과 뒤 w개 평균의 L2 거리 / sqrt(d). 경계 시각 = 뒤 창의 첫 샘플."""
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[:, None]
    c = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
    s = np.zeros(len(x))
    for t in range(w, len(x) - w + 1):
        a = (c[t] - c[t - w]) / w
        b = (c[t + w] - c[t]) / w
        s[t] = np.linalg.norm(a - b) / np.sqrt(x.shape[1])
    return s


def cosine_window(x, w):
    s = np.zeros(len(x))
    for t in range(w, len(x) - w + 1):
        a, b = x[t - w:t].mean(0), x[t:t + w].mean(0)
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        s[t] = 1 - a @ b / (na * nb) if na > 1e-9 and nb > 1e-9 else 0.0
    return s


def js_window(p, w):
    eps = 1e-9
    s = np.zeros(len(p))
    for t in range(w, len(p) - w + 1):
        a, b = p[t - w:t].mean(0) + eps, p[t:t + w].mean(0) + eps
        m = (a + b) / 2
        s[t] = 0.5 * (a * np.log(a / m)).sum() + 0.5 * (b * np.log(b / m)).sum()
    return s


def onset(s, fps, median_s):
    m = max(1, round(median_s * fps))
    out = np.zeros_like(s)
    for i in range(1, len(s)):
        out[i] = max(0.0, s[i] - np.median(s[max(0, i - m):i]))
    return out


def peaks(score, fps, counts):
    times = np.arange(len(score)) / fps
    order = ranked_peaks(times, np.asarray(score, float), gap=GAP)
    return {key: sorted(round(float(times[i]), 3) for i in order[:k]) for key, k in counts.items()}, (times, order)


def pick(score, fps, counts):
    return peaks(score, fps, counts)[0]


def kts(x, counts):
    return {key: kts_boundaries(np.asarray(x, np.float64), k, CFG["candidates"]["kts_min_len"]) for key, k in counts.items()}


def ranked_with_fill(first, fill, counts):
    """first, fill: 시각 순위 목록. first 를 먼저 쓰고 GAP 안에 겹치지 않는 fill 로 채운다."""
    out = {}
    for key, k in counts.items():
        sel = []
        for t in list(first) + list(fill):
            if len(sel) >= k:
                break
            if all(abs(t - u) >= GAP for u in sel):
                sel.append(t)
        out[key] = sorted(round(float(t), 3) for t in sel)
    return out


# --- 특징 묶음 ---------------------------------------------------------------

class Feats:
    def __init__(self, key):
        z = np.load(CACHE / key / "low_4hz.npz")
        self.low, self.names, self.fps = z["x"].astype(np.float64), list(z["names"]), int(z["fps"])
        g = np.load(CACHE / key / "gpu.npz")
        self.hand, self.coco, self.clip, self.zs = (g[k].astype(np.float64) for k in ("hand", "coco", "clip", "zs"))
        self.dfps, self.cfps = int(g["det_fps"]), int(g["clip_fps"])
        self._cache = {}

    def col(self, *names):
        return self.low[:, [self.names.index(n) for n in names]]

    @property
    def flow(self):
        return self.low[:, :14]

    def rhythm(self):
        """1Hz 주기성 5d: 움직임 평균·표준편차·자기상관 최대(0.5~2초)·스펙트럼 엔트로피·주 주파수."""
        if "rhythm" in self._cache:
            return self._cache["rhythm"]
        m = self.low[:, 14:23].mean(1)
        f = self.fps
        half = CFG["features"]["periodicity"]["window_s"] * f // 2
        lo, hi = (round(s * f) for s in CFG["features"]["periodicity"]["lags_s"])
        rows = []
        for sec in range(len(m) // f):
            c = sec * f + f // 2
            seg = m[max(0, c - half): c + half]
            seg0 = seg - seg.mean()
            den = (seg0 ** 2).sum() + 1e-9
            ac = max((seg0[:-L] * seg0[L:]).sum() / den for L in range(lo, min(hi, len(seg) - 1) + 1)) if len(seg) > hi else 0.0
            p = np.abs(np.fft.rfft(seg0)) ** 2
            p = p[1:]
            q = p / (p.sum() + 1e-12)
            ent = -(q * np.log(q + 1e-12)).sum() / np.log(len(q)) if len(q) > 1 else 0.0
            dom = (np.argmax(p) + 1) / len(seg) if len(p) else 0.0
            rows.append([seg.mean(), seg.std(), ac, ent, dom])
        self._cache["rhythm"] = np.asarray(rows)
        return self._cache["rhythm"]

    def low_1hz(self):
        return zscore(to_1hz(self.low, self.fps))


# --- 방법 ---------------------------------------------------------------------

def N01_bgs_onset(F, c):
    s = smooth(F.col("fg_roi")[:, 0], F.fps * M["N01_bgs_onset"]["smooth_s"])
    return pick(onset(s, F.fps, M["N01_bgs_onset"]["onset_median_s"]), F.fps, c)


def N02_bgs_window(F, c):
    return pick(N02_score(F), F.fps, c)


def N02_score(F):
    return window_contrast(zscore(F.col("fg_full", "fg_roi")), M["N02_bgs_window"]["window_s"] * F.fps)


def N03_skin_window(F, c):
    return pick(window_contrast(zscore(F.col("skin_full", "skin_roi")), M["N03_skin_window"]["window_s"] * F.fps), F.fps, c)


def N04_score(F):
    return window_contrast(zscore(F.hand) if F.hand[:, 0].any() else np.zeros((len(F.hand), 1)),
                           M["N04_hand_window"]["window_s"] * F.dfps)


def N04_hand_window(F, c):
    return pick(N04_score(F), F.dfps, c)


def N05_hand_onset(F, c):
    s = smooth(F.hand[:, 1], F.dfps * M["N05_hand_onset"]["smooth_s"])
    return pick(onset(s, F.dfps, M["N05_hand_onset"]["onset_median_s"]), F.dfps, c)


def N06_object_window(F, c):
    return pick(cosine_window(F.coco + 1e-3, M["N06_object_window"]["window_s"] * F.dfps), F.dfps, c)


def N07_score(F):
    return window_contrast(zscore(F.flow), M["N07_flow_window"]["window_s"] * F.fps)


def N07_flow_window(F, c):
    return pick(N07_score(F), F.fps, c)


def N08_flow_kts(F, c):
    return kts(zscore(to_1hz(F.flow, F.fps)), c)


def N09_rotation_window(F, c):
    x = zscore(F.col("flow_curl_abs", "flow_curl", "flow_div"))
    return pick(window_contrast(x, M["N09_rotation_window"]["window_s"] * F.fps), F.fps, c)


def N10_score(F):
    return window_contrast(zscore(F.rhythm()), M["N10_rhythm_window"]["window_s"])


def N10_rhythm_window(F, c):
    return pick(N10_score(F), 1, c)


def N11_rhythm_kts(F, c):
    return kts(zscore(F.rhythm()), c)


def N12_lowlevel_kts(F, c):
    return kts(F.low_1hz(), c)


def N13_score(F):
    return window_contrast(zscore(F.low), M["N13_lowlevel_window"]["window_s"] * F.fps)


def N13_lowlevel_window(F, c):
    return pick(N13_score(F), F.fps, c)


def _pca(x, d):
    x = x - x.mean(0)
    u, s, vt = np.linalg.svd(x, full_matrices=False)
    return x @ vt[:d].T / (s[:d] / np.sqrt(len(x)) + 1e-9)


def N14_lowlevel_hmm(F, c):
    from sklearn.mixture import GaussianMixture
    cfg = M["N14_lowlevel_hmm"]
    x = _pca(F.low_1hz(), 8)
    g = GaussianMixture(cfg["states"], covariance_type="diag", random_state=SEED, reg_covar=1e-3).fit(x)
    ll = g._estimate_weighted_log_prob(x)
    n, K = ll.shape
    lam = cfg["switch_penalty"]
    dp, bp = ll[0].copy(), np.zeros((n, K), int)
    for t in range(1, n):
        trans = dp[None, :] - lam * (1 - np.eye(K))
        bp[t] = trans.argmax(1)
        dp = trans.max(1) + ll[t]
    st = np.zeros(n, int)
    st[-1] = dp.argmax()
    for t in range(n - 1, 0, -1):
        st[t - 1] = bp[t, st[t]]
    r = g.predict_proba(x)
    jump = np.zeros(n)
    for t in range(2, n - 1):
        jump[t] = 0.5 * np.abs(r[t:t + 2].mean(0) - r[t - 2:t].mean(0)).sum()
    sw = [t for t in range(1, n) if st[t] != st[t - 1]]
    first = [float(t) for t in sorted(sw, key=lambda t: -jump[t])]
    _, (times, order) = peaks(N13_score(F), F.fps, c)
    return ranked_with_fill(first, [times[i] for i in order], c)


def N15_lowlevel_bocpd(F, c):
    cfg = M["N15_lowlevel_bocpd"]
    x = _pca(F.low_1hz(), 3)
    n, d = x.shape
    H, R = cfg["hazard"], cfg["rmax"]
    # 정규 분포, 평균 미지(사전 N(0,1)), 분산 1 고정 — 차원 독립
    logR = np.array([0.0])
    mu, kappa = np.zeros((1, d)), np.ones(1)
    score = np.zeros(n)
    for t in range(n):
        var = 1 + 1 / kappa
        lp = -0.5 * (((x[t] - mu) ** 2) / var[:, None] + np.log(2 * np.pi * var)[:, None]).sum(1)
        grow = logR + lp + np.log(1 - H)
        cp = np.logaddexp.reduce(logR + lp + np.log(H))
        logR = np.concatenate([[cp], grow])
        logR -= np.logaddexp.reduce(logR)
        mu = np.vstack([np.zeros((1, d)), (mu * kappa[:, None] + x[t]) / (kappa[:, None] + 1)])
        kappa = np.concatenate([[1.0], kappa + 1])
        if len(logR) > R:
            logR, mu, kappa = logR[:R], mu[:R], kappa[:R]
            logR -= np.logaddexp.reduce(logR)
        score[t] = np.exp(logR[:3]).sum()
    # score[t] 는 t 까지 본 뒤 최근 3초 안에 변화가 있었을 확률이라 변화 시각보다 늦게 오른다. 한 칸만 앞으로 당긴다.
    shifted = np.concatenate([score[1:], [0.0]])
    return pick(shifted, 1, c)


def N16_score(F):
    return js_window(F.zs, M["N16_zeroshot_window"]["window_s"] * F.cfps)


def N16_zeroshot_window(F, c):
    return pick(N16_score(F), F.cfps, c)


def N17_zeroshot_kts(F, c):
    return kts(np.sqrt(F.zs), c)


def N18_zeroshot_switch(F, c):
    p = np.vstack([F.zs[max(0, i - 1):i + 2].mean(0) for i in range(len(F.zs))])
    st = p.argmax(1)
    s = N16_score(F)
    sw = [t for t in range(1, len(st)) if st[t] != st[t - 1]]
    first = [t / F.cfps for t in sorted(sw, key=lambda t: -s[t])]
    _, (times, order) = peaks(s, F.cfps, c)
    return ranked_with_fill(first, [times[i] for i in order], c)


def N19_clip_full_kts(F, c):
    return kts(F.clip, c)


def clip_window_score(F):
    return cosine_window(F.clip, 3)


def _fusion(parts):
    n = min(len(p) for p in parts)
    ranks = []
    for p in parts:
        p = p[:n]
        r = np.argsort(np.argsort(p)) / max(1, n - 1)
        ranks.append(r)
    return np.mean(ranks, 0)


def _members(F):
    return [maxpool_1hz(N02_score(F), F.fps), maxpool_1hz(N04_score(F), F.dfps), maxpool_1hz(N07_score(F), F.fps),
            N10_score(F), maxpool_1hz(N16_score(F), F.cfps)]


def N20_fusion_new(F, c):
    return pick(_fusion(_members(F)), 1, c)


def N21_fusion_all(F, c):
    return pick(_fusion(_members(F) + [maxpool_1hz(clip_window_score(F), F.cfps)]), 1, c)


def _ranked_times(score, fps):
    times = np.arange(len(score)) / fps
    return [float(times[i]) for i in ranked_peaks(times, np.asarray(score, float), gap=GAP)]


def N06_score_ranked(F):
    """combos.py 용: N06 피크를 점수 순서로."""
    return _ranked_times(cosine_window(F.coco + 1e-3, M["N06_object_window"]["window_s"] * F.dfps), F.dfps)


def N09_score_ranked(F):
    x = zscore(F.col("flow_curl_abs", "flow_curl", "flow_div"))
    return _ranked_times(window_contrast(x, M["N09_rotation_window"]["window_s"] * F.fps), F.fps)


METHODS = {name: fn for name, fn in globals().items() if name[:1] == "N" and name[1:3].isdigit() and "_score" not in name}
