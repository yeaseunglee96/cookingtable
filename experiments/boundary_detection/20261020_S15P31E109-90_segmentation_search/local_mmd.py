"""Sliding biased MMD squared on frozen descriptors, without hypothesis claims.

Source: Gretton et al., JMLR 2012, equation 5 (squared).
https://www.jmlr.org/papers/v13/gretton12a.html
Correlated video frames are not IID samples; this is a change score, not a
calibrated two-sample test or a reproduction of the paper's experiments.
"""
import numpy as np


def kernel_matrix(x,kernel='linear',scale=1):
    x=np.asarray(x,dtype=np.float64)
    assert x.ndim==2 and len(x)>0 and np.isfinite(x).all()
    gram=x@x.T
    if kernel=='linear':return gram,None
    assert kernel=='rbf' and np.isfinite(scale) and scale>0
    norm=np.einsum('ij,ij->i',x,x)
    d2=np.maximum(0,norm[:,None]+norm[None,:]-2*gram)
    # Deterministic, label-free within-video scale; no GT statistics.
    indices=np.unique(np.linspace(0,len(x)-1,min(64,len(x))).astype(int))
    sample=d2[np.ix_(indices,indices)]
    sample=sample[np.triu_indices(len(indices),1)]
    positive=sample[sample>1e-12]
    denominator=max(float(np.median(positive)) if len(positive) else 1.,1e-12)*scale
    return np.exp(-d2/denominator),denominator


def sliding_mmd_squared(gram,window):
    gram=np.asarray(gram,dtype=np.float64)
    assert gram.ndim==2 and gram.shape[0]==gram.shape[1]
    assert window>=1
    n=len(gram);score=np.zeros(n,dtype=np.float64)
    if n<2*window:return score
    total=np.pad(gram.cumsum(axis=0).cumsum(axis=1),((1,0),(1,0)))
    c=np.arange(window,n-window+1)
    def rect(a,b,d,e):return total[b,e]-total[a,e]-total[b,d]+total[a,d]
    left=rect(c-window,c,c-window,c)
    right=rect(c,c+window,c,c+window)
    cross=rect(c-window,c,c,c+window)
    score[c]=np.maximum(0,(left+right-2*cross)/(window**2))
    # Cancellation at a truly constant window must not create spurious peaks.
    score[score<1e-12]=0
    return score
