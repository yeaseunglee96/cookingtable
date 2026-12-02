"""Frozen W58 six-form classical-motion retrieval/fusion grid."""
import itertools
from collections import Counter
from search import config_id
from motion_temporal_features import VIEWS,WINDOWS


def condition(spec):
    if spec['family']=='motion_boundary':return '/'.join(spec[k] for k in ['view','positive_mode','negative_mode'])
    return spec['family']


def configurations(cfg):
    assert cfg['views']==VIEWS and cfg['half_widths_s']==WINDOWS
    assert cfg['positive_modes']==['exact','augmented'] and cfg['negative_modes']==['uniform','proposals']
    assert cfg['base_objectives']==['boundary_f1','interval_iou'] and cfg['cue_weights']==[.25,.5,.75]
    assert cfg['floors']==[.35,.5,.65] and cfg['spacing_s']==[.5,1,2] and cfg['new_policy_cap'] is None
    result={}
    def add(spec):
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    for objective in cfg['base_objectives']:add(dict(family='frozen_joint75',base_objective=objective))
    for objective,floor,spacing in itertools.product(cfg['base_objectives'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='regrid_joint75',base_objective=objective,score_floor=floor,spacing_s=spacing,cap_per_min=None))
    choices=[(None,1.)]+list(itertools.product(cfg['base_objectives'],cfg['cue_weights']))
    for view,width,positive,negative,(objective,weight),floor,spacing in itertools.product(cfg['views'],cfg['half_widths_s'],cfg['positive_modes'],cfg['negative_modes'],choices,cfg['floors'],cfg['spacing_s']):
        add(dict(family='motion_boundary',view=view,half_width_s=width,positive_mode=positive,negative_mode=negative,
            base_objective=objective,cue_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=None))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==4556
    assert counts.pop('frozen_joint75')==2 and counts.pop('regrid_joint75')==18
    assert len(counts)==24 and set(counts.values())=={189}
    return result
