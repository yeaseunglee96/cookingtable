"""Unfitted center-anchored banded squared-cost DTW for local time profiles."""
import numpy as np


def profile_sequences(values):
    """Keep joint activity/content blocks aligned at their original17 time lags."""
    x = np.asarray(values, dtype=np.float64)
    assert x.ndim == 2 and x.shape[1] in [68, 136] and np.isfinite(x).all()
    if x.shape[1] == 68:
        return x.reshape(len(x), 17, 4)
    return np.concatenate([x[:, :68].reshape(len(x), 17, 4),
                           x[:, 68:].reshape(len(x), 17, 4)], axis=-1)


def squared_cells(a, b):
    return np.sum((a[:, None, :]-b[None, :, :])**2, axis=-1)


def half_distances(query, examples, band):
    length = query.shape[1]
    previous = np.full((length+1, len(query), len(examples)), np.inf)
    previous[0] = 0.
    for i in range(1, length+1):
        current = np.full_like(previous, np.inf)
        for j in range(max(1, i-band), min(length, i+band)+1):
            cost = squared_cells(query[:, i-1], examples[:, j-1])
            current[j] = cost + np.minimum(previous[j-1], np.minimum(previous[j], current[j-1]))
        previous = current
    return previous[length]


def anchored_distances(query, examples, band=1, block_size=64):
    """Paths start/end at endpoints and visit the exact middle lag pair.

    Sum squared channel costs;the shared middle is counted once. No path-length
    normalization,learned parameters or crossing of the boundary center.
    """
    q = np.asarray(query, dtype=np.float64)
    r = np.asarray(examples, dtype=np.float64)
    assert q.ndim == r.ndim == 3 and q.shape[1:] == r.shape[1:]
    assert len(q) and len(r) and q.shape[1] >= 3 and q.shape[1] % 2 == 1 and q.shape[2] > 0
    assert np.isfinite(q).all() and np.isfinite(r).all()
    assert isinstance(band, int) and not isinstance(band, bool) and 0 <= band <= q.shape[1]//2
    assert isinstance(block_size, int) and not isinstance(block_size, bool) and block_size > 0
    center = q.shape[1]//2
    result = np.empty((len(q), len(r)), np.float64)
    for lo in range(0, len(q), block_size):
        values = q[lo:lo+block_size]
        left = half_distances(values[:, :center+1], r[:, :center+1], band)
        right = half_distances(values[:, center:], r[:, center:], band)
        distance = left+right-squared_cells(values[:, center], r[:, center])
        # Subtraction can produce tiny negative roundoff for identical profiles.
        assert np.min(distance) >= -1e-10
        result[lo:lo+len(values)] = np.maximum(distance, 0.)
    assert np.isfinite(result).all()
    return result
