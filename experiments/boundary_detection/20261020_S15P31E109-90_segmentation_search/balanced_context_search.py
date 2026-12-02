"""Local before/after feature-template matching with nested group exclusion.

Frozen user-approved CLIP/DINO descriptors only; no encoder training or API.
Training boundaries and background snippets supply exemplars. Query labels are
used only by the numerical evaluator, never to compute its template scores.
"""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import gzip
import itertools
import platform
import scipy
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,refine
from reference_transfer import eligible_references
from context_selection import select_context_peaks as select_peaks
from context_transfer import context,exemplar_indices
from context_neighbor_pool import nearest_k_squared,pooled_ratio
from balanced_exemplars import select_exemplars


def main(run_id,cohort_run,config_name='config_balanced_context.json'):
    cfg=json.loads((HERE/config_name).read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set']
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    if cohort_run:items=json.loads((HERE/'runs'/cohort_run/'protocol.json').read_text(encoding='utf-8'))['inputs']
    else:
        assert (fs/'validation.json').exists() and len(receipts)==32
        items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();folds=folds_for(items,cfg['seed'],4)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config=cfg,inputs=items,fold_by_video=folds,config_file=config_name,config_sha256=sha(HERE/config_name),
                  dependencies={p:sha(HERE/p) for p in ['search.py','reference_transfer.py','context_selection.py','context_transfer.py','context_neighbor_pool.py','balanced_exemplars.py']},cohort_run=cohort_run,paid_calls=0,new_model_forwards=0,python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
                  feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},
                  reference_policy='Training-label exemplar condition. For each outer fold, ALL query exemplar pools exclude outer validation fold and query source group. Boundary examples and >2s distant background examples come only from eligible training videos. No encoder training. Existing cohort development-exposed, not independent final test.')
    protocol['reference_status']='user-assumed GT, personal human-reviewed annotations, not consensus';protocol['numerical_method']='Same fixed nearest-example distances,compare all versus equal-size per-reference positive/background banks. Label-dependent training exemplars only,no query GT counts,fitted weights,new encoder/head.';dump(out/'protocol.json',protocol);data={};classic={};old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    for i in items:
        vid=i['id'];assert sha(ROOT/i['label'])==i['label_sha256'];r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];data[vid]=dict(np.load(ROOT/r['source']))
        r=old[vid];assert sha(ROOT/r['source'])==r['sha256'];classic[vid]=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full']
    if cfg.get('spatial_feature_set'):
        from spatial_context_input import attach_spatial
        protocol['spatial_features']=attach_spatial(data,items,cfg)
        protocol['dependencies']['spatial_context_input.py']=sha(HERE/'spatial_context_input.py')
        protocol['reference_policy']+=' Spatial inputs are an unlearned fixed projection of the same frozen DINO patch features; exemplar and selection rules are unchanged. Global CLIP/DINO controls remain in the grid.'
        dump(out/'protocol.json',protocol)
    configs={}
    for balance,neighbors,encoder,window,mode,pooling,gate,distance,threshold,offset,radius in itertools.product(cfg['reference_balances'],cfg['neighbors'],cfg['encoders'],cfg['windows_s'],cfg['descriptors'],cfg['pooling'],cfg['hsv_gate_power'],cfg['peak_distance_s'],cfg['thresholds'],cfg['offsets_s'],cfg['refine_radius_s']):
        if threshold.startswith('absolute_') and gate!=0:continue
        s=dict(family='local_context_exemplar',encoder=encoder,window_s=window,descriptor=mode,pooling=pooling,hsv_gate_power=gate,distance_s=distance,threshold=threshold,offset_s=offset,refine_radius_s=radius)
        if neighbors!=1:s['neighbors']=neighbors
        if balance!='all':s['reference_balance']=balance
        configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));descriptors={};indices={};pair_cache={}
    banks=[]
    for i,encoder,window,mode in itertools.product(items,cfg['encoders'],cfg['windows_s'],cfg['descriptors']):
        vid=i['id'];key=(vid,encoder,window,mode);descriptors[key]=context(data[vid][encoder],window,mode)
    for i,window,balance in itertools.product(items,cfg['windows_s'],cfg['reference_balances']):
        vid=i['id'];p,n=exemplar_indices(data[vid]['times'],[b['time_s'] for b in i['boundaries']],window)
        pp,nn=select_exemplars(p,n,balance);indices[vid,window,balance]=(pp,nn)
        if balance=='balanced':assert len(pp)==len(nn)
        banks.append(dict(video_id=vid,window_s=window,reference_balance=balance,raw_positive=len(p),raw_background=len(n),positive_used=len(pp),background_used=len(nn),positive_indices=pp.tolist(),background_indices=nn.tolist()))
    dump(out/'exemplar_banks.json',banks)
    def pair(q,r,encoder,window,mode,balance):
        key=(q,r,encoder,window,mode,balance)
        if key not in pair_cache:
            p,n=indices[(r,window,balance)];query=descriptors[(q,encoder,window,mode)];ref=descriptors[(r,encoder,window,mode)]
            pair_cache[key]=(nearest_k_squared(query,ref[p],max(cfg['neighbors'])),nearest_k_squared(query,ref[n],max(cfg['neighbors'])))
        return pair_cache[key]
    selected=[];cv=[];validation_rows=[];pools=[];pool_counts=[];curve_summaries=[]
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list)
            for i in items:
                vid=i['id'];refs=eligible_references(i,items,folds,fold);assert refs
                assert all(folds[r['id']]!=fold and r['source_group']!=i['source_group'] for r in refs)
                pools.append(dict(outer_fold=fold,query_video=vid,reference_videos=[r['id'] for r in refs],query_role='validation' if folds[vid]==fold else 'selection'))
                curves={}
                for balance,window in itertools.product(cfg['reference_balances'],cfg['windows_s']):
                    positive=sum(len(indices[r['id'],window,balance][0]) for r in refs);background=sum(len(indices[r['id'],window,balance][1]) for r in refs)
                    if balance=='balanced':assert positive==background
                    pool_counts.append(dict(outer_fold=fold,query_video=vid,window_s=window,reference_balance=balance,positive=positive,background=background,background_per_positive=background/positive))
                for encoder,window,mode,pooling,neighbors,balance in itertools.product(cfg['encoders'],cfg['windows_s'],cfg['descriptors'],cfg['pooling'],cfg['neighbors'],cfg['reference_balances']):
                    assert pooling=='pooled_nearest'
                    pairs=[pair(vid,r['id'],encoder,window,mode,balance) for r in refs]
                    score=pooled_ratio(pairs,neighbors);curves[(encoder,window,mode,pooling,neighbors,balance)]=score
                    curve_summaries.append(dict(outer_fold=fold,query_video=vid,encoder=encoder,window_s=window,neighbors=neighbors,reference_balance=balance,minimum=float(score.min()),q05=float(np.quantile(score,.05)),median=float(np.median(score)),q95=float(np.quantile(score,.95)),maximum=float(score.max())))
                gate=np.maximum(base.rank(classic[vid]),1e-12)
                for ident,s in configs.items():
                    score=curves[(s['encoder'],s['window_s'],s['descriptor'],s['pooling'],s.get('neighbors',1),s.get('reference_balance','all'))]*gate**s['hsv_gate_power']
                    pred=select_peaks(score,i['duration_s'],s['distance_s'],s['threshold'])
                    pred=refine(pred,classic[vid],s['refine_radius_s'],i['duration_s'])+s['offset_s'];pred=np.unique(pred[(pred>0)&(pred<i['duration_s'])])
                    row=dict(config_id=ident,video_id=vid,source_group=i['source_group'],fold=folds[vid],**evaluate(pred,i));grouped[ident].append(row)
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='context_query',outer_fold=fold,video_id=vid,references=len(refs),configs=len(configs))),flush=True)
            selection_rows=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rs in grouped.items():
                    train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video'];ranking.append((value,ident));selection_rows.append(dict(objective=objective,config_id=ident,**train))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',selection_rows)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'reference_pools.json',pools);dump(out/'reference_bank_pool_counts.json',pool_counts);table(out/'raw_score_distributions.csv',curve_summaries)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',final)
    grouped=defaultdict(list)
    for r in validation_rows:grouped[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()]);table(out/'per_video_scores.csv',validation_rows);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(validation_rows),outer_query_evaluations=len(items)*4*len(configs),paid_calls=0,new_model_forwards=0,
               reference_pools_checked=len(pools),outer_validation_labels_excluded_from_all_reference_pools=True,elapsed_seconds=time.perf_counter()-start,execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'])
    valid['labels_unchanged']=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items)
    valid['dependencies_unchanged']=all(sha(HERE/p)==expected for p,expected in protocol['dependencies'].items())
    valid['configuration_unchanged']=sha(HERE/config_name)==protocol['config_sha256']
    assert valid['execution_source_unchanged'] and valid['labels_unchanged'] and valid['dependencies_unchanged'] and valid['configuration_unchanged'];dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--cohort-run');p.add_argument('--config',default='config_balanced_context.json');a=p.parse_args();main(a.run_id,a.cohort_run,a.config)
