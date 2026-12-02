"""Predeclared W55 whole-video energy families and uncapped selector grid."""
import itertools
from collections import Counter
from search import config_id


def condition(spec):
    return spec['energy_family'] if spec['family']=='segment_path' else spec['family']


def configurations(cfg):
    assert cfg['new_policy_cap'] is None
    assert cfg['energy_families']==['query_whole','query_halves','reference_whole_a0','reference_whole_a025','reference_whole_a1','reference_halves_a0','reference_halves_a025','reference_halves_a1']
    result={}
    def add(spec):
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    for objective in cfg['base_objectives']:add(dict(family='frozen_joint75',base_objective=objective))
    for objective,floor,spacing in itertools.product(cfg['base_objectives'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='regrid_joint75',base_objective=objective,score_floor=floor,spacing_s=spacing,cap_per_min=None))
    for family,objective,weight,floor,spacing in itertools.product(cfg['energy_families'],cfg['base_objectives'],cfg['energy_weights'],cfg['floors'],cfg['spacing_s']):
        add(dict(family='segment_path',energy_family=family,base_objective=objective,energy_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=None))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==596 and counts['frozen_joint75']==2 and counts['regrid_joint75']==18
    assert len(counts)==10 and all(counts[f]==72 for f in cfg['energy_families'])
    return result
