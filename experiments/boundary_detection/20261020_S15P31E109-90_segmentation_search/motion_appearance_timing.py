"""Explicit cached2fps appearance hold on native4fps nominal targets;no interpolation."""
import numpy as np


def appearance_hold_indices(appearance_times, motion_times):
    appearance = np.asarray(appearance_times, float);motion = np.asarray(motion_times, float)
    assert appearance.ndim == motion.ndim == 1 and len(appearance) >= 2
    assert len(motion)-2*len(appearance) in [-1, 0, 1]
    assert np.array_equal(appearance, np.arange(len(appearance))/2)
    assert np.array_equal(motion, np.arange(len(motion))/4)
    indices = np.searchsorted(appearance, motion, side='right')-1
    assert np.all(indices >= 0)
    assert motion[-1]-appearance[-1] <= .5
    return indices
