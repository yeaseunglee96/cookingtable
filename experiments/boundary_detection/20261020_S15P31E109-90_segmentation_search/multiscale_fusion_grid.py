"""W60 fixed multiscale reductions plus every exact unfused W59 configuration."""
import itertools
import json
from collections import Counter
from search import HERE,config_id
from gated_appearance_grid import configurations as old_configurations,condition as old_condition
from multiscale_score_fusion import RAW_VIEWS,FORMS,OPERATORS


def condition(spec):
    if spec['family']=='multiscale_fusion':return 'fusion/'+'/'.join(spec[k] for k in ['raw_view','form','operator','positive_mode','negative_mode'])
    return old_condition(spec)


def configurations(cfg):
    assert cfg['raw_views']==list(RAW_VIEWS) and cfg['forms']==list(FORMS) and cfg['operators']==list(OPERATORS)
    old_cfg=json.loads((HERE/cfg['source_config']).read_text(encoding='utf-8'));result=old_configurations(old_cfg)
    assert len(result)==cfg['expected_inherited_configurations']==6068
    assert all(cfg[k]==old_cfg[k] for k in ['positive_modes','negative_modes','base_objectives','cue_weights','floors','spacing_s','new_policy_cap'])
    choices=[(None,1.)]+list(itertools.product(cfg['base_objectives'],cfg['cue_weights']))
    for raw,form,operator,pm,nm,(objective,weight),floor,spacing in itertools.product(cfg['raw_views'],cfg['forms'],cfg['operators'],cfg['positive_modes'],cfg['negative_modes'],choices,cfg['floors'],cfg['spacing_s']):
        spec=dict(family='multiscale_fusion',raw_view=raw,form=form,operator=operator,positive_mode=pm,negative_mode=nm,base_objective=objective,cue_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=None)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    counts=Counter(condition(s) for s in result.values());assert len(result)==cfg['expected_configurations']==10604
    assert counts.pop('frozen_joint75')==2 and counts.pop('regrid_joint75')==18
    new=[v for k,v in counts.items() if k.startswith('fusion/')];old=[v for k,v in counts.items() if not k.startswith('fusion/')]
    assert len(new)==72 and set(new)=={63} and sum(new)==cfg['expected_new_configurations']==4536
    assert len(old)==32 and set(old)=={189}
    return result
