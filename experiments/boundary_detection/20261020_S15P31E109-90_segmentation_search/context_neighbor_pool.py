"""Fixed nearest-example distance aggregation; no fitted weights or new encoder."""
import numpy as np


def nearest_k_squared(query,examples,k=7):
    assert k>=1 and len(examples)>0
    k=min(k,len(examples))
    found=[]
    norm=np.einsum('ij,ij->i',examples,examples)
    for lo in range(0,len(query),128):
        q=query[lo:lo+128]
        d=np.einsum('ij,ij->i',q,q)[:,None]+norm[None,:]-2*q@examples.T
        values=np.partition(d,k-1,axis=1)[:,:k]
        found.append(np.maximum(0,np.sort(values,axis=1)))
    return np.concatenate(found)


def mean_nearest(distances,k):
    assert k>=1 and distances.ndim==2 and distances.shape[1]>0
    k=min(k,distances.shape[1])
    # Sorting the retained subset makes summation deterministic across reference
    # order; k=1 equals the original minimum-distance comparison exactly.
    chosen=np.partition(distances,k-1,axis=1)[:,:k]
    return np.sort(chosen,axis=1).mean(axis=1)


def pooled_ratio(pairs,k):
    assert pairs
    p=mean_nearest(np.concatenate([p for p,n in pairs],axis=1),k)
    n=mean_nearest(np.concatenate([n for p,n in pairs],axis=1),k)
    return n/np.maximum(p+n,1e-9)
