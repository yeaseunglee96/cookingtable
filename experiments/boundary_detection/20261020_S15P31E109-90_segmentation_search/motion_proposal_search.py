"""Benchmark frozen activity-pooled DINO with exact W32 proposal controls."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import gzip
import itertools
import json
import math
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
import scipy
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id
from context_transfer import context,exemplar_indices
from context_neighbor_pool import nearest_k_squared,pooled_ratio
from reference_transfer import eligible_references
from spatial_context_input import attach_spatial
from frozen_proposals import load_pools
from proposal_context import proposal_background_indices,source_support,mix_score,select_weighted_candidates
from relative_context import describe,select_positive_candidates
from motion_tile_input import attach_motion_tiles


def main(run_id,config_name='config_motion_proposals.json'):
    cfg=json.loads((HERE/config_name).read_text(encoding='utf-8'))
    descriptor_modes=cfg.get('descriptor_modes',['transition'])
    assert set(descriptor_modes)<= {'transition','unit_difference','centered_transition'}
    assert len(descriptor_modes)==len(set(descriptor_modes))
    assert cfg.get('selector') in [None,'positive_pruned']
    selector=select_positive_candidates if cfg.get('selector')=='positive_pruned' else select_weighted_candidates
    assert cfg['proposal_source']=='20261020_wave19_late_fusion_all32' and cfg['neighbors']==3 and cfg['descriptor']=='transition'
    fs=HERE/'feature_sets'/cfg['feature_set']
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    assert json.loads((fs/'validation.json').read_text(encoding='utf-8'))['status']=='passed' and len(receipts)==32
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];assert len(items)==32
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    folds=folds_for(items,cfg['seed'],4)
    dependencies=['search.py','context_transfer.py','context_neighbor_pool.py','reference_transfer.py','spatial_context_input.py','frozen_proposals.py','proposal_context.py','adaptive_proposal_fusion.py','relative_context.py','motion_tile_input.py']
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        execution_source_sha256=sha(Path(__file__)),dependencies={p:sha(HERE/p) for p in dependencies},
        config=cfg,config_file=config_name,config_sha256=sha(HERE/config_name),inputs=items,fold_by_video=folds,
        feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},
        reference_status='Personal human-reviewed annotations assumed GT,not consensus',
        reference_policy='All exemplar pools exclude outer validation and query source group,including training selection queries. Proposal-background labels are used only on eligible reference videos. No query GT counts select proposals.',
        scope='Development-exposed32-video cohort,not independent final testing. Label-dependent numerical template condition,not a label-blind detector.',
        python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,model_calls=0,paid_calls=0,new_model_forwards=0)
    dump(out/'protocol.json',protocol);data={};classic={}
    old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    for i in items:
        vid=i['id'];assert sha(ROOT/i['label'])==i['label_sha256']
        r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];data[vid]=dict(np.load(ROOT/r['source']))
        r=old[vid];assert sha(ROOT/r['source'])==r['sha256'];classic[vid]=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full']
        assert len(classic[vid])==len(data[vid]['times'])
    protocol['spatial_features']=attach_spatial(data,items,cfg)
    protocol['activity_pooled_features']=attach_motion_tiles(data,items,cfg)
    proposals,pool_records,pool_receipt=load_pools(items,folds)
    protocol['proposal_inputs']=pool_receipt;dump(out/'protocol.json',protocol);dump(out/'proposal_pools.json',pool_records)
    configs={}
    for encoder,window,negative,mixture,floor,spacing,cap,descriptor_mode in itertools.product(cfg['encoders'],cfg['windows_s'],cfg['negative_modes'],cfg['mixtures'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min'],descriptor_modes):
        s=dict(family='proposal_context_matching',encoder=encoder,window_s=window,negative_mode=negative,mixture=mixture,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        if descriptor_mode!='transition':s['descriptor_mode']=descriptor_mode
        configs[config_id(s)]=s
    assert len(configs)==3456 and descriptor_modes==['transition'] and cfg['encoder_restrictions'];dump(out/'configurations.json',dict(configs=configs))
    descriptors={};positive={};uniform={};negative={};bank_records=[]
    for item,encoder,window,descriptor_mode in itertools.product(items,cfg['encoders'],cfg['windows_s'],descriptor_modes):
        vid=item['id'];descriptors[vid,encoder,window,descriptor_mode]=describe(data[vid][encoder],window,descriptor_mode)
    for item,window in itertools.product(items,cfg['windows_s']):
        vid=item['id'];truth=[b['time_s'] for b in item['boundaries']]
        positive[vid,window],uniform[vid,window]=exemplar_indices(data[vid]['times'],truth,window)
        for fold,mode in itertools.product(range(4),cfg['negative_modes']):
            fallback=False
            if mode=='uniform':n=uniform[vid,window]
            else:
                assert mode=='proposals'
                n=proposal_background_indices(data[vid]['times'],truth,proposals[fold,vid]['anchors'],window)
                if not len(n):n=uniform[vid,window];fallback=True
            negative[fold,vid,window,mode]=n
            bank_records.append(dict(outer_fold=fold,video_id=vid,window_s=window,negative_mode=mode,
                positive_indices=positive[vid,window].tolist(),background_indices=n.tolist(),uniform_fallback=fallback))
    assert len(bank_records)==512;dump(out/'exemplar_banks.json',bank_records)
    positives={};negatives={}
    def pair(q,r,encoder,window,mode,fold,descriptor_mode):
        key=q,r,encoder,window,descriptor_mode
        if key not in positives:positives[key]=nearest_k_squared(descriptors[q,encoder,window,descriptor_mode],descriptors[r,encoder,window,descriptor_mode][positive[r,window]],3)
        nkey=key+(mode,fold if mode=='proposals' else -1)
        if nkey not in negatives:negatives[nkey]=nearest_k_squared(descriptors[q,encoder,window,descriptor_mode],descriptors[r,encoder,window,descriptor_mode][negative[fold,r,window,mode]],3)
        return positives[key],negatives[nkey]
    selected=[];cv=[];validation_rows=[];pools=[];conditional=[];conditional_cv=[];curve_rows=[];unique_evaluations=0
    encoder_selected=[];encoder_cv=[]
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list)
            for item in items:
                vid=item['id'];refs=eligible_references(item,items,folds,fold)
                assert refs and all(folds[r['id']]!=fold and r['source_group']!=item['source_group'] for r in refs)
                pools.append(dict(outer_fold=fold,query_video=vid,reference_videos=[r['id'] for r in refs],query_role='validation' if folds[vid]==fold else 'selection'))
                anchors=proposals[fold,vid]['anchors'];votes=source_support(anchors,proposals[fold,vid]['sources'],cfg['support_radius_s'])
                hsv=np.interp(anchors,data[vid]['times'],base.rank(classic[vid]));curves={}
                for encoder,window,mode,descriptor_mode in itertools.product(cfg['encoders'],cfg['windows_s'],cfg['negative_modes'],descriptor_modes):
                    pairs=[pair(vid,r['id'],encoder,window,mode,fold,descriptor_mode) for r in refs]
                    score=pooled_ratio(pairs,3)
                    at_proposals=np.interp(anchors,data[vid]['times'],score)
                    curve_rows.append(dict(outer_fold=fold,query_video=vid,encoder=encoder,window_s=window,negative_mode=mode,descriptor_mode=descriptor_mode,
                        frame_score_minimum=float(score.min()),frame_score_median=float(np.median(score)),frame_score_maximum=float(score.max()),proposal_count=len(anchors)))
                    for mixture in cfg['mixtures']:curves[encoder,window,mode,mixture,descriptor_mode]=mix_score(at_proposals,hsv,votes,mixture)
                metrics_cache={}
                for ident,s in configs.items():
                    score=curves[s['encoder'],s['window_s'],s['negative_mode'],s['mixture'],s.get('descriptor_mode','transition')]
                    limit=None if s['cap_per_min'] is None else math.ceil(item['duration_s']/60*s['cap_per_min'])
                    pred=selector(anchors,score,s['spacing_s'],s['score_floor'],limit)
                    assert np.all(pred>0) and np.all(pred<item['duration_s']) and set(pred)<=set(anchors)
                    key=tuple(pred)
                    if key not in metrics_cache:metrics_cache[key]=evaluate(pred,item);unique_evaluations+=1
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**metrics_cache[key]);grouped[ident].append(row)
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='proposal_context_query',outer_fold=fold,video_id=vid,references=len(refs),proposals=len(anchors),configs=len(configs),unique_cut_sets=len(metrics_cache))),flush=True)
            selection_rows=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rs in grouped.items():
                    train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video']
                    ranking.append((value,ident));selection_rows.append(dict(objective=objective,config_id=ident,**train))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                cv.extend(dict(objective=objective,**r) for r in held)
                for mode in cfg['negative_modes']:
                    value,ident=max((v,k) for v,k in ranking if configs[k]['negative_mode']==mode)
                    held=[r for r in grouped[ident] if r['fold']==fold];policy=mode+'/'+objective
                    conditional.append(dict(policy=policy,variant=mode,objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                    conditional_cv.extend(dict(policy=policy,variant=mode,objective=objective,**r) for r in held)
                if cfg['encoder_restrictions']:
                    for mode in cfg['encoders']:
                        value,ident=max((v,k) for v,k in ranking if configs[k]['encoder']==mode)
                        held=[r for r in grouped[ident] if r['fold']==fold];policy=mode+'/'+objective
                        encoder_selected.append(dict(policy=policy,variant=mode,objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                        encoder_cv.extend(dict(policy=policy,variant=mode,objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',selection_rows)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'reference_pools.json',pools);table(out/'score_distributions.csv',curve_rows)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    grouped=defaultdict(list)
    for r in validation_rows:grouped[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()]);table(out/'per_video_scores.csv',validation_rows)
    condition=out/'negative_pool_conditions';condition.mkdir();dump(condition/'protocol.json',protocol)
    table(condition/'crossfit_per_video_scores.csv',conditional_cv);dump(condition/'selected_by_fold.json',conditional)
    summary=[dict(policy=policy,**aggregate([r for r in conditional_cv if r['policy']==policy])) for policy in sorted({r['policy'] for r in conditional_cv})]
    dump(condition/'summary.json',summary)
    wanted={(r['config_id'],r['video_id']) for r in conditional_cv};found={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:assert key not in found;found[key]=r['times_s']
    assert set(found)==wanted and len(conditional_cv)==128
    with gzip.open(condition/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for r in conditional_cv:stream.write(json.dumps(dict(policy=r['policy'],config_id=r['config_id'],video_id=r['video_id'],times_s=found[r['config_id'],r['video_id']]),separators=(',',':'))+'\n')
    dump(condition/'receipt.json',dict(status='passed',source_run=run_id,conditions_are_saved_restrictions_not_new_experiments=True,
        selection=f'Each negative-mode restriction selects among{len(configs)//2} otherwise identical settings on saved outer-training scores only.',selected_rows=128,source_prediction_sha256=sha(out/'predictions.jsonl.gz'),model_calls=0,paid_calls=0))
    if encoder_cv:
        condition=out/'encoder_conditions';condition.mkdir();dump(condition/'protocol.json',protocol)
        table(condition/'crossfit_per_video_scores.csv',encoder_cv);dump(condition/'selected_by_fold.json',encoder_selected)
        dump(condition/'summary.json',[dict(policy=policy,**aggregate([r for r in encoder_cv if r['policy']==policy])) for policy in sorted({r['policy'] for r in encoder_cv})])
        wanted={(r['config_id'],r['video_id']) for r in encoder_cv};found={}
        with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['config_id'],r['video_id']
                if key in wanted:assert key not in found;found[key]=r['times_s']
        assert set(found)==wanted and len(encoder_cv)==64*len(cfg['encoders'])
        with gzip.open(condition/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
            for r in encoder_cv:stream.write(json.dumps(dict(policy=r['policy'],config_id=r['config_id'],video_id=r['video_id'],times_s=found[r['config_id'],r['video_id']]),separators=(',',':'))+'\n')
        dump(condition/'receipt.json',dict(status='passed',source_run=run_id,conditions_are_saved_restrictions_not_new_experiments=True,
            selection=f'Each encoder/pool restriction selects among{len(configs)//len(cfg["encoders"])} otherwise identical settings on saved outer-training scores only.',selected_rows=len(encoder_cv),source_prediction_sha256=sha(out/'predictions.jsonl.gz'),model_calls=0,paid_calls=0))
    valid=dict(status='passed',videos=32,configurations=len(configs),conditions=len(validation_rows),outer_query_evaluations=32*4*len(configs),
        unique_cut_set_evaluations=unique_evaluations,validation_candidates=pool_receipt['validation_candidates'],
        reference_pools_checked=len(pools),exemplar_banks=len(bank_records),elapsed_seconds=time.perf_counter()-start,
        execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],
        dependencies_unchanged=all(sha(HERE/p)==v for p,v in protocol['dependencies'].items()),
        configuration_unchanged=sha(HERE/config_name)==protocol['config_sha256'],
        labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),model_calls=0,paid_calls=0,new_model_forwards=0)
    assert all(valid[k] for k in ['execution_source_unchanged','dependencies_unchanged','configuration_unchanged','labels_unchanged'])
    dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--config',default='config_motion_proposals.json');a=p.parse_args()
    target=HERE/'runs'/a.run_id;existed=target.exists()
    try:main(a.run_id,a.config)
    except Exception as error:
        if not existed and target.exists():dump(target/'execution_failure.json',dict(status='failed_partial_artifacts_preserved',exception_type=type(error).__name__,message=str(error),model_calls=0,paid_calls=0))
        raise
