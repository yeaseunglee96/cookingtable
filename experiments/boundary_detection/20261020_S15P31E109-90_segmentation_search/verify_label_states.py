"""Audit vocabulary access,RLE paths,selected segmental optima and saved controls."""
import argparse
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
from search import HERE,ROOT,sha,dump,config_id
from query_score_archive import QueryScoreArchive
from archived_blend import load_controls
from label_state_model import LabelStates,configurations,path_key
from verify_state_paths import optimum


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main(run,initial=False):
    folder=HERE/'runs'/run;target=folder/('initial_state_input_validation.json' if initial else 'state_membership_validation.json');assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];archive=QueryScoreArchive(cfg['score_archive_run']);models=LabelStates(cfg,protocol)
    assert models.receipt==protocol['text_state_inputs'] and archive.receipt==protocol['score_archive']
    controls,expected,receipts=load_controls(cfg,archive);assert receipts==protocol['control_source_hashes']
    specs=json.loads((folder/'configurations.json').read_text())['configs'];assert specs==configurations(cfg)
    folds=protocol['fold_by_video'];items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    for item in items.values():assert sha(ROOT/item['label'])==item['label_sha256']
    assert json.loads((folder/'vocabulary_pools.json').read_text())==list(models.pools.values())
    assert len(models.pools)==128 and sum(len(i['boundaries']) for i in items.values())==419
    for (fold,vid),pool in models.pools.items():
        refs=[i for i in items.values() if folds[i['id']]!=fold and i['source_group']!=items[vid]['source_group']]
        assert [i['id'] for i in refs]==pool['reference_videos']
        normalize=lambda text:' '.join(__import__('unicodedata').normalize('NFKC',text).casefold().split())
        assert pool['labels']==sorted({normalize(s['label']) for i in refs for s in i['segments']})
    if initial:
        result=dict(status='passed',initial_only=True,eligible_query_pools_checked=128,image_and_hsv_hash_pairs_checked=32,frozen_control_arrays_available=len(expected),scope='Inputs and allowed vocabularies only;not a completed detector benchmark.',verifier_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0)
        dump(target,result);print(json.dumps(result));return
    assert json.loads((folder/'validation.json').read_text())['status']=='passed'
    assert sha(HERE/'label_state_search.py')==protocol['execution_source_sha256'] and all(sha(HERE/n)==digest for n,digest in protocol['dependencies'].items())
    mainrows=read(folder/'crossfit_per_video_scores.csv');familyrows=read(folder/'family_conditions/crossfit_per_video_scores.csv');assert len(mainrows)==64 and len(familyrows)==128
    selected={(r['config_id'],r['video_id']) for r in mainrows+familyrows};wanted_paths={path_key(folds[vid],vid,specs[ident]) for ident,vid in selected if specs[ident]['family']!='inherited'}
    paths={};count=optima=0;gap_max=0.
    with gzip.open(folder/'decoded_paths.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['vocabulary'],r['calibration'],r['smoothing_s'],r['minimum_s'],r['switch_penalty'];assert key not in paths
            fold,vid=key[:2];n=models.receipt['records'][vid]['samples'];edges=np.asarray(r['edges']);states=np.asarray(r['state_local_ids']);dwell=round(r['minimum_s']*2)
            assert len(states)==len(edges)-1 and edges[0]==0 and edges[-1]==n and np.min(np.diff(edges))>=dwell and all(a!=b for a,b in zip(states,states[1:]))
            k=22 if r['vocabulary']=='generic22' else len(models.pools[fold,vid]['labels']);assert np.all(states>=0) and np.all(states<k)
            if key in wanted_paths:
                emissions=models.emissions(fold,vid,r);full=np.repeat(states,np.diff(edges));value=float(emissions[np.arange(n),full].sum(dtype=np.float64)-r['switch_penalty']*(len(edges)-2))
                assert abs(value-r['objective'])<=1e-9
                gap=abs(value-optimum(emissions,r['switch_penalty'],dwell));assert gap<=1e-6,(key,gap);gap_max=max(gap_max,gap);optima+=1
            paths[key]=r;count+=1
    all_path_specs={path_key(0,'',s)[2:] for s in specs.values() if s['family']!='inherited'}
    assert set(paths)=={(fold,vid)+s for fold,vid,s in itertools.product(range(4),items,all_path_specs)} and count==6144 and optima==len(wanted_paths)
    predictions={};inherited_rows=0;legacy_mapping={}
    for ident,spec in specs.items():
        if spec.get('vocabulary')=='generic22':
            legacy={k:v for k,v in spec.items() if k!='vocabulary'};legacy['family']='clip_text_state_dp';legacy_mapping[ident]=config_id(legacy)
    for key,r in paths.items():
        fold,vid=key[:2];cache_key=path_key(-1 if r['vocabulary']=='generic22' else fold,vid,r);record={k:r[k] for k in ['edges','state_local_ids','objective']}
        if cache_key in models.paths:assert models.paths[cache_key]==record
        else:models.paths[cache_key]=record
    with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id'];assert key not in predictions;ident,vid=key;spec=specs[ident];times=r['times_s']
            assert times==sorted(set(times)) and all(0<t<items[vid]['duration_s'] for t in times)
            if spec['family']=='inherited':assert times==expected[spec['source_run'],spec['source_objective'],vid];inherited_rows+=1
            else:assert times==models.predict(folds[vid],vid,spec).tolist()
            predictions[key]=times
    assert set(predictions)==set(itertools.product(specs,items)) and len(predictions)==3200 and inherited_rows==128
    old=HERE/'runs/20261020_wave14_clip_states_full32';legacy_wanted={(ident,vid) for ident in legacy_mapping.values() for vid in items};legacy_found={}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in legacy_wanted:legacy_found[key]=r['times_s']
    assert len(legacy_found)==1536
    for ident,vid in itertools.product(legacy_mapping,items):assert predictions[ident,vid]==legacy_found[legacy_mapping[ident],vid],(ident,vid,'Historical generic prediction mismatch')
    boundary_rows=0
    for row in mainrows+familyrows:
        times=predictions[row['config_id'],row['video_id']];truth=items[row['video_id']]['boundaries'];graph=nx.Graph()
        for i,b in enumerate(truth):
            for j,t in enumerate(times):
                if abs(t-b['time_s'])<=1+1e-9:graph.add_edge(('gt',i),('pred',j))
        tp=len(nx.max_weight_matching(graph,maxcardinality=True));assert tp==int(row['tp']) and len(times)-tp==int(row['fp']) and len(truth)-tp==int(row['fn']);boundary_rows+=1
    fields=['tp','fp','fn','n_pred','n_ref','precision','recall','f1','gt_matched_miou','symmetric_matched_iou','iou_sum','n_gt_segments','n_pred_segments'];metric_count=training_count=0
    old_metrics={run:{(r['objective'],r['video_id']):r for r in read(HERE/'runs'/run/'crossfit_per_video_scores.csv')} for run in cfg['control_runs']}
    for row in read(folder/'per_video_scores.csv'):
        spec=specs[row['config_id']]
        if spec['family']!='inherited':continue
        before=old_metrics[spec['source_run']][spec['source_objective'],row['video_id']]
        for field in fields:assert math.isclose(float(row[field]),float(before[field]),rel_tol=1e-10,abs_tol=1e-10)
        metric_count+=1
    for fold in range(4):
        new={(r['objective'],r['config_id']):r for r in read(folder/f'outer_fold_{fold}_selection_scores.csv')}
        old_scores={run:{(r['objective'],r['config_id']):r for r in read((HERE/'runs'/run).parent/f'outer_fold_{fold}_selection_scores.csv')} for run in cfg['control_runs']}
        for ident,spec in specs.items():
            if spec['family']!='inherited':continue
            original=controls[spec['source_run'],fold,spec['source_objective']]['config_id']
            for objective in ['boundary_f1','interval_iou']:
                a=new[objective,ident];b=old_scores[spec['source_run']][objective,original]
                for field in b:
                    if field not in ['objective','config_id']:assert math.isclose(float(a[field]),float(b[field]),rel_tol=1e-10,abs_tol=1e-10)
                training_count+=1
    assert metric_count==128 and training_count==32
    dump(folder/'inherited_control_validation.json',dict(status='passed',selected_arrays_exact=128,validation_metric_rows_exact=128,outer_training_metric_rows_exact=32,source_hashes=receipts,model_calls=0,paid_calls=0))
    result=dict(status='passed',predictions_checked=3200,decoded_path_constraints_checked=6144,selected_path_optima_checked=optima,maximum_selected_optimum_gap=gap_max,generic_w14_arrays_exact=1536,old_selected_control_arrays_and_metrics_exact=128,old_training_aggregate_rows_exact=32,eligible_query_pools_checked=128,total_selected_boundary_rows_checked=boundary_rows,family_boundary_rows_checked=128,
                prediction_sha256=sha(folder/'predictions.jsonl.gz'),paths_sha256=sha(folder/'decoded_paths.jsonl.gz'),verifier_sha256=sha(Path(__file__)),scope='All outputs/RLE constraints/vocabulary exclusions;selected state objectives independently optimized by segmental-prefix recurrence;generic1536 arrays/old controls exact. Emission construction shares fixed arithmetic;no semantic or independent final test.',model_calls=0,paid_calls=0)
    dump(target,result);print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');parser.add_argument('--initial-only',action='store_true');args=parser.parse_args();main(args.run,args.initial_only)
