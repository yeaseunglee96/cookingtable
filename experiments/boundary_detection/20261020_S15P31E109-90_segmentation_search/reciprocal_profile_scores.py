"""Fixed reverse-neighbor support on frozen descriptors; no fitted weights."""
import numpy as np
from scipy.spatial.distance import cdist


def ratio(positive, negative, supported):
    total = positive+negative
    result = np.divide(negative, total, out=np.full_like(total, .5), where=total > 1e-12)
    return np.where(supported, result, 0.)


def reverse_supported_scores(queries, positives, negatives, reverse_ks=(1, 3, 7), neighbors=3):
    """References must already exclude the query source and outer fold.

    A positive template supports query row i only if its distance to i is within
    its reverse-k-th smallest distance over the entire unlabeled query. All ties
    within1e-12 are retained. Require min(neighbors,n_positive) supported positive
    templates,then average exactly that many nearest distances. Negatives keep
    their original one-way mean-nearest distance. Unsupported scores are zero;
    supported zero/zero distances are neutral .5. Query GT/counts never enter.
    """
    q, p, n = [np.asarray(x, np.float64) for x in [queries, positives, negatives]]
    assert all(x.ndim == 2 and len(x) and np.isfinite(x).all() for x in [q, p, n])
    assert q.shape[1] == p.shape[1] == n.shape[1] and q.shape[1] > 0
    assert isinstance(neighbors, int) and neighbors >= 1
    assert len(set(reverse_ks)) == len(reverse_ks) and len(reverse_ks)
    assert all(isinstance(k, int) and k >= 1 for k in reverse_ks)
    dp = cdist(q, p, metric='sqeuclidean')
    dn = cdist(q, n, metric='sqeuclidean')
    kp, kn = min(neighbors, len(p)), min(neighbors, len(n))
    negative = np.sort(np.partition(dn, kn-1, axis=1)[:, :kn], axis=1).mean(axis=1)
    positive = np.sort(np.partition(dp, kp-1, axis=1)[:, :kp], axis=1).mean(axis=1)
    original = ratio(positive, negative, np.ones(len(q), bool))
    result = dict(one_way=dict(scores=original, positive_distance=positive,
        negative_distance=negative, supported=np.ones(len(q), bool),
        supporting_templates=np.full(len(q), len(p), dtype=int)))
    for k in reverse_ks:
        rank = min(k, len(q))
        cutoff = np.partition(dp, rank-1, axis=0)[rank-1]
        eligible = dp <= cutoff[None, :]+1e-12
        counts = eligible.sum(axis=1);supported = counts >= kp
        selected = np.where(eligible, dp, np.inf)
        distance = np.sort(np.partition(selected, kp-1, axis=1)[:, :kp], axis=1).mean(axis=1)
        # Unsupported distances are unused. Keep saved arrays finite and explicit.
        distance = np.where(supported, distance, 0.)
        score = ratio(distance, negative, supported)
        assert np.isfinite(score).all() and np.all((score >= 0) & (score <= 1))
        assert np.all(score <= original+1e-12)
        result['reverse'+str(k)] = dict(scores=score, positive_distance=distance,
            negative_distance=negative.copy(), supported=supported, supporting_templates=counts,
            reverse_cutoffs=cutoff)
    return result
