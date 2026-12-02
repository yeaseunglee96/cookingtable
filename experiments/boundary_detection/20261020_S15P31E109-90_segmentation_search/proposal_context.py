"""Fixed proposal-specific background examples and weighted interval selection."""
import numpy as np


def proposal_background_indices(times,boundaries,candidates,window):
    times=np.asarray(times,float);boundaries=np.asarray(boundaries,float)
    candidates=np.asarray(candidates,float)
    assert len(boundaries)>0
    if not len(candidates):return np.array([],dtype=int)
    indices=np.unique(np.abs(times[:,None]-candidates[None,:]).argmin(axis=0))
    # Check label distance AFTER descriptor-grid snapping, not at the proposal.
    far=np.abs(times[indices,None]-boundaries[None,:]).min(axis=1)>2
    inside=(times[indices]>=window)&(times[indices]<=times[-1]-window)
    return indices[far&inside]


def source_support(anchors,sources,radius=1):
    anchors=np.asarray(anchors,float);votes=np.zeros(len(anchors),float)
    for _,times in sources:
        if len(times):votes+=(np.abs(anchors[:,None]-np.asarray(times)[None,:]).min(axis=1)<=radius+1e-9)
    return votes/max(1,len(sources))


def mix_score(template,hsv,votes,mode):
    template=np.asarray(template,float);hsv=np.asarray(hsv,float);votes=np.asarray(votes,float)
    if mode=='template':return template
    if mode=='with_hsv':return np.sqrt(np.maximum(0,template*hsv))
    if mode=='with_votes':return .75*template+.25*votes
    if mode=='with_both':return .6*template+.2*hsv+.2*votes
    raise ValueError(mode)


def select_weighted_candidates(times,scores,spacing,floor,limit=None):
    times=np.asarray(times,float);scores=np.asarray(scores,float)
    assert len(times)==len(scores) and spacing>0 and np.isfinite(times).all() and np.isfinite(scores).all()
    order=np.argsort(times,kind='stable');times=times[order];utility=scores[order]-floor
    n=len(times)
    if not n:return times
    previous=np.searchsorted(times,times-spacing+1e-9,side='right')
    assert np.all(previous<=np.arange(n))
    chosen=[]
    if limit is None:
        dp=np.zeros(n+1);take=np.zeros(n,bool)
        for i in range(1,n+1):
            yes=utility[i-1]+dp[previous[i-1]]
            take[i-1]=yes>dp[i-1]+1e-12
            dp[i]=max(dp[i-1],yes)
        i=n
        while i:
            if take[i-1]:chosen.append(i-1);i=int(previous[i-1])
            else:i-=1
    else:
        limit=min(n,max(0,int(limit)))
        if not limit:return np.array([],float)
        dp=np.zeros((n+1,limit+1));take=np.zeros((n+1,limit+1),bool)
        for i in range(1,n+1):
            yes=utility[i-1]+dp[previous[i-1],:limit]
            take[i,1:]=yes>dp[i-1,1:]+1e-12
            dp[i,1:]=np.maximum(dp[i-1,1:],yes)
        i=n;k=limit
        while i and k:
            if take[i,k]:chosen.append(i-1);i=int(previous[i-1]);k-=1
            else:i-=1
    return times[list(reversed(chosen))]
