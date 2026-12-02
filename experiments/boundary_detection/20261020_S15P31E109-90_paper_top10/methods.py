"""Paper-derived detectors. No labels, reference counts, or action text enter here."""
import math
import numpy as np
import ruptures as rpt


def novelty(x, half_window=10):
    """Foote Gaussian checkerboard contraction over cosine similarity.

    g' (X X') g == ||g' X||^2 avoids materializing all pairwise similarities.
    Equal Gaussian mass on each side; full context only, no padded endpoints.
    """
    w = half_window
    t = np.arange(-w, w) + 0.5
    g = np.exp(-0.5 * (t / (w / 2)) ** 2)
    g[:w] /= g[:w].sum()
    g[w:] /= g[w:].sum()
    g[w:] *= -1
    score = np.zeros(len(x))
    for i in range(w, len(x)-w+1):
        d = g @ x[i-w:i+w]
        score[i] = float(d @ d)
    return score


def score_order(score, spacing=2):
    blocked = np.zeros(len(score), dtype=bool)
    order = []
    for i in np.argsort(-score, kind='stable'):
        if not 0 < i < len(score)-1 or blocked[i] or score[i] <= 0:
            continue
        order.append(int(i))
        blocked[max(0, i-spacing+1):i+spacing] = True
    return order


def budget_pelt(algo, cap, steps=18):
    """Use only unlabeled features/counts to choose a penalty under the cap.

    Each returned segmentation is a PELT penalized optimum. Count jumps can leave
    unused budget; do not invent/fill boundaries or claim fixed-count optimality.
    """
    trials = []
    def predict(penalty):
        b = [int(i) for i in algo.predict(pen=float(penalty))[:-1]]
        trials.append(dict(penalty=float(penalty), count=len(b), boundaries=b))
        return b
    lo, hi = 1e-8, 1.
    low = predict(lo)
    if len(low) <= cap:
        return low, dict(trials=trials, chosen_penalty=lo)
    high = predict(hi)
    while len(high) > cap:
        hi *= 2
        high = predict(hi)
        if hi > 1e8:
            raise RuntimeError('No feasible penalty')
    best, chosen = high, hi
    for _ in range(steps):
        mid = (lo + hi) / 2
        b = predict(mid)
        if len(b) > cap:
            lo = mid
        else:
            hi = mid
            if len(b) >= len(best):
                best, chosen = b, mid
    return best, dict(trials=trials, chosen_penalty=chosen)


def detect_all(x, duration_s, cfg):
    x = np.ascontiguousarray(x, dtype=np.float64)
    assert x.ndim == 2 and np.isfinite(x).all()
    norms = np.linalg.norm(x, axis=1)
    assert np.allclose(norms, 1, atol=1e-5)
    caps = {b: math.ceil(duration_s * b / 60) for b in cfg['candidate_budgets_per_minute']}
    min_size = round(cfg['minimum_segment_seconds'] * cfg['sample_fps'])
    assert max(caps.values()) + 1 <= len(x) // min_size
    linear = rpt.KernelCPD(kernel='linear', min_size=min_size, jump=1).fit(x)
    rbf = rpt.KernelCPD(kernel='rbf', min_size=min_size, jump=1).fit(x)
    bottom = rpt.BottomUp(model='l2', min_size=min_size, jump=1).fit(x)
    # One maximum-count DP call caches every lower-count optimum.
    linear.predict(n_bkps=max(caps.values()))
    order = score_order(novelty(x, round(cfg['novelty_half_window_seconds'] * cfg['sample_fps'])),
                        round(cfg['novelty_nms_seconds'] * cfg['sample_fps']))
    result = {m: {} for m in cfg['paper_methods']}
    metadata = {}
    for budget, cap in caps.items():
        a, pa = budget_pelt(linear, cap, cfg['pelt_penalty_bisections'])
        b, pb = budget_pelt(rbf, cap, cfg['pelt_penalty_bisections'])
        predictions = {'dino_foote_novelty': order[:cap],
                       'dino_kts_linear': linear.predict(n_bkps=cap)[:-1],
                       'dino_bottomup_l2': bottom.predict(n_bkps=cap)[:-1],
                       'dino_pelt_l2_budget': a, 'dino_pelt_rbf_budget': b}
        for method, indices in predictions.items():
            values = sorted(float(i) / cfg['sample_fps'] for i in indices)
            assert len(values) <= cap and len(values) == len(set(values))
            assert all(0 < t < duration_s for t in values)
            result[method][str(budget)] = values
        metadata[str(budget)] = dict(cap=cap, pelt_l2=pa, pelt_rbf=pb)
    return result, metadata
