"""Unfitted paired reference evidence with fixed locality/group aggregation."""
import numpy as np


METHODS = ['paired1', 'paired3', 'paired7', 'groupmean', 'groupmedian']


def paired_reference_scores(pairs, reference_ids, source_groups, epsilon=1e-12):
    """Pair positive/background inside each reference before combining ratios.

    This deliberately differs from the historical globally pooled nearest-three
    numerator and denominator. No exemplar deletion,count prediction or fitting.
    """
    assert pairs and len(pairs) == len(reference_ids) == len(source_groups)
    assert len(set(reference_ids)) == len(reference_ids)
    assert all(isinstance(v, str) and v for v in [*reference_ids, *source_groups])
    assert np.isfinite(epsilon) and epsilon > 0
    order = sorted(range(len(pairs)), key=lambda i: reference_ids[i])
    pvalues = []; nvalues = []; groups = []
    length = None
    for i in order:
        p, n = [np.asarray(a, np.float64) for a in pairs[i]]
        assert p.ndim == n.ndim == 2 and len(p) == len(n) and p.shape[1] and n.shape[1] and len(p)
        assert np.isfinite(p).all() and np.isfinite(n).all() and np.min(p) >= 0 and np.min(n) >= 0
        if length is None: length = len(p)
        assert len(p) == length
        pvalues.append(np.sort(p, axis=1)[:, :3].mean(axis=1))
        nvalues.append(np.sort(n, axis=1)[:, :3].mean(axis=1))
        groups.append(source_groups[i])
    positive, negative = np.asarray(pvalues), np.asarray(nvalues)
    total = positive+negative
    assert np.isfinite(total).all()
    neutral = total <= epsilon
    ratios = np.divide(negative, total, out=np.full_like(total, .5), where=~neutral)
    assert np.isfinite(ratios).all()
    # Ties break by canonical full video ID,not input order or score optimism.
    nearest = np.argsort(total, axis=0, kind='stable')
    result = {}
    for k in [1, 3, 7]:
        indices = nearest[:min(k, len(pairs))]
        selected = np.take_along_axis(ratios, indices, axis=0)
        ambiguous = np.take_along_axis(neutral, indices, axis=0).all(axis=0)
        result['paired'+str(k)] = dict(native=selected.mean(axis=0), neutral_frames=int(ambiguous.sum()))
    # Each source group gets equal weight regardless of number of video versions.
    group_ratios = np.asarray([ratios[np.asarray(groups) == group].mean(axis=0) for group in sorted(set(groups))])
    all_neutral = neutral.all(axis=0)
    result['groupmean'] = dict(native=group_ratios.mean(axis=0), neutral_frames=int(all_neutral.sum()))
    result['groupmedian'] = dict(native=np.median(group_ratios, axis=0), neutral_frames=int(all_neutral.sum()))
    assert list(result) == METHODS
    for row in result.values():
        assert row['native'].shape == (length,) and np.isfinite(row['native']).all()
        assert np.all((row['native'] >= 0) & (row['native'] <= 1))
    return result
