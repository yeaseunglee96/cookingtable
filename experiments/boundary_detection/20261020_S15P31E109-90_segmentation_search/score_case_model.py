"""Fixed case retrieval plus original frozen joint75 control mixtures."""
from collections import Counter
import itertools
import numpy as np
from search import config_id
from border_change_model import FrozenJointControls
from score_case_inputs import ScoreCaseInputs


def condition(spec):
    return spec['feature_view']+'/'+spec['aggregation'] if spec['family']=='score_case' else spec['family']


def configurations(cfg):
    result={}
    def add(spec):
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    for objective in cfg['base_objectives']:add(dict(family='frozen_joint75',base_objective=objective))
    grid=list(itertools.product(cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']))
    for objective,(floor,spacing,cap) in itertools.product(cfg['base_objectives'],grid):
        add(dict(family='regrid_joint75',base_objective=objective,score_floor=floor,spacing_s=spacing,cap_per_min=cap))
    mixtures=list(itertools.product(cfg['base_objectives'],cfg['case_weights']))+[(None,1.)]
    for view,aggregation,(objective,weight),(floor,spacing,cap) in itertools.product(cfg['feature_views'],cfg['aggregations'],mixtures,grid):
        add(dict(family='score_case',feature_view=view,aggregation=aggregation,base_objective=objective,case_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=cap))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==1394
    assert counts['frozen_joint75']==2 and counts['regrid_joint75']==48
    assert len(counts)==10 and all(counts[v+'/'+a]==168 for v,a in itertools.product(cfg['feature_views'],cfg['aggregations']))
    return result


class ScoreCases(FrozenJointControls):
    def __init__(self,archive,cfg):
        self.inputs=ScoreCaseInputs(archive,cfg);controls=self.inputs.controls
        for name in ['archive','old','frozen','expected']:setattr(self,name,getattr(controls,name))
        self.receipt=dict(**controls.receipt,case_inputs=self.inputs.receipt)
        self.cues={}

    def query(self,fold,vid,view,aggregation):
        key=fold,vid,view,aggregation
        if key not in self.cues:self.cues[key]=self.inputs.score(fold,vid,view,aggregation)
        return self.cues[key]['scores']

    def score(self,fold,vid,spec):
        if spec['family']!='score_case':return super().score(fold,vid,spec)
        cue=self.query(fold,vid,spec['feature_view'],spec['aggregation'])
        if spec['base_objective'] is None:
            assert spec['case_weight']==1;return cue.copy()
        w=spec['case_weight'];return (1-w)*super().score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))+w*cue
