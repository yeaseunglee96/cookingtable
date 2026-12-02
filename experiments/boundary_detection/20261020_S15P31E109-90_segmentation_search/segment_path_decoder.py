"""Exact whole-video interval-energy path with optional cut count/spacing bounds."""
import numpy as np


def better(candidate,current):
    if current is None:return True
    a,p=candidate;b,q=current
    return a>b or (a==b and (len(p),p)<(len(q),q))


def decode(edges,utilities,energy,weight,spacing=0.,limit=None):
    edges=np.asarray(edges,float);utility=np.asarray(utilities,float);cost=np.asarray(energy,float);n=len(edges)
    assert edges.ndim==1 and n>=2 and np.all(np.diff(edges)>0) and utility.shape==(n-2,) and np.isfinite(utility).all()
    assert cost.shape==(n,n) and np.isfinite(cost[np.triu_indices(n,1)]).all() and np.all(cost[np.triu_indices(n,1)]>=0)
    assert np.isfinite(weight) and weight>=0 and np.isfinite(spacing) and spacing>=0
    assert limit is None or (isinstance(limit,int) and limit>=0)
    # Per-node states retain only the dominating path for each count when capped.
    states=[{} for _ in range(n)];states[0][0]=(0.,())
    for j in range(1,n):
        final=j==n-1;reward=0. if final else float(utility[j-1])
        for i in range(j):
            if i>0 and not final and edges[j]-edges[i]<spacing-1e-9:continue
            for count,(value,path) in states[i].items():
                total=count+(not final)
                if limit is not None and total>limit:continue
                candidate=(value+reward-weight*cost[i,j],path if final else path+(j,))
                key=int(total) if limit is not None else 0
                if better(candidate,states[j].get(key)):states[j][key]=candidate
    assert states[-1]
    winner=None
    for value in states[-1].values():
        if better(value,winner):winner=value
    value,path=winner
    return dict(times=edges[list(path)].copy(),edge_indices=list(path),objective=float(value))
