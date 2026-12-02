"""Fixed temporal forms for fully published active/quiet/paired/content caches."""
import numpy as np
from segment_template_energy import FeatureMoments
from motion_temporal_features import descriptor

DIMENSIONS = dict(active=512, quiet=512, paired=1024, content=512)
VIEWS = [kind+'_'+mode for kind in DIMENSIONS for mode in ['contrast', 'profile']]
WINDOWS = [.5, 1, 2]


def view_spec(view):
    assert view in VIEWS
    return tuple(view.rsplit('_', 1))


def load_moments(path, duration):
    with np.load(path) as data:
        assert set(data.files) == {'times', *DIMENSIONS}
        times = data['times'].copy();assert times.dtype == np.float64 and len(times) >= 2 and duration > times[-1]
        np.testing.assert_array_equal(times, np.arange(len(times))/4)
        arrays = {k: data[k].copy() for k in DIMENSIONS}
    assert all(a.dtype == np.float32 and a.shape == (len(times), DIMENSIONS[k]) and np.isfinite(a).all() for k, a in arrays.items())
    np.testing.assert_array_equal(arrays['paired'], np.concatenate([arrays['active'], arrays['quiet']], axis=1))
    assert np.max(abs(arrays['active'].astype(float)+arrays['quiet'].astype(float)-arrays['content'].astype(float))) <= 1e-6
    return {key: FeatureMoments(times, value.astype(float), duration) for key, value in arrays.items()}
