"""Independent4fps bank reconstruction,membership and family boundary matching."""
import argparse
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
from search import HERE,ROOT,sha,dump


def verify(run_name,initial_only=False):
    folder=HERE/'runs'/run_name;protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));cfg=protocol['config']
    target=folder/('initial_profile_bank_validation.json' if initial_only else 'profile_membership_validation.json');assert not target.exists()
    items={item['id']:item for item in protocol['inputs']};assert len(items)==32 and sum(len(i['boundaries']) for i in items.values())==419
    configs=json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs'];assert len(configs)==1730
    controls={key:s for key,s in configs.items() if s['family']=='inherited'};assert len(controls)==2
    assert {s['base_policy'] for s in controls.values()}=={'boundary_f1','interval_iou'}
    grid={(s['family'],s['base_policy'],s['profile_weight'],s['profile_window_s'],s['negative_mode'],s['calibration'],s['raw_score_gate'],s['score_floor'],s['spacing_s'],s['cap_per_min']) for s in configs.values() if s['family']!='inherited'}
    choices=[('profile_only',None,1.)]+[('hybrid_'+policy,policy,weight) for policy,weight in itertools.product(cfg['inherited_policies'],cfg['hybrid_profile_weights'])]
    expected={choice+(w,mode,method,gate,floor,spacing,cap) for choice,w,mode,method,gate,floor,spacing,cap in itertools.product(choices,cfg['profile_windows_s'],cfg['negative_modes'],cfg['calibration_methods'],cfg['raw_score_gates'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min'])}
    assert grid==expected and len(grid)==1728
    source=HERE/'runs'/cfg['source_semantic_run'];root=source.parent
    assert sha(source/'protocol.json')==protocol['inherited_semantic']['source_protocol_sha256']
    assert json.loads((folder/'semantic_exemplar_banks.json').read_text())==json.loads((root/'exemplar_banks.json').read_text())
    resolved={(r['fold'],r['objective']):r for r in json.loads((folder/'base_configurations_by_fold.json').read_text())};assert len(resolved)==8
    assert list(resolved.values())==json.loads((source/'selected_by_fold.json').read_text())
    pools=json.loads((folder/'proposal_pools.json').read_text());assert pools==json.loads((root/'proposal_pools.json').read_text())
    by_pool={(r['outer_fold'],r['video_id']):r for r in pools};assert set(by_pool)==set(itertools.product(range(4),items))
    validation_candidates=sum(len(r['union_times_s']) for r in pools if r['is_validation']);assert validation_candidates==6807
    banks=json.loads((folder/'activity_exemplar_banks.json').read_text());by_bank={(r['outer_fold'],r['video_id'],r['profile_window_s'],r['negative_mode']):r for r in banks}
    assert len(banks)==len(by_bank)==512 and set(by_bank)==set(itertools.product(range(4),items,cfg['profile_windows_s'],cfg['negative_modes']))
    for vid,item in items.items():
        assert sha(ROOT/item['label'])==item['label_sha256']
        record=protocol['activity_features']['receipts'][vid];assert sha(ROOT/record['source'])==record['sha256']
        with np.load(ROOT/record['source']) as cache:times=cache['times'].copy()
        assert np.array_equal(times,np.arange(len(times))/4)
        truth=[b['time_s'] for b in item['boundaries']]
        for fold,window,mode in itertools.product(range(4),cfg['profile_windows_s'],cfg['negative_modes']):
            row=by_bank[fold,vid,window,mode]
            positive=sorted({int(np.argmin(abs(times-t))) for t in truth});positive=[j for j in positive if window<=times[j]<=times[-1]-window]
            uniform=[j for j in range(0,len(times),4) if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
            fallback=False
            if mode=='uniform':negative=uniform
            else:
                snapped=sorted({int(np.argmin(abs(times-t))) for t in by_pool[fold,vid]['union_times_s']})
                negative=[j for j in snapped if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
                if not negative:negative=uniform;fallback=True
            assert positive and negative and row['positive_indices']==positive and row['background_indices']==negative and row['uniform_fallback']==fallback and row['grid_fps']==4
    checked=0;conditional=0;ref_checks=0;curve_checks=0
    if not initial_only:
        assert json.loads((folder/'validation.json').read_text())['status']=='passed'
        references=json.loads((folder/'reference_pools.json').read_text());assert len(references)==128
        original=json.loads((root/'reference_pools.json').read_text());assert references==original
        for row in references:
            fold=row['outer_fold'];vid=row['query_video'];assert row['reference_videos']
            assert all(protocol['fold_by_video'][ref]!=fold and items[ref]['source_group']!=items[vid]['source_group'] for ref in row['reference_videos']);ref_checks+=1
        seen=set()
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line);vid=row['video_id'];key=row['config_id'],vid;assert key not in seen;seen.add(key)
                spec=configs[key[0]];fold=protocol['fold_by_video'][vid]
                if spec['family']=='inherited':spec=resolved[fold,spec['base_policy']]['configuration']
                times=row['times_s'];assert times==sorted(set(times)) and set(times)<=set(by_pool[fold,vid]['union_times_s'])
                assert all(np.isfinite(t) and 0<t<items[vid]['duration_s'] for t in times)
                assert all(b-a>=spec['spacing_s']-1e-9 for a,b in zip(times,times[1:]))
                if spec['cap_per_min'] is not None:assert len(times)<=math.ceil(items[vid]['duration_s']/60*spec['cap_per_min'])
                checked+=1
        assert seen==set(itertools.product(configs,items)) and checked==55360
        with (folder/'score_distributions.csv').open(encoding='utf-8-sig',newline='') as stream:curves=list(csv.DictReader(stream))
        curve_keys=set()
        for row in curves:
            key=int(row['outer_fold']),row['query_video'],int(row['profile_window_s']),row['negative_mode'];assert key not in curve_keys;curve_keys.add(key)
            values=[float(row[k]) for k in ['minimum','median','maximum']]
            assert np.isfinite(values).all() and values==sorted(values) and 0<=values[0]<=values[-1]<=1
            assert 0<=int(row['neutral_frames'])<=int(row['frames']) and int(row['proposals'])==len(by_pool[key[0],key[1]]['union_times_s'])
        assert curve_keys==set(itertools.product(range(4),items,cfg['profile_windows_s'],cfg['negative_modes']));curve_checks=len(curves)
        condition=folder/'family_conditions'
        with (condition/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
        lookup={(r['policy'],r['video_id']):r for r in rows};assert len(lookup)==len(rows)==192
        assert set(lookup)=={(family+'/'+objective,vid) for family,objective,vid in itertools.product(['profile_only','hybrid_boundary_f1','hybrid_interval_iou'],['boundary_f1','interval_iou'],items)}
        seen=set()
        with gzip.open(condition/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line);key=row['policy'],row['video_id'];assert key not in seen;seen.add(key);score=lookup[key]
                assert configs[row['config_id']]['family']==score['variant'] and row['config_id']==score['config_id']
                graph=nx.Graph();truth=items[row['video_id']]['boundaries']
                for i,ref in enumerate(truth):
                    for j,t in enumerate(row['times_s']):
                        if abs(t-ref['time_s'])<=1+1e-9:graph.add_edge(('gt',i),('pred',j))
                tp=len(nx.max_weight_matching(graph,maxcardinality=True));assert tp==int(float(score['tp'])) and len(row['times_s'])-tp==int(float(score['fp'])) and len(truth)-tp==int(float(score['fn']))
                conditional+=1
        assert seen==set(lookup)
    result=dict(status='passed',initial_only=initial_only,proposal_pools=128,validation_candidates=6807,activity_banks_checked=512,semantic2fps_banks_unchanged=512,
        predictions_checked=checked,family_boundary_rows_checked=conditional,reference_pools_checked=ref_checks,curve_rows_checked=curve_checks,
        verifier_sha256=sha(Path(__file__)),protocol_sha256=sha(folder/'protocol.json'),model_calls=0,paid_calls=0,
        scope='Independent configuration/bank reconstruction and final membership/family boundary counts. Does not independently recompute distance curves or prove semantic usefulness.')
    dump(target,result);print(json.dumps(result))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_name');parser.add_argument('--initial-only',action='store_true');args=parser.parse_args();verify(args.run_name,args.initial_only)
