"""Independent full-grid anchored shortest paths and exhaustive curve interpolation."""
import gzip
import itertools
import json
import numpy as np
from verify_local_curves import direct_ratio


def full_grid_distances(query, references, band):
    """A full17x17 graph forbids crossing the center except at the center cell.

    Does not call the production half-path kernel or subtract its shared center.
    """
    n = len(query); center = n//2
    dp = np.full((len(references), n, n), np.inf)
    for i in range(n):
        for j in range(n):
            if abs(i-j) > band or not ((i <= center and j <= center) or (i >= center and j >= center)):
                continue
            cost = np.sum((references[:, j]-query[i])**2, axis=1)
            if i == j == 0:
                dp[:, i, j] = cost
            else:
                previous = []
                for a, b in [(i-1, j), (i, j-1), (i-1, j-1)]:
                    if a < 0 or b < 0:
                        continue
                    # A diagonal edge cannot jump from the pre-center quadrant
                    # to the post-center quadrant around the compulsory center.
                    if (i > center or j > center) and (a < center or b < center):
                        continue
                    previous.append(dp[:, a, b])
                dp[:, i, j] = cost+np.minimum.reduce(previous)
    return dp[:, -1, -1]


def independent_sequence(values):
    # Explicit coordinate extraction avoids production reshape-helper reuse.
    x = np.asarray(values)
    return np.stack([np.column_stack([x[:, lag*4+ch] for ch in range(4)]+
                                    [x[:, 68+lag*4+ch] for ch in range(4)]) for lag in range(17)], axis=1)


def verify_curves(folder, protocol, models):
    cfg = protocol['config']; lookup = {}; seen = set()
    samples = positions = diagonal_points = old_curves = 0
    max_sample = max_interp = max_diag = 0.
    for_stream = folder/'directed_score_curves.jsonl.gz'
    with gzip.open(for_stream, 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
            assert key not in seen; seen.add(key)
            fold, vid, rep, window, mode = key
            stride = 2 if rep in cfg['anchored_profile_bands'] else 1
            times = models.times[vid][::stride]
            np.testing.assert_array_equal(row['native_times_s'], times)
            native = np.asarray(row['native_scores']); candidate = np.asarray(row['candidate_scores'])
            anchors = models.archive.anchors[fold, vid]
            assert len(native) == len(times) and len(candidate) == len(anchors)
            assert np.isfinite(native).all() and np.all((native >= 0) & (native <= 1))
            assert 0 <= row['neutral_frames'] <= len(times)
            # The grid starts at0 and advances uniformly1/fps,including a possible last half-frame.
            np.testing.assert_allclose(times, np.arange(len(times))*stride/4, atol=1e-12, rtol=0)
            expected = []
            for t in anchors:
                x = min(max(t*4/stride, 0), len(native)-1)
                lo, hi = int(np.floor(x)), int(np.ceil(x))
                expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            error = float(np.max(abs(candidate-np.asarray(expected))))
            assert error <= 1e-12
            max_interp = max(max_interp, error); positions += len(anchors); lookup[key] = candidate
            if rep not in cfg['anchored_profile_bands']:
                old = models.curves[key]
                np.testing.assert_array_equal(native, old['native'])
                np.testing.assert_array_equal(candidate, old['candidate'])
                assert row['neutral_frames'] == old['neutral_frames']; old_curves += 1
            if rep == 'diag2':
                old = models.curves[fold, vid, 'joint75', window, mode]['native'][::2]
                error = float(np.max(abs(native-old))); assert error <= 5e-8
                max_diag = max(max_diag, error); diagonal_points += len(native)
            if protocol['fold_by_video'][vid] != fold:
                continue
            positives = []; negatives = []
            for ref in models.references[fold, vid]:
                bank = models.banks[fold, ref, window, mode]
                values = models.data[ref, 'joint75' if rep in cfg['anchored_profile_bands'] else rep, window]
                positives.extend(values[bank['positive_indices']]); negatives.extend(values[bank['background_indices']])
            if rep in cfg['anchored_profile_bands']:
                positive_seq = independent_sequence(positives); negative_seq = independent_sequence(negatives)
                query_seq = independent_sequence(models.data[vid, 'joint75', window][::2])
            for index in sorted({window*4//stride, (len(times)-1)//2, len(times)-1-window*4//stride}):
                if rep not in cfg['anchored_profile_bands']:
                    expected = direct_ratio(models.data[vid, rep, window][index], positives, negatives)
                else:
                    band = cfg['anchored_profile_bands'][rep]
                    p = float(np.mean(np.sort(full_grid_distances(query_seq[index], positive_seq, band))[:3]))
                    n = float(np.mean(np.sort(full_grid_distances(query_seq[index], negative_seq, band))[:3]))
                    expected = .5 if p+n <= 1e-12 else n/(p+n)
                error = abs(expected-native[index]); assert error <= 5e-8, (key, index, error)
                max_sample = max(max_sample, error); samples += 1
    wanted = set(itertools.product(range(4), models.times, cfg['representations'], cfg['profile_windows_s'], cfg['negative_modes']))
    assert seen == wanted and len(seen) == 3072 and samples == 2304 and old_curves == 1536
    return lookup, dict(curves_checked=len(seen), candidate_positions_checked=positions,
        old4fps_curves_exact=old_curves, diagonal2fps_points_checked=diagonal_points,
        maximum_diagonal_vs_archived_error=max_diag, native_distance_samples_checked=samples,
        maximum_sample_ratio_error=max_sample, maximum_interpolation_error=max_interp,
        scope='All native grids/interpolations and all diagonal2fps versus old4fps subsets. Three native samples per held-out query/representation/window/background;new alignment uses an independent full17x17 center-forced graph. Remaining native DTW distances are not independently recomputed.')
