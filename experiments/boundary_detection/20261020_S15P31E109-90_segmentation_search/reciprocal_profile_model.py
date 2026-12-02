"""Frozen controls and reverse-supported scoring on original reference pools."""
from collections import Counter
import itertools
import json
import numpy as np
from search import HERE, ROOT, sha, config_id
from query_score_archive import QueryScoreArchive
from border_change_model import FrozenJointControls
from joint_profile_model import JointProfiles
from reciprocal_profile_scores import reverse_supported_scores


def condition(spec):
    return spec['method'] if spec['family']=='reciprocal_profile' else spec['family']


def configurations(cfg):
    result={}
    def add(s):
        key=config_id(s);assert key not in result;result[key]=s
    for objective in cfg['base_objectives']:add(dict(family='frozen_joint75',base_objective=objective))
    grid=list(itertools.product(cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']))
    for objective,(floor,spacing,cap) in itertools.product(cfg['base_objectives'],grid):
        add(dict(family='regrid_joint75',base_objective=objective,score_floor=floor,spacing_s=spacing,cap_per_min=cap))
    mixtures=list(itertools.product(cfg['base_objectives'],cfg['profile_weights']))+[(None,1.)]
    for method,window,mode,(objective,weight),(floor,spacing,cap) in itertools.product(cfg['methods'],cfg['profile_windows_s'],cfg['negative_modes'],mixtures,grid):
        add(dict(family='reciprocal_profile',method=method,profile_window_s=window,negative_mode=mode,
            base_objective=objective,profile_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=cap))
    counts=Counter(condition(s) for s in result.values())
    assert len(result)==cfg['expected_configurations']==2738
    assert counts['frozen_joint75']==2 and counts['regrid_joint75']==48
    assert all(counts[m]==672 for m in cfg['methods'])
    return result


class ReciprocalProfiles(FrozenJointControls):
    def __init__(self,archive,cfg):
        super().__init__(archive,cfg)
        pilot_path=HERE/'diagnostics'/cfg['reciprocal_pilot']/'receipt.json';pilot=json.loads(pilot_path.read_text(encoding='utf-8'))
        assert pilot['status']=='passed' and not pilot['completed_detector_benchmark']
        assert pilot['control_native_curves_checked']==16 and pilot['reverse_score_samples_checked']==144
        assert all(sha(HERE/n)==h for n,h in pilot['source_hashes'].items())
        assert all(sha(pilot_path.parent/n)==h for n,h in pilot['outputs'].items())
        historical=json.loads((HERE/'config_joint_profiles.json').read_text(encoding='utf-8'))
        self.features=JointProfiles(archive,historical);assert self.features.receipt==pilot['source_feature_inputs']
        assert self.old.receipt==pilot['frozen_curve_inputs']
        groups={r['id']:r['source_group'] for r in archive.protocol['inputs']};folds=archive.protocol['fold_by_video']
        for (fold,vid),refs in self.features.references.items():
            assert refs and all(folds[r]!=fold and groups[r]!=groups[vid] and r!=vid for r in refs)
        self.native={};self.maximum_one_way_error=0.
        self.receipt=dict(**self.receipt,reciprocal_pilot_sha256=sha(pilot_path),
            source_features=self.features.receipt,historical_config_sha256=sha(HERE/'config_joint_profiles.json'),
            scope='Fixed joint75 vectors,banks and all128reference exclusions. Reverse support computed from whole unlabeled query. One-way exact W42 curve replay after independent numeric agreement. No query GT/counts,new model/head or paid calls.')

    def query(self,fold,vid,window,mode):
        key=fold,vid,window,mode
        if key not in self.native:
            refs=self.features.references[fold,vid];positive=[];negative=[]
            for ref in refs:
                bank=self.features.banks[fold,ref,window,mode];vectors=self.features.data[ref,'joint75',window]
                positive.append(vectors[bank['positive_indices']]);negative.append(vectors[bank['background_indices']])
            query=self.features.data[vid,'joint75',window]
            scores=reverse_supported_scores(query,np.concatenate(positive),np.concatenate(negative))
            old=self.old.query(fold,vid,'joint75',window,mode)
            error=float(np.max(abs(scores['one_way']['scores']-old['native'])))
            assert error<=2e-9;self.maximum_one_way_error=max(error,self.maximum_one_way_error)
            times=self.features.times[vid];anchors=self.archive.anchors[fold,vid]
            for method,values in scores.items():
                if method=='one_way':
                    values['scores']=old['native'].copy();values['candidate']=old['candidate'].copy()
                else:values['candidate']=np.interp(anchors,times,values['scores'])
            self.native[key]=dict(times=times,methods=scores,one_way_error=error,
                positive_examples=sum(len(x) for x in positive),negative_examples=sum(len(x) for x in negative))
        return self.native[key]

    def score(self,fold,vid,spec):
        if spec['family'] in ['frozen_joint75','regrid_joint75']:return super().score(fold,vid,spec)
        cue=self.query(fold,vid,spec['profile_window_s'],spec['negative_mode'])['methods'][spec['method']]['candidate']
        if spec['base_objective'] is None:assert spec['profile_weight']==1;return cue.copy()
        base=self.old.score(fold,vid,self.frozen[fold,spec['base_objective']]);w=spec['profile_weight']
        return (1-w)*base+w*cue

    def feature_inputs_unchanged(self):
        return all(sha(ROOT/r['source'])==r['sha256'] for key in ['records','legacy_records'] for r in self.features.receipt[key].values())
