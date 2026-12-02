"""Fixed profile exemplars,neutral ambiguous distance ratios and fusion grid."""
import itertools
import numpy as np
from search import config_id
from context_neighbor_pool import mean_nearest


def profile_exemplars(times,boundaries,candidates,window,mode):
    times=np.asarray(times,float);truth=np.asarray(boundaries,float)
    positive=np.unique([int(np.argmin(abs(times-t))) for t in truth])
    positive=positive[(times[positive]>=window)&(times[positive]<=times[-1]-window)]
    uniform=np.arange(0,len(times),4)
    def keep(indices):
        return indices[(times[indices]>=window)&(times[indices]<=times[-1]-window)&(abs(times[indices,None]-truth[None,:]).min(axis=1)>2)]
    uniform=keep(uniform);fallback=False
    if mode=='uniform':negative=uniform
    else:
        assert mode=='proposals'
        negative=keep(np.unique(np.asarray([int(np.argmin(abs(times-t))) for t in candidates],dtype=int)))
        if not len(negative):negative=uniform;fallback=True
    assert len(positive)>0 and len(negative)>0
    return positive,negative,fallback


def profile_ratio(pairs,k=3,epsilon=1e-12):
    positive=mean_nearest(np.concatenate([p for p,n in pairs],axis=1),k)
    negative=mean_nearest(np.concatenate([n for p,n in pairs],axis=1),k)
    total=positive+negative;neutral=total<=epsilon
    score=np.divide(negative,total,out=np.full_like(total,.5),where=~neutral)
    assert np.isfinite(score).all() and np.all((score>=0)&(score<=1))
    return score,int(neutral.sum())


def configurations(cfg):
    result={}
    for policy in cfg['inherited_policies']:
        spec=dict(family='inherited',base_policy=policy);result[config_id(spec)]=spec
    choices=[('profile_only',None,1.)]+[('hybrid_'+policy,policy,weight) for policy,weight in itertools.product(cfg['inherited_policies'],cfg['hybrid_profile_weights'])]
    for (family,policy,weight),window,negative,floor,spacing,cap in itertools.product(choices,cfg['profile_windows_s'],cfg['negative_modes'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']):
        spec=dict(family=family,base_policy=policy,profile_weight=weight,profile_window_s=window,negative_mode=negative,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    assert len(result)==cfg['expected_configurations']==1010
    return result
