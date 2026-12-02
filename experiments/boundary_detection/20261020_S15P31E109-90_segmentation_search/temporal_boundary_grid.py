"""Fixed W57 exact-event/augmented-event temporal score fusion grid."""
import itertools
from collections import Counter
from search import config_id


def condition(spec):
    if spec['family']=='temporal_boundary':return '/'.join(spec[k] for k in ['view','positive_mode','negative_mode'])
    return spec['family']


def configurations(cfg):
    assert cfg['views']==['positioned','sorted','global_projected']
    assert cfg['half_widths_s']==[1,2,4] and cfg['positive_modes']==['exact','augmented']
    assert cfg['negative_modes']==['uniform','proposals'] and cfg['new_policy_cap'] is None
    result={}
    def add(spec):
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    for o in cfg['base_objectives']:add(dict(family='frozen_joint75',base_objective=o))
    for o,f,s in itertools.product(cfg['base_objectives'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='regrid_joint75',base_objective=o,score_floor=f,spacing_s=s,cap_per_min=None))
    choices=[(None,1.)]+list(itertools.product(cfg['base_objectives'],cfg['cue_weights']))
    for v,w,p,n,(o,a),f,s in itertools.product(cfg['views'],cfg['half_widths_s'],cfg['positive_modes'],cfg['negative_modes'],choices,cfg['floors'],cfg['spacing_s']):
        add(dict(family='temporal_boundary',view=v,half_width_s=w,positive_mode=p,negative_mode=n,
                 base_objective=o,cue_weight=a,score_floor=f,spacing_s=s,cap_per_min=None))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==2288
    assert counts.pop('frozen_joint75')==2 and counts.pop('regrid_joint75')==18
    assert len(counts)==12 and set(counts.values())=={189}
    return result
