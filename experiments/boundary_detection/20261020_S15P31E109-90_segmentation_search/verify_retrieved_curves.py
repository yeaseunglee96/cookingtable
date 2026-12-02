"""All interpolation plus direct distance samples inside each retrieved pool."""
import gzip
import itertools
import json
import numpy as np
from verify_local_curves import direct_ratio


def verify_curves(folder, protocol, models):
    cfg = protocol['config']
    seen = set()
    lookup = {}
    samples = positions = old_exact = 0
    maximum_sample = maximum_interp = 0.
    direct_cache = {}
    with gzip.open(folder/'directed_score_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
            assert key not in seen
            seen.add(key)
            fold, vid, rep, window, mode = key
            times = models.times[vid]
            native = np.asarray(row['native_scores'])
            candidate = np.asarray(row['candidate_scores'])
            anchors = models.archive.anchors[fold, vid]
            assert len(native) == len(times) and len(candidate) == len(anchors)
            np.testing.assert_allclose(times, np.arange(len(times))/4, atol=1e-12, rtol=0)
            assert np.isfinite(native).all() and np.all((native >= 0) & (native <= 1))
            assert 0 <= row['neutral_frames'] <= len(times)
            expected = []
            for t in anchors:
                x = min(max(t*4, 0), len(native)-1)
                lo, hi = int(np.floor(x)), int(np.ceil(x))
                expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            error = float(np.max(abs(candidate-expected)))
            assert error <= 1e-12
            maximum_interp = max(maximum_interp, error)
            positions += len(anchors)
            lookup[key] = candidate
            if rep == 'joint75':
                old = models.curves[key]
                np.testing.assert_array_equal(native, old['native'])
                np.testing.assert_array_equal(candidate, old['candidate'])
                assert row['neutral_frames'] == old['neutral_frames']
                old_exact += 1
            if protocol['fold_by_video'][vid] != fold:
                continue
            sample_key = fold, vid, window, mode
            if sample_key not in direct_cache:
                indices = sorted({window*4, (len(times)-1)//2, len(times)-1-window*4})
                query = models.data[vid, 'joint75', window][indices]
                ref_vectors = {}
                for ref in models.references[fold, vid]:
                    bank = models.banks[fold, ref, window, mode]
                    values = models.data[ref, 'joint75', window]
                    ref_vectors[ref] = (values[bank['positive_indices']], values[bank['background_indices']])
                expected_scores = {}
                for method in cfg['representations']:
                    refs = models.references[fold, vid] if method == 'joint75' else models.retrieval_subsets[fold, vid, method]
                    positives = [v for ref in refs for v in ref_vectors[ref][0]]
                    negatives = [v for ref in refs for v in ref_vectors[ref][1]]
                    expected_scores[method] = [direct_ratio(q, positives, negatives) for q in query]
                direct_cache[sample_key] = dict(indices=indices, expected=expected_scores)
            record = direct_cache[sample_key]
            for j, index in enumerate(record['indices']):
                expected = record['expected'][rep][j]
                error = abs(native[index]-expected)
                assert error <= 5e-8, (key, index, error)
                maximum_sample = max(maximum_sample, error)
                samples += 1
    wanted = set(itertools.product(range(4), models.times, cfg['representations'], cfg['profile_windows_s'], cfg['negative_modes']))
    assert seen == wanted and len(seen) == 3072 and old_exact == 512 and samples == 2304 and positions == 660312
    return lookup, dict(curves_checked=len(seen), candidate_positions_checked=positions,
        old_joint75_curves_exact=old_exact, native_distance_samples_checked=samples,
        maximum_sample_ratio_error=maximum_sample, maximum_interpolation_error=maximum_interp,
        scope='All4fps grids/interpolations;3 native points per heldout query/window/background/variant recompute direct136-dimensional distances,pooled nearest3 and ratio only over that variant selected references. Remaining native distances not independently recomputed.')
