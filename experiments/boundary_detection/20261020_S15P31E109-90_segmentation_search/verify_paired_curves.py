"""All native interpolation checks and independently paired reference samples."""
import gzip
import itertools
import json
import numpy as np
from probe_paired_reference_pool import independent_aggregate
from verify_local_curves import direct_ratio


def verify_curves(folder, protocol, models):
    cfg = protocol['config']; seen = set(); lookup = {}; samples = positions = old_exact = 0
    maximum_sample = maximum_interp = 0.; direct_cache = {}
    with gzip.open(folder/'directed_score_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
            assert key not in seen; seen.add(key)
            fold, vid, rep, window, mode = key
            times = models.times[vid]; native = np.asarray(row['native_scores']); candidate = np.asarray(row['candidate_scores'])
            anchors = models.archive.anchors[fold, vid]
            assert len(native) == len(times) and len(candidate) == len(anchors)
            np.testing.assert_allclose(times, np.arange(len(times))/4, atol=1e-12, rtol=0)
            assert np.isfinite(native).all() and np.all((native >= 0) & (native <= 1))
            assert 0 <= row['neutral_frames'] <= len(times)
            expected = []
            for t in anchors:
                x = min(max(t*4, 0), len(native)-1); lo, hi = int(np.floor(x)), int(np.ceil(x))
                expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            error = float(np.max(abs(candidate-expected))); assert error <= 1e-12
            maximum_interp = max(maximum_interp, error); positions += len(anchors); lookup[key] = candidate
            if rep == 'joint75':
                old = models.curves[key]
                np.testing.assert_array_equal(native, old['native']); np.testing.assert_array_equal(candidate, old['candidate'])
                assert row['neutral_frames'] == old['neutral_frames']; old_exact += 1
            if protocol['fold_by_video'][vid] != fold: continue
            sample_key = fold, vid, window, mode
            if sample_key not in direct_cache:
                indices = sorted({window*4, (len(times)-1)//2, len(times)-1-window*4})
                query = models.data[vid, 'joint75', window][indices]
                refs = models.references[fold, vid]; groups = [models.groups[r] for r in refs]
                pairs = []; positives = []; negatives = []
                for ref in refs:
                    bank = models.banks[fold, ref, window, mode]; sides = []
                    for field, pool in [('positive_indices', positives), ('background_indices', negatives)]:
                        values = models.data[ref, 'joint75', window][bank[field]]
                        pool.extend(values)
                        distances = np.sum((query[:, None]-values[None])**2, axis=-1)
                        sides.append(np.sort(distances, axis=1)[:, :3])
                    pairs.append(tuple(sides))
                independent = [independent_aggregate(pairs, refs, groups, j)[0] for j in range(len(indices))]
                direct_cache[sample_key] = dict(indices=indices, paired=independent,
                    control=[direct_ratio(q, positives, negatives) for q in query])
            record = direct_cache[sample_key]
            for j, index in enumerate(record['indices']):
                expected = record['control'][j] if rep == 'joint75' else record['paired'][j][rep]
                error = abs(native[index]-expected); assert error <= 5e-8, (key, index, error)
                maximum_sample = max(maximum_sample, error); samples += 1
    wanted = set(itertools.product(range(4), models.times, cfg['representations'], cfg['profile_windows_s'], cfg['negative_modes']))
    assert seen == wanted and len(seen) == 3072 and old_exact == 512 and samples == 2304
    return lookup, dict(curves_checked=len(seen), candidate_positions_checked=positions, old_joint75_curves_exact=old_exact,
        native_distance_samples_checked=samples, maximum_sample_ratio_error=maximum_sample, maximum_interpolation_error=maximum_interp,
        scope='All4fps native grids/interpolations;3 native samples per heldout query/window/background/variant. Paired scores independently rebuild all per-reference direct distances and scalar locality/group aggregation. Remaining native distances/aggregations not independently recomputed.')
