"""One-to-one boundary matching (same objective as archive/outputs/*match*).

Maximize matched count, then minimize total absolute error, over monotone
pairings within the tolerance. Iterative DP so long raw candidate lists do
not hit Python's recursion limit.
"""
from __future__ import annotations

import numpy as np


def match(boundaries, candidates, tolerance):
    gt, pred = sorted(boundaries), sorted(candidates)
    n, m = len(gt), len(pred)
    count = np.zeros((n + 1, m + 1), np.int32)
    err = np.zeros((n + 1, m + 1))
    choice = np.zeros((n + 1, m + 1), np.int8)  # 0 skip gt, 1 skip pred, 2 match
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best = (count[i + 1, j], -err[i + 1, j], 0)
            alt = (count[i, j + 1], -err[i, j + 1], 1)
            if alt[:2] > best[:2]:
                best = alt
            d = abs(gt[i] - pred[j])
            if d <= tolerance:
                alt = (count[i + 1, j + 1] + 1, -(err[i + 1, j + 1] + d), 2)
                if alt[:2] > best[:2]:
                    best = alt
            count[i, j], err[i, j], choice[i, j] = best[0], -best[1], best[2]
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        c = choice[i, j]
        if c == 2:
            pairs.append((gt[i], pred[j], abs(gt[i] - pred[j])))
            i, j = i + 1, j + 1
        elif c == 0:
            i += 1
        else:
            j += 1
    found = len(pairs)
    hit = {p[0] for p in pairs}
    return {"found": found, "total": n, "recall": found / n if n else None,
            "mean_error_s": float(np.mean([p[2] for p in pairs])) if pairs else None,
            "missed_s": [g for g in gt if g not in hit],
            "matches": [{"label_boundary_s": a, "candidate_s": b, "error_s": round(e, 4)}
                        for a, b, e in pairs]}
