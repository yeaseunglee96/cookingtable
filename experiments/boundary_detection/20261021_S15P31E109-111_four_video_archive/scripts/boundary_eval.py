"""Numerical boundary segmentation and one-to-one timestamp evaluation."""
from functools import lru_cache

import numpy as np

GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]


def kts(features, n_boundaries, min_length=3):
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1, n+1), dtype=np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i, j):
        return (prefix[j, j]-prefix[i, j]-prefix[j, i]+prefix[i, i])/(j-i)
    m = n_boundaries+1
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for s in range(1, m+1):
        for j in range(s*min_length, n+1):
            for i in range((s-1)*min_length, j-min_length+1):
                value = dp[s-1, i]+score(i, j)
                if value > dp[s, j]:
                    dp[s, j], back[s, j] = value, i
    starts, j = [], n
    for s in range(m, 0, -1):
        j = int(back[s, j])
        starts.append(j)
    return sorted(x for x in starts if x > 0)


def metrics(pred, tol=3):
    gt, pred = tuple(sorted(GT)), tuple(sorted(pred))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0, ())
        options = [solve(i+1, j), solve(i, j+1)]
        err = abs(gt[i]-pred[j])
        if err <= tol:
            n, e, pairs = solve(i+1, j+1)
            options.append((n+1, e+err, ((gt[i], pred[j], err),)+pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    n, _, pairs = solve(0, 0)
    matches = [{"gt": g, "candidate": p, "error_s": e} for g, p, e in pairs]
    return {"recall": n/len(gt), "matched": n, "total_gt": len(gt),
            "median_error_s": float(np.median([x["error_s"] for x in matches])) if matches else None,
            "matches": matches,
            "missed_gt": sorted(set(gt)-{x[0] for x in pairs})}
