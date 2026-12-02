"""Fixed, signed temporal occupancy motifs. No fitting or label-dependent transform."""
import numpy as np

VIEWS = {'color': [1, 2, 3, 5, 6, 7], 'background': [9, 10, 11],
         'mixed': [1, 2, 3, 5, 6, 7, 9, 10, 11]}


def temporal_motifs(values, fps, half_window_s, view, order='signed'):
    """Four adjacent bin means, centered per channel and norm bounded by one.

    At index i the bins are [i-2h,i-h), [i-h,i), [i,i+h), [i+h,i+2h).
    Their central split is between frames i-1 and i: timestamp (i-.5)/fps.
    Invalid edge descriptors remain zero and must not become scored candidates.
    """
    x = np.asarray(values, np.float64)
    assert x.ndim == 2 and x.shape[1] == 12 and np.isfinite(x).all()
    assert np.all((x >= 0) & (x <= 1))
    assert np.isfinite(fps) and fps > 0
    assert np.isfinite(half_window_s) and half_window_s > 0
    assert view in VIEWS and order in ['signed', 'unordered']
    h = round(fps*half_window_s/2)
    assert h >= 1 and abs(h-fps*half_window_s/2) < 1e-9
    n = len(x); indices = np.arange(n)
    valid = (indices >= 2*h) & (indices+2*h <= n)
    centers = indices[valid]; channels = VIEWS[view]
    prefix = np.vstack([np.zeros((1, len(channels))), np.cumsum(x[:, channels], axis=0)])
    means = np.stack([(prefix[centers+(j-1)*h]-prefix[centers+(j-2)*h])/h
                      for j in range(4)], axis=1)
    centered = means-means.mean(axis=1, keepdims=True)
    if order == 'unordered':
        centered = np.sort(centered, axis=1)
    flat = centered.reshape(len(centers), 4*len(channels))
    floor = .005*np.sqrt(flat.shape[1])
    norms = np.linalg.norm(flat, axis=1)
    flat /= np.maximum(norms[:, None], floor)
    descriptors = np.zeros((n, 4*len(channels)))
    descriptors[valid] = flat
    assert np.isfinite(descriptors).all()
    assert np.all(np.linalg.norm(descriptors, axis=1) <= 1+1e-12)
    return dict(times=(indices-.5)/fps, valid=valid, descriptors=descriptors)


def exemplar_indices(times, valid, boundaries, exclusion_s=2):
    """Reference GT only: nearest complete-context positive; interior negatives at 1Hz."""
    times = np.asarray(times, np.float64); valid = np.asarray(valid, bool)
    truth = np.asarray(boundaries, np.float64)
    assert times.ndim == 1 and valid.shape == times.shape
    assert np.isfinite(times).all() and np.all(np.diff(times) > 0)
    assert truth.ndim == 1 and len(truth) and np.isfinite(truth).all()
    assert exclusion_s > 0
    nearest = np.unique([int(np.argmin(abs(times-t))) for t in truth])
    positive = nearest[valid[nearest]]
    # Native 4fps is part of the fixed protocol, not inferred from query labels.
    assert len(times) < 2 or np.allclose(np.diff(times), .25, atol=1e-12, rtol=0)
    uniform = np.arange(0, len(times), 4)
    negative = uniform[valid[uniform] & (abs(times[uniform, None]-truth).min(axis=1) > exclusion_s)]
    assert len(positive) and len(negative), 'Reference lacks positive or interior examples'
    return positive, negative


def reference_videos(items, folds, fold, query_video):
    """Exclude the outer fold AND all videos from the query source group."""
    by_id = {r['id']: r for r in items}
    assert len(by_id) == len(items) and set(by_id) == set(folds)
    assert query_video in by_id and fold in set(folds.values())
    group = by_id[query_video]['source_group']
    refs = sorted(vid for vid, r in by_id.items()
                  if folds[vid] != fold and r['source_group'] != group)
    assert refs and query_video not in refs
    return refs


def distance_ratio(queries, positive, negative, k=3):
    """Mean k nearest squared distances in each class, pooled across references.

    Identical positive and negative exemplars give a neutral .5. They do not
    become evidence for a transition. Caller separately masks edge contexts.
    """
    from context_neighbor_pool import nearest_k_squared
    q, p, n = [np.asarray(v, np.float64) for v in [queries, positive, negative]]
    assert all(v.ndim == 2 and np.isfinite(v).all() for v in [q, p, n])
    assert q.shape[1] == p.shape[1] == n.shape[1] and len(q) and len(p) and len(n)
    assert isinstance(k, int) and k >= 1
    dp = nearest_k_squared(q, p, k).mean(axis=1)
    dn = nearest_k_squared(q, n, k).mean(axis=1)
    total = dp+dn
    score = np.divide(dn, total, out=np.full(len(q), .5), where=total > 1e-12)
    assert np.isfinite(score).all() and np.all((score >= 0) & (score <= 1))
    return dict(scores=score, positive_distance=dp, negative_distance=dn,
                neutral=total <= 1e-12)
