"""Frozen matched-view W56 grid; no label-derived counts/caps or oracle routing."""
import itertools
from collections import Counter
from search import config_id
from segment_path_grid import condition


def configurations(cfg):
    assert cfg['views']==['positioned','sorted','global_projected']
    assert cfg['interval_kinds']==['query_whole','query_halves','reference_halves_a0','reference_halves_a025']
    assert cfg['new_policy_cap'] is None
    result={}
    def add(spec):
        ident=config_id(spec); assert ident not in result; result[ident]=spec
    for o in cfg['base_objectives']: add(dict(family='frozen_joint75',base_objective=o))
    for o,f,s in itertools.product(cfg['base_objectives'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='regrid_joint75',base_objective=o,score_floor=f,spacing_s=s,cap_per_min=None))
    for v,k,o,w,f,s in itertools.product(cfg['views'],cfg['interval_kinds'],cfg['base_objectives'],cfg['energy_weights'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='segment_path',energy_family=v+'/'+k,base_objective=o,
                 energy_weight=w,score_floor=f,spacing_s=s,cap_per_min=None))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==884
    assert counts.pop('frozen_joint75')==2 and counts.pop('regrid_joint75')==18
    assert len(counts)==12 and set(counts.values())=={72}
    return result
