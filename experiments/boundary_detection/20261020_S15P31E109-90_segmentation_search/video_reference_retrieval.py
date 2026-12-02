"""Unfitted whole-video visual retrieval inside already excluded reference pools."""
from collections import defaultdict
import numpy as np


METHODS = {
    'clip3': ({'clip': 1.}, 3),
    'dino3': ({'dino_mean': 1.}, 3),
    'mix1': ({'clip': .5, 'dino_mean': .5}, 1),
    'mix3': ({'clip': .5, 'dino_mean': .5}, 3),
    'mix7': ({'clip': .5, 'dino_mean': .5}, 7),
}


def unit_vector(vector):
    x = np.asarray(vector, dtype=np.float64)
    assert x.ndim == 1 and len(x) > 0 and np.isfinite(x).all()
    norm = np.linalg.norm(x)
    assert norm > 1e-12, 'No arbitrary fallback for a zero signature'
    return x/norm


def video_signature(frames):
    """Equal-frame mean of unit embeddings,normalized once more for cosine."""
    x = np.asarray(frames, dtype=np.float64)
    assert x.ndim == 2 and min(x.shape) > 0 and np.isfinite(x).all()
    norms = np.linalg.norm(x, axis=1)
    assert np.all(norms > 1e-12)
    return unit_vector((x/norms[:, None]).mean(axis=0))


def rank_groups(query, reference_ids, groups, signatures, weights):
    """Cosine to equal-video group centroids;ties use source-group string."""
    assert reference_ids and len(set(reference_ids)) == len(reference_ids)
    assert query not in reference_ids
    assert all(groups[ref] != groups[query] for ref in reference_ids)
    assert weights and set(weights) <= set(signatures)
    assert all(weight > 0 for weight in weights.values())
    assert abs(sum(weights.values())-1) <= 1e-12
    bygroup = defaultdict(list)
    for ref in reference_ids:
        bygroup[groups[ref]].append(ref)
    rows = []
    for group in sorted(bygroup):
        refs = sorted(bygroup[group])
        similarity = 0.
        for name, weight in weights.items():
            q = unit_vector(signatures[name][query])
            centroid = unit_vector(np.mean([unit_vector(signatures[name][r]) for r in refs], axis=0))
            similarity += weight*float(q @ centroid)
        assert -1-1e-12 <= similarity <= 1+1e-12
        rows.append(dict(source_group=group, reference_videos=refs, similarity=similarity))
    return sorted(rows, key=lambda row: (-row['similarity'], row['source_group']))


def choose_references(query, reference_ids, groups, signatures, method):
    weights, k = METHODS[method]
    ranking = rank_groups(query, reference_ids, groups, signatures, weights)
    chosen = ranking[:k]
    refs = [ref for row in chosen for ref in row['reference_videos']]
    return dict(method=method, query_video=query, requested_groups=k,
                available_groups=len(ranking), selected_groups=[r['source_group'] for r in chosen],
                reference_videos=refs, ranking=ranking,
                fewer_groups_than_requested=len(ranking) < k)
