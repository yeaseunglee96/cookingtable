"""Fixed label-free descriptor transforms; no fitted weights or encoder forwards."""
import numpy as np
from context_transfer import context
from proposal_context import select_weighted_candidates


def describe(x, window, mode):
    if mode == 'transition':
        return context(x, window, 'transition')
    values = np.asarray(x, dtype=np.float64)
    assert values.ndim == 2 and np.isfinite(values).all()
    if mode == 'unit_difference':
        z = context(values, window, 'difference')
        # An empty left window is not a direction of change.
        z[0] = 0
        norm = np.linalg.norm(z, axis=1, keepdims=True)
        return np.divide(z, norm, out=np.zeros_like(z), where=norm > 1e-6)
    if mode == 'centered_transition':
        # Full-video unlabeled centering is allowed for offline segmentation.
        # Accumulate in float64; do not fit a transform to GT or other videos.
        return context(values-values.mean(axis=0, keepdims=True), window, 'transition')
    raise ValueError(mode)


def select_positive_candidates(times, scores, spacing, floor, limit=None):
    times = np.asarray(times, dtype=float)
    scores = np.asarray(scores, dtype=float)
    assert len(times) == len(scores) and np.isfinite(scores).all()
    keep = scores > floor
    # Removing nonpositive utility cannot create a better nonempty selection.
    # Preserve positive-candidate order and the original DP/tie implementation.
    return select_weighted_candidates(times[keep], scores[keep], spacing, floor, limit)
