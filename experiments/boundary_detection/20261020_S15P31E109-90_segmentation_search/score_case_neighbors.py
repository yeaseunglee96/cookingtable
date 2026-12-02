"""Unfitted pooled or source-group-balanced case distances;not probabilities."""
import numpy as np
from scipy.spatial.distance import cdist


def mean_nearest(values,k):
    k=min(k,values.shape[1]);assert k>=1
    return np.sort(values,axis=1)[:,:k].mean(axis=1)


def class_distances(query,examples,groups,k,balanced):
    q=np.asarray(query,float);e=np.asarray(examples,float);g=np.asarray(groups)
    assert q.ndim==e.ndim==2 and q.shape[1]==e.shape[1] and len(q) and len(e)
    assert np.isfinite(q).all() and np.isfinite(e).all() and g.shape==(len(e),)
    assert isinstance(k,int) and k>=1
    distance=cdist(q,e,metric='sqeuclidean')
    if balanced:
        distance=np.column_stack([distance[:,g==group].min(axis=1) for group in sorted(set(g.tolist()))])
    return mean_nearest(distance,k)


def case_scores(query,positive,negative,positive_groups,negative_groups,k=3,balanced=False):
    dp=class_distances(query,positive,positive_groups,k,balanced)
    dn=class_distances(query,negative,negative_groups,k,balanced)
    total=dp+dn
    score=np.divide(dn,total,out=np.full(len(dp),.5),where=total>1e-12)
    assert np.isfinite(score).all() and np.all((score>=0)&(score<=1))
    return dict(scores=score,positive_distance=dp,negative_distance=dn,neutral=total<=1e-12)
