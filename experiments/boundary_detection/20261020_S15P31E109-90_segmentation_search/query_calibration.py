"""Unsupervised time-grid percentile ranks;never consumes query labels/counts."""
import itertools
import numpy as np
from search import config_id


def time_rank(anchors,scores,method):
    anchors=np.asarray(anchors,float);scores=np.asarray(scores,float)
    assert len(anchors)==len(scores)>0 and np.all(np.diff(anchors)>0)
    assert np.isfinite(scores).all() and method in ['global','local10','local30']
    grid=np.arange(np.ceil(anchors[0]*4),np.floor(anchors[-1]*4)+1)/4
    assert len(grid)>0
    values=np.interp(grid,anchors,scores)
    if method=='global':
        ordered=np.sort(values)
        return (np.searchsorted(ordered,scores,'left')+np.searchsorted(ordered,scores,'right'))/(2*len(values))
    radius={'local10':5.,'local30':15.}[method]
    result=[]
    for t,score in zip(anchors,scores):
        lo=np.searchsorted(grid,t-radius,'left');hi=np.searchsorted(grid,t+radius,'right')
        sample=values[lo:hi];assert len(sample)>0
        result.append((np.count_nonzero(sample<score)+.5*np.count_nonzero(sample==score))/len(sample))
    return np.asarray(result)


def configurations(cfg):
    result={}
    for policy in cfg['inherited_policies']:
        spec=dict(family='inherited',base_policy=policy);result[config_id(spec)]=spec
    choices=[('profile_only',None,1.)]+[('hybrid_'+p,p,.5) for p in cfg['inherited_policies']]
    for (family,policy,weight),window,negative,method,floor,gate,spacing,cap in itertools.product(choices,cfg['profile_windows_s'],cfg['negative_modes'],cfg['calibration_methods'],cfg['floors'],cfg['raw_score_gates'],cfg['spacing_s'],cfg['cap_per_min']):
        spec=dict(family=family,base_policy=policy,profile_weight=weight,profile_window_s=window,negative_mode=negative,calibration=method,score_floor=floor,raw_score_gate=gate,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    assert len(result)==cfg['expected_configurations']==1730
    return result
