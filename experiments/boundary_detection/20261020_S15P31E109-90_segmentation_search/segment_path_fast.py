"""Vectorized uncapped DAG decoder;the scalar/capped decoder stays the oracle."""
import numpy as np


def decode_uncapped(edges,utilities,energy,weight,spacing=0.):
    edges=np.asarray(edges,float);u=np.asarray(utilities,float);cost=np.asarray(energy,float);n=len(edges)
    assert edges.ndim==1 and n>=2 and np.all(np.diff(edges)>0) and u.shape==(n-2,) and np.isfinite(u).all()
    assert cost.shape==(n,n) and np.isfinite(cost[np.triu_indices(n,1)]).all() and np.all(cost[np.triu_indices(n,1)]>=0)
    assert np.isfinite(weight) and weight>=0 and np.isfinite(spacing) and spacing>=0
    best=np.full(n,-np.inf);best[0]=0.;paths=[None]*n;paths[0]=()
    for j in range(1,n):
        final=j==n-1;ids=np.arange(j)
        if not final:ids=ids[(ids==0)|(edges[j]-edges[ids]>=spacing-1e-9)]
        reward=0. if final else float(u[j-1]);values=best[ids]+reward-weight*cost[ids,j];value=float(np.max(values))
        tied=ids[values==value];i=min(tied.tolist(),key=lambda i:(len(paths[i]),paths[i]))
        best[j]=value;paths[j]=paths[i] if final else paths[i]+(j,)
    path=paths[-1]
    return dict(times=edges[list(path)].copy(),edge_indices=list(path),objective=float(best[-1]))
