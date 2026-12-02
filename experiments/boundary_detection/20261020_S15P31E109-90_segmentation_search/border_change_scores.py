"""Offline two-window changes in unlabeled border occupancy; no boundary selector."""
import numpy as np

VIEWS = ['color_border', 'background_border', 'mixed_border']
NORMALIZATIONS = ['fixed', 'q95']
SCALE_FLOOR = .005


def change_scores(values, fps, window_s, normalization):
    values = np.asarray(values, np.float64)
    assert values.ndim == 2 and values.shape[1] == 12
    assert np.isfinite(values).all() and np.all((values >= 0) & (values <= 1))
    assert np.isfinite(fps) and fps > 0 and np.isfinite(window_s) and window_s > 0
    assert normalization in NORMALIZATIONS
    width = round(fps*window_s)
    assert width >= 1 and abs(width-fps*window_s) < 1e-9
    n = len(values)
    indices = np.arange(n)
    valid = (indices >= width) & (indices+width <= n)
    middle = indices[valid]
    prefix = np.vstack([np.zeros((1, 12)), np.cumsum(values, axis=0)])
    signed = np.zeros_like(values)
    signed[valid] = (prefix[middle+width]-2*prefix[middle]+prefix[middle-width])/width
    raw = abs(signed)
    scale = np.full(12, SCALE_FLOOR)
    if normalization == 'q95' and len(middle):
        scale = np.maximum(scale, np.quantile(raw[valid], .95, axis=0, method='linear'))
    # Saturation preserves ordering, unlike clipping every value above q95.
    response = raw/(raw+scale)
    warm = response[:, 1:4].mean(axis=1)
    chroma = response[:, 5:8].mean(axis=1)
    background = response[:, 9:12].mean(axis=1)
    color = .5*(warm+chroma)
    scores = dict(color_border=color, background_border=background,
                  mixed_border=.5*(color+background))
    assert all(np.isfinite(v).all() and np.all((v >= 0) & (v <= 1)) for v in scores.values())
    return dict(times=(indices-.5)/fps, valid=valid, signed_differences=signed,
                scale=scale, scores=scores)
