"""Fixed absolute/rank mixtures and resolved saved-policy controls."""
import gzip
import itertools
import json
import numpy as np
from search import HERE,config_id,sha


def blend(raw,rank,weight):
    assert 0<=weight<=1
    return (1-weight)*np.asarray(raw,float)+weight*np.asarray(rank,float)


def configurations(cfg):
    result={}
    for run,objective in itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']):
        spec=dict(family='inherited',source_run=run,source_objective=objective);result[config_id(spec)]=spec
    for family,window,negative,method,weight,floor,spacing,cap in itertools.product(cfg['families'],cfg['profile_windows_s'],cfg['negative_modes'],cfg['rank_methods'],cfg['rank_blend_weights'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']):
        policy=None if family=='profile_only' else family.removeprefix('hybrid_')
        spec=dict(family=family,base_policy=policy,profile_weight=1. if policy is None else .5,profile_window_s=window,negative_mode=negative,calibration=method,rank_blend_weight=weight,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    assert len(result)==cfg['expected_configurations']==2596
    return result


def load_controls(cfg,archive):
    selected={};expected={};receipts={}
    for run in cfg['control_runs']:
        folder=HERE/'runs'/run;protocol=json.loads((folder/'protocol.json').read_text())
        assert protocol['inputs']==archive.protocol['inputs'] and protocol['fold_by_video']==archive.protocol['fold_by_video']
        assert json.loads((folder.parent/'publication_validation.json').read_text())['status']=='passed'
        rows=json.loads((folder/'selected_by_fold.json').read_text())
        assert len(rows)==8
        for r in rows:selected[run,r['fold'],r['objective']]=r
        wanted={(r['config_id'],i['id']) for r in rows for i in protocol['inputs'] if protocol['fold_by_video'][i['id']]==r['fold']}
        found={}
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['config_id'],r['video_id']
                if key in wanted:assert key not in found;found[key]=r['times_s']
        assert set(found)==wanted
        for i in protocol['inputs']:
            for objective in ['boundary_f1','interval_iou']:
                row=selected[run,protocol['fold_by_video'][i['id']],objective]
                expected[run,objective,i['id']]=found[row['config_id'],i['id']]
        receipts[run]={name:sha(folder/name) for name in ['protocol.json','selected_by_fold.json','predictions.jsonl.gz','crossfit_per_video_scores.csv']}
    assert len(selected)==16 and len(expected)==128
    return selected,expected,receipts


def scores(archive,controls,fold,vid,spec):
    if spec['family']=='inherited':
        resolved=controls[spec['source_run'],fold,spec['source_objective']]['configuration']
        if 'calibration' in resolved:
            key=fold,vid,resolved['family'],resolved['profile_window_s'],resolved['negative_mode']
            raw=archive.raw[key];rank=archive.ranks[key][resolved['calibration']]
            if 'rank_blend_weight' in resolved:return blend(raw,rank,resolved['rank_blend_weight']),resolved
            return np.where(raw>=resolved['raw_score_gate'],rank,0.),resolved
        return archive.score(fold,vid,resolved),resolved
    key=fold,vid,spec['family'],spec['profile_window_s'],spec['negative_mode']
    return blend(archive.raw[key],archive.ranks[key][spec['calibration']],spec['rank_blend_weight']),spec
