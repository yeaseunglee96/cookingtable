"""Check directed profile banks,curves,sampled distances,predictions and controls."""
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
from event_profile_model import SavedJointProfiles,rule_for_config
from verify_event_curves import verify_curves
from verify_event_candidates import independent_candidates
from verify_calibrated_selection import optimum


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def check_configuration_grid(configs,cfg):
    fields=['family','base_policy','profile_weight','profile_window_s','negative_mode','score_floor','spacing_s','cap_per_min']
    actual={tuple(s[k] for k in fields)+(rule_for_config(s),) for s in configs.values() if s['family']!='inherited'}
    choices=[('profile_only',None,1.)]+[('hybrid_'+p,p,w) for p,w in itertools.product(['boundary_f1','interval_iou'],cfg['hybrid_profile_weights'])]
    grid={choice+(window,mode,floor,spacing,cap,rule) for choice,window,mode,floor,spacing,cap,rule in itertools.product(choices,cfg['profile_windows_s'],cfg['negative_modes'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min'],cfg['event_candidate_rules'])}
    assert actual==grid and len(actual)==4032 and all(s.get('representation')=='joint75' for s in configs.values() if s['family']!='inherited')
    return len(actual)


def main(run,initial_only=False):
    folder=HERE/'runs'/run;target=folder/('initial_event_input_validation.json' if initial_only else 'profile_membership_validation.json');assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];source=HERE/'runs'/cfg['score_archive_run']
    assert all(sha(source/n)==v for n,v in protocol['archive_source_hashes'].items())
    assert json.loads((source/'publication_validation.json').read_text())['status']=='passed'
    archive=QueryScoreArchive(cfg['score_archive_run']);models=SavedJointProfiles(archive,cfg);assert models.receipt==protocol['content_features'];controls,expected,receipts=load_controls(cfg,archive)
    cached_validation=dict(status='passed',source_run=models.receipt['source_run'],source_hashes=models.receipt['source_hashes'],scope='Exact committed512 native/candidate curves;no new feature or nearest-distance calculations.')
    assert receipts==protocol['control_source_hashes'] and archive.receipt==protocol['score_archive']
    items={i['id']:i for i in protocol['inputs']};assert len(items)==32 and sum(len(i['boundaries']) for i in items.values())==419
    for i in items.values():assert sha(ROOT/i['label'])==i['label_sha256']
    configs=json.loads((folder/'configurations.json').read_text())['configs'];assert len(configs)==4036
    inherited={k:s for k,s in configs.items() if s['family']=='inherited'};assert len(inherited)==4
    assert {(s['source_run'],s['source_objective']) for s in inherited.values()}==set(itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']))
    check_configuration_grid(configs,cfg)
    assert json.loads((folder/'activity_exemplar_banks.json').read_text())==models.bank_records
    for row in models.bank_records:
        vid=row['video_id'];times=models.times[vid];truth=[b['time_s'] for b in items[vid]['boundaries']];window=row['profile_window_s'];mode=row['negative_mode']
        positive=sorted({int(np.argmin(abs(times-t))) for t in truth});positive=[j for j in positive if window<=times[j]<=times[-1]-window]
        uniform=[j for j in range(0,len(times),4) if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
        fallback=False
        if mode=='uniform':negative=uniform
        else:
            candidates=archive.anchors[row['outer_fold'],vid];snapped=sorted({int(np.argmin(abs(times-t))) for t in candidates});negative=[j for j in snapped if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
            if not negative:negative=uniform;fallback=True
        assert row['positive_indices']==positive and row['background_indices']==negative and row['uniform_fallback']==fallback
    references=json.loads((folder/'reference_pools.json').read_text());assert references==json.loads((source/'reference_pools.json').read_text()) and len(references)==128
    for r in references:
        vid=r['query_video'];fold=r['outer_fold'];assert r['reference_videos']
        assert all(protocol['fold_by_video'][v]!=fold and items[v]['source_group']!=items[vid]['source_group'] for v in r['reference_videos'])
    pools=json.loads((folder/'proposal_pools.json').read_text());assert pools==json.loads((source/'proposal_pools.json').read_text())
    assert sum(len(r['union_times_s']) for r in pools if r['is_validation'])==6807
    count=boundary_rows=utility_checked=control_rows=training_rows=0;max_gap=0.;curve_receipt={}
    if not initial_only:
        assert json.loads((folder/'validation.json').read_text())['status']=='passed'
        curves,curve_receipt=verify_curves(folder,protocol,models)
        mainrows=read(folder/'crossfit_per_video_scores.csv');familyrows=read(folder/'family_conditions/crossfit_per_video_scores.csv');eligibility_cache={};pruning_counts={(r['mask_id'],r['video_id']):r for r in read(folder/'candidate_pruning_counts.csv')};assert len(pruning_counts)==21504
        assert len(mainrows)==64 and len(familyrows)==384
        assert {(r['variant'],r['objective'],r['video_id']) for r in familyrows}==set(itertools.product(cfg['event_candidate_rules'],['boundary_f1','interval_iou'],items))
        wanted={(r['config_id'],r['video_id']) for r in mainrows+familyrows};saved={};seen=set();old_metrics={};allmetrics=read(folder/'per_video_scores.csv')
        for source_run in cfg['control_runs']:
            old_metrics[source_run]={(r['objective'],r['video_id']):r for r in read(HERE/'runs'/source_run/'crossfit_per_video_scores.csv')}
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['config_id'],r['video_id'];assert key not in seen;seen.add(key);ident,vid=key;s=configs[ident];fold=protocol['fold_by_video'][vid]
                anchors=archive.anchors[fold,vid];times=r['times_s'];assert times==sorted(set(times)) and set(times)<=set(anchors)
                assert all(0<t<items[vid]['duration_s'] for t in times)
                if s['family']=='inherited':
                    resolved=controls[s['source_run'],fold,s['source_objective']]['configuration']
                    assert times==expected[s['source_run'],s['source_objective'],vid];control_rows+=1
                else:
                    resolved=s;curvekey=fold,vid,s['representation'],s['profile_window_s'],s['negative_mode'];activity=curves[curvekey]
                    if s['base_policy'] is None:score=activity
                    else:
                        base=archive.base[fold,vid,s['base_policy']];weight=s['profile_weight'];score=np.asarray([(1-weight)*b+weight*a for b,a in zip(base,activity)])
                    mask_spec={k:s[k] for k in ['base_policy','profile_weight','profile_window_s','negative_mode','score_floor']};mask_spec['candidate_rule']=rule_for_config(s);mask_id=config_id(mask_spec);maskkey=mask_id,vid
                    if maskkey not in eligibility_cache:
                        keep=independent_candidates(anchors,score,mask_spec['candidate_rule'],s['score_floor']);eligibility_cache[maskkey]=keep
                        recorded=pruning_counts[maskkey];assert int(recorded['eligible_candidates'])==len(keep) and int(recorded['original_candidates'])==len(anchors) and int(recorded['outer_fold'])==fold and recorded['candidate_rule']==mask_spec['candidate_rule']
                    keep=eligibility_cache[maskkey];assert set(times)<=set(anchors[keep])
                    utility=score-s['score_floor'];idx=[int(np.searchsorted(anchors,t)) for t in times];assert all(utility[j]>0 for j in idx)
                    if key in wanted:
                        cap=None if s['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*s['cap_per_min'])
                        optimal=optimum(anchors[keep],utility[keep],s['spacing_s'],cap);gap=abs(optimal-float(utility[idx].sum()));assert gap<=1e-9
                        max_gap=max(max_gap,gap);utility_checked+=1
                assert all(b-a>=resolved['spacing_s']-1e-9 for a,b in zip(times,times[1:]))
                if resolved['cap_per_min'] is not None:assert len(times)<=math.ceil(items[vid]['duration_s']/60*resolved['cap_per_min'])
                if key in wanted:saved[key]=times
                count+=1
        assert set(eligibility_cache)==set(pruning_counts)
        assert seen==set(itertools.product(configs,items)) and count==129152 and control_rows==128 and set(saved)==wanted
        assert utility_checked==sum(configs[ident]['family']!='inherited' for ident,vid in wanted)
        for row in mainrows+familyrows:
            times=saved[row['config_id'],row['video_id']];truth=items[row['video_id']]['boundaries'];graph=nx.Graph()
            for i,b in enumerate(truth):
                for j,t in enumerate(times):
                    if abs(t-b['time_s'])<=1+1e-9:graph.add_edge(('gt',i),('pred',j))
            tp=len(nx.max_weight_matching(graph,maxcardinality=True))
            assert tp==int(float(row['tp'])) and len(times)-tp==int(float(row['fp'])) and len(truth)-tp==int(float(row['fn']));boundary_rows+=1
        fields=['tp','fp','fn','n_pred','n_ref','precision','recall','f1','gt_matched_miou','symmetric_matched_iou','iou_sum','n_gt_segments','n_pred_segments'];metric_count=0
        for row in allmetrics:
            if row['config_id'] not in inherited:continue
            spec=inherited[row['config_id']];old=old_metrics[spec['source_run']][spec['source_objective'],row['video_id']]
            for k in fields:assert math.isclose(float(row[k]),float(old[k]),rel_tol=1e-10,abs_tol=1e-10)
            metric_count+=1
        assert metric_count==128
        for fold in range(4):
            new={(r['objective'],r['config_id']):r for r in read(folder/f'outer_fold_{fold}_selection_scores.csv')}
            old={run:{(r['objective'],r['config_id']):r for r in read((HERE/'runs'/run).parent/f'outer_fold_{fold}_selection_scores.csv')} for run in cfg['control_runs']}
            for ident,spec in inherited.items():
                original_id=controls[spec['source_run'],fold,spec['source_objective']]['config_id']
                for objective in ['boundary_f1','interval_iou']:
                    a=new[objective,ident];b=old[spec['source_run']][objective,original_id]
                    for k in b:
                        if k not in ['objective','config_id']:assert math.isclose(float(a[k]),float(b[k]),rel_tol=1e-10,abs_tol=1e-10),(fold,ident,k)
                    training_rows+=1
        assert training_rows==32
        dump(folder/'inherited_control_validation.json',dict(status='passed',selected_arrays_exact=128,validation_metric_rows_exact=128,outer_training_metric_rows_exact=32,control_source_hashes=receipts,scope='Four frozen prior selected policies only,not prior whole grids.',verifier_sha256=sha(Path(__file__)),paid_calls=0,model_calls=0))
    result=dict(status='passed',initial_only=initial_only,cached_curve_validation=cached_validation,curve_validation=curve_receipt,activity_banks_reconstructed=512,archive_source_hashes=protocol['archive_source_hashes'],validation_candidates=6807,reference_pools_checked=128,predictions_checked=count,family_boundary_rows_checked=384 if not initial_only else 0,total_selected_boundary_rows_checked=boundary_rows,selected_utility_optima_checked=utility_checked,maximum_utility_gap=max_gap,control_arrays_exact=control_rows,control_training_rows_exact=training_rows,verifier_sha256=sha(Path(__file__)),scope='All banks rebuilt,all512 cached curves replayed/interpolated,all21504 held-out eligibility masks/counts rebuilt with scalar plateau/prominence geometry,all129152 output constraints checked and selected restricted utility/NetworkX counts independently verified. No new feature distances or independent final/semantic testing.',model_calls=0,paid_calls=0)
    dump(target,result);print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');parser.add_argument('--initial-only',action='store_true');args=parser.parse_args();main(args.run,args.initial_only)
