"""Label-free area mapping from original-frame motion cells to letterbox DINO tiles."""
import numpy as np


def overlap_matrix(geometry):
    side, left, top, width, height = [geometry[k] for k in
                                     ['side', 'left', 'top', 'resized_width', 'resized_height']]
    assert side > 0 and width > 0 and height > 0
    assert 0 <= left <= side-width and 0 <= top <= side-height
    tile = np.linspace(0, side, 5)
    x = np.linspace(left, left+width, 5);y = np.linspace(top, top+height, 5)
    ox = np.maximum(0, np.minimum(tile[1:, None], x[None, 1:])-np.maximum(tile[:-1, None], x[None, :-1]))
    oy = np.maximum(0, np.minimum(tile[1:, None], y[None, 1:])-np.maximum(tile[:-1, None], y[None, :-1]))
    # Output row: DINO y,x. Input column: original-frame motion y,x.
    return np.einsum('yi,xj->yxij', oy, ox).reshape(16, 16)/(side/4)**2


def gate_projected_tiles(projected, activity, geometry):
    appearance = np.asarray(projected, float);motion = np.asarray(activity, float)
    assert appearance.ndim == 3 and appearance.shape[1] == 16
    assert motion.shape == appearance.shape[:2] and np.isfinite(appearance).all() and np.isfinite(motion).all()
    assert np.all((motion >= 0) & (motion <= 1))
    matrix = overlap_matrix(geometry)
    active = motion@matrix.T;content = matrix.sum(axis=1)
    quiet = content[None, :]-active
    assert np.min(quiet) >= -1e-12
    return dict(active=appearance*active[:, :, None]/4,
                quiet=appearance*np.maximum(quiet, 0)[:, :, None]/4,
                content=appearance*content[None, :, None]/4)
