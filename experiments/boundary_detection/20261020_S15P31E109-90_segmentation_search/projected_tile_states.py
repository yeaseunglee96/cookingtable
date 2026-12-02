"""Untrained fixed projection of frozen tile appearance;no semantic classification."""
import numpy as np


def summarize(tiles,global_values,projection):
    t=np.asarray(tiles,float);g=np.asarray(global_values,float);p=np.asarray(projection,float)
    assert t.ndim==3 and t.shape[1]==16 and g.shape==(len(t),t.shape[2]) and p.ndim==2 and p.shape[0]==t.shape[2]
    assert len(t)>0 and p.shape[1]>0 and all(np.isfinite(x).all() for x in [t,g,p])
    tn=np.linalg.norm(t,axis=2,keepdims=True);gn=np.linalg.norm(g,axis=1,keepdims=True)
    assert np.all(tn>1e-12) and np.all(gn>1e-12)
    projected=(t/tn)@p
    return dict(positioned=projected.reshape(len(t),-1)/4,
        sorted=np.sort(projected,axis=1).reshape(len(t),-1)/4,
        global_projected=(g/gn)@p)
