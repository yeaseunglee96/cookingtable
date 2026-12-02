"""Fixed exact/augmented boundary exemplars;one event remains one neighbor."""
import numpy as np


def boundary_bank(boundaries,anchors,duration):
    truth=np.asarray(boundaries,float);anchors=np.asarray(anchors,float)
    assert truth.ndim==anchors.ndim==1 and len(truth)>0
    assert np.isfinite(truth).all() and np.isfinite(anchors).all()
    assert np.all(np.diff(truth)>0) and np.all((truth>0)&(truth<duration))
    assert np.all(np.diff(anchors)>0) and np.all((anchors>0)&(anchors<duration))
    centers=[];events=[];offsets=[];dropped=0
    for event,t in enumerate(truth):
        for offset in [-.5,0.,.5]:
            if 0<=t+offset<=duration:centers.append(t+offset);events.append(event);offsets.append(offset)
            else:dropped+=1
    def background(times):
        times=np.asarray(times,float)
        if not len(times):return times
        return times[np.min(abs(times[:,None]-truth[None,:]),axis=1)>2+1e-9]
    uniform=background(np.arange(1.,duration,2.));proposal=background(anchors)
    fallback=not len(proposal)
    if fallback:proposal=uniform.copy()
    return dict(positive_times=truth,augmented_times=np.asarray(centers),augmented_event_index=np.asarray(events,int),
                augmented_offsets=np.asarray(offsets),dropped_augmented_centers=dropped,
                negatives={'uniform':uniform,'proposals':proposal},proposal_uniform_fallback=fallback)


def event_squared_distances(query,templates,event_index,n_events,block=128):
    """Minimum over jitter samples per canonical event;never three event votes."""
    q=np.asarray(query,float);t=np.asarray(templates,float);ids=np.asarray(event_index,int)
    assert q.ndim==t.ndim==2 and q.shape[1]==t.shape[1] and len(t)>0
    assert np.isfinite(q).all() and np.isfinite(t).all() and ids.shape==(len(t),)
    assert isinstance(n_events,int) and n_events>0 and isinstance(block,int) and block>0
    assert np.all(np.diff(ids)>=0) and np.array_equal(np.unique(ids),np.arange(n_events))
    starts=np.r_[0,np.flatnonzero(np.diff(ids))+1];norms=np.einsum('ij,ij->i',t,t);result=np.empty((len(q),n_events))
    for lo in range(0,len(q),block):
        x=q[lo:lo+block];cost=np.einsum('ij,ij->i',x,x)[:,None]+norms[None,:]-2*x@t.T
        assert cost.min()>=-1e-7
        result[lo:lo+block]=np.minimum.reduceat(np.maximum(cost,0),starts,axis=1)
    return result


def nearest_mean(values,k=3):
    x=np.asarray(values,float);assert x.ndim==2 and x.shape[1]>0 and np.isfinite(x).all() and np.all(x>=0)
    assert isinstance(k,int) and k>0;k=min(k,x.shape[1])
    return np.partition(x,k-1,axis=1)[:,:k].mean(axis=1)
