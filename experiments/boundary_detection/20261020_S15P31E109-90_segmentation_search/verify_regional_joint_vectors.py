"""Reconstruct all regional joint vectors independently of concatenation helper."""
import math
import numpy as np


def verify_vectors(models):
    maximum = 0.
    count = 0
    for vid in models.times:
        for window in [2, 4]:
            activity = models.data[vid, 'legacy4', window]
            for name, source in models.sources.items():
                content = models.data[vid, source, window]
                expected = np.empty((len(activity), 136), np.float64)
                for channel in range(68):
                    expected[:, channel] = math.sqrt(.25)*activity[:, channel]
                    expected[:, channel+68] = math.sqrt(.75)*content[:, channel]
                error = float(np.max(abs(expected-models.data[vid, name, window])))
                assert error <= 1e-12
                maximum = max(maximum, error)
                count += 1
    assert count == 256
    return dict(status='passed', joint_arrays_reconstructed=count, maximum_transform_error=maximum,
        scope='All four136-dimensional joint blocks per video/window independently reconstructed. Source68-dimensional cache arrays audited separately. Not detector accuracy.')
