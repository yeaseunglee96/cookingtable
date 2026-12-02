"""Time-weighted local score contrast; no labels, inferred counts or fitted head."""
import numpy as np


def local_score_prominence(times, scores, duration_s, radius_s, minimum_scale=.025):
    times = np.asarray(times, dtype=np.float64)
    scores = np.asarray(scores, dtype=np.float64)
    assert times.ndim == scores.ndim == 1 and len(times) == len(scores) > 0
    assert np.isfinite(times).all() and np.isfinite(scores).all()
    assert np.isfinite(duration_s) and duration_s > 0
    assert np.all(np.diff(times) > 0) and times[0] > 0 and times[-1] < duration_s
    assert np.all((scores >= 0) & (scores <= 1))
    assert np.isfinite(radius_s) and radius_s > 0
    assert np.isfinite(minimum_scale) and minimum_scale > 0
    # Zero-order score hold, not new frame observations. The first value also
    # covers [0,times[0]); the last is held through the observed video end.
    left = np.r_[0., times[1:]]
    right = np.r_[times[1:], duration_s]
    order = np.argsort(scores, kind='stable')
    baseline = np.empty_like(scores)
    deviation = np.empty_like(scores)
    for i, center in enumerate(times):
        lo, hi = max(0., center-radius_s), min(duration_s, center+radius_s)
        weights = np.maximum(0., np.minimum(right, hi)-np.maximum(left, lo))
        total = float(weights.sum())
        assert total > 0 and np.isfinite(total)
        # Lower weighted median at half-mass ties; rounding band only protects
        # summation-order roundoff, and scales with time mass, not score units.
        cdf = np.cumsum(weights[order])
        threshold = total*(.5-32*np.finfo(np.float64).eps)
        j = int(np.searchsorted(cdf, threshold, side='left'))
        baseline[i] = scores[order[j]]
        deviation[i] = np.dot(weights, np.abs(scores-baseline[i]))/total
    scale = np.maximum(deviation, minimum_scale)
    delta = scores-baseline
    transformed = .5+.5*delta/(np.abs(delta)+scale)
    assert np.isfinite(transformed).all() and np.all((transformed >= 0) & (transformed <= 1))
    return transformed, baseline, deviation
