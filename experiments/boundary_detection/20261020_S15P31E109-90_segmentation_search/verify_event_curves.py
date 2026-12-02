"""Exact512 old curves plus independent interpolation;no new feature distances."""
import gzip
import itertools
import json
import numpy as np


def verify_curves(folder, protocol, models):
    seen = set(); lookup = {}; positions = 0; maximum = 0.
    with gzip.open(folder/'directed_score_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
            assert key not in seen; seen.add(key)
            old = models.curves[key]
            np.testing.assert_array_equal(row['native_scores'], old['native'])
            np.testing.assert_array_equal(row['candidate_scores'], old['candidate'])
            assert row['neutral_frames'] == old['neutral_frames']
            native = row['native_scores']; anchors = models.archive.anchors[key[0], key[1]]
            expected = []
            for t in anchors:
                x = min(max(t*4, 0), len(native)-1); lo, hi = int(np.floor(x)), int(np.ceil(x))
                expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            candidate = np.asarray(row['candidate_scores'])
            error = float(np.max(abs(candidate-expected))); assert error <= 1e-12
            maximum = max(maximum, error); positions += len(anchors); lookup[key] = candidate
    cfg = protocol['config']
    wanted = set(itertools.product(range(4), models.times, ['joint75'], cfg['profile_windows_s'], cfg['negative_modes']))
    assert seen == wanted and len(seen) == 512 and positions == 110052
    return lookup, dict(curves_checked=512, source_native_candidate_curves_exact=512,
        candidate_positions_checked=positions, maximum_interpolation_error=maximum,
        new_native_feature_distance_samples=0,
        scope='All native/candidate curves and neutral counts exactly replay committed W42 joint75;all interpolations independently recomputed. No new nearest-distance calculation;historical feature-distance verification remains in original publication.')
