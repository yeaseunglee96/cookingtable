"""Numerical DTW transfer from training-group annotations using frozen descriptors.

No training of a new encoder, paid calls, query labels, or query annotation counts.
Hyperparameter selection also excludes the outer validation labels from references.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, SNAPSHOT, base, sha, dump, table, folds_for, evaluate, aggregate, config_id, refine


def align(x, y, temporal_penalty=0):
    """Global monotone DTW, anti-diagonal vectorization; return indices and cost."""
    n,m=len(x),len(y)
    cost=np.maximum(0,1-x@y.T)
    cost+=temporal_penalty*np.abs(np.arange(n)[:,None]/max(1,n-1)-np.arange(m)[None,:]/max(1,m-1))
    dp=np.full((n+1,m+1),np.inf);dp[0,0]=0
    for diagonal in range(2,n+m+1):
        ii=np.arange(max(1,diagonal-m),min(n,diagonal-1)+1);jj=diagonal-ii
        dp[ii,jj]=cost[ii-1,jj-1]+np.minimum(np.minimum(dp[ii-1,jj],dp[ii,jj-1]),dp[ii-1,jj-1])
    i,j=n,m;path=[]
    while i and j:
        path.append((i-1,j-1));step=int(np.argmin([dp[i-1,j-1],dp[i-1,j],dp[i,j-1]]))
        if step==0:i-=1;j-=1
        elif step==1:i-=1
        else:j-=1
    path=np.array(path[::-1],int)
    assert tuple(path[0])==(0,0) and tuple(path[-1])==(n-1,m-1)
    return path,float(dp[n,m]/len(path))


def eligible_references(query,items,folds,outer_fold):
    # Applied for BOTH training queries and held-out queries of this outer fold.
    return [i for i in items if folds[i['id']]!=outer_fold and i['source_group']!=query['source_group']]


def transfer_boundaries(path,reference_times,reference_boundaries,query_times):
    mapped=[]
    for boundary in reference_boundaries:
        j=int(np.argmin(np.abs(reference_times-boundary)))
        mapped.append(float(np.median(query_times[path[path[:,1]==j,0]])))
    return mapped


def votes_to_peaks(mapped,weights,length,sigma_s,threshold,distance_s):
    score=np.zeros(length)
    for times,weight in zip(mapped,weights):
        impulses=np.zeros(length)
        for t in times:impulses[min(length-1,max(0,round(t*2)))]=1
        # Peak height of a single Gaussian is normalized to the reference weight.
        smooth=gaussian_filter1d(impulses,sigma=max(.01,sigma_s*2),mode='constant')
        score+=smooth*(max(.01,sigma_s*2)*np.sqrt(2*np.pi))*weight
    peaks,_=find_peaks(score,height=threshold*sum(weights),distance=max(1,round(distance_s*2)))
    return peaks/2.


def main(run_id,cohort_run):
    cfg=json.loads((HERE/'config_reference_transfer.json').read_text(encoding='utf-8'))
    fs=HERE/'feature_sets'/cfg['feature_set'];receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    if cohort_run:
        original=json.loads((HERE/'runs'/cohort_run/'protocol.json').read_text(encoding='utf-8'))
        items=original['inputs']
    else:
        items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
        assert (fs/'validation.json').exists() and len(receipts)==32
    assert all(i['id'] in receipts for i in items)
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    folds=folds_for(items,cfg['seed'],4);byid={i['id']:i for i in items};features={};classic={}
    oldreceipts=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    for i in items:
        vid=i['id'];assert sha(ROOT/i['label'])==i['label_sha256']
        r=receipts[vid];p=ROOT/r['source'];assert sha(p)==r['sha256'];f=dict(np.load(p))
        features[vid]={k:f[k][::2] for k in ['clip','dino_mean','times']}
        r=oldreceipts[vid];p=ROOT/r['source'];assert sha(p)==r['sha256'];classic[vid]=base.signals(dict(np.load(p)))['hsv_full']
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config=cfg,config_sha256=sha(HERE/'config_reference_transfer.json'),inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},cohort_run=cohort_run,
                  paid_calls=0,new_model_forwards=0,scope='development-exposed cohort; nested reference exclusion, not independent final test',
                  selection='For each outer fold: train-query references exclude outer fold AND query source group. Validation references use outer training only. All eligible references are ranked by descriptor-only DTW cost, never by query labels.')
    dump(out/'protocol.json',protocol)
    configs={}
    for encoder,penalty,k,sigma,threshold,distance,radius,offset in itertools.product(cfg['encoders'],cfg['temporal_penalties'],cfg['reference_counts'],cfg['vote_sigma_s'],cfg['vote_thresholds'],cfg['peak_distance_s'],cfg['refine_radius_s'],cfg['offsets_s']):
        s=dict(family='reference_dtw',encoder=encoder,temporal_penalty=penalty,k=k,sigma_s=sigma,threshold=threshold,distance_s=distance,refine_radius_s=radius,offset_s=offset);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));pair_cache={};pair_receipts=[]
    def pair(query,ref,encoder,penalty):
        a,b=sorted([query,ref]);key=(a,b,encoder,penalty)
        if key not in pair_cache:
            path,cost=align(features[a][encoder],features[b][encoder],penalty)
            pair_cache[key]=(path,cost);pair_receipts.append(dict(query_a=a,reference_b=b,encoder=encoder,temporal_penalty=penalty,cost=cost,path_length=len(path)))
        path,cost=pair_cache[key];return (path if query==a else path[:,::-1]),cost
    selected=[];cv=[];pool_receipts=[];validation_rows=[]
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as saved:
        for fold in range(4):
            rows=defaultdict(list);predictions={}
            for query in items:
                vid=query['id'];refs=eligible_references(query,items,folds,fold)
                assert refs and all(folds[r['id']]!=fold and r['source_group']!=query['source_group'] for r in refs)
                pool_receipts.append(dict(outer_fold=fold,query_video=vid,reference_videos=[r['id'] for r in refs],query_role='validation' if folds[vid]==fold else 'selection'))
                rankings={}
                for encoder,penalty in itertools.product(cfg['encoders'],cfg['temporal_penalties']):
                    rr=[]
                    for ref in refs:
                        path,cost=pair(vid,ref['id'],encoder,penalty)
                        times=transfer_boundaries(path,features[ref['id']]['times'],[b['time_s'] for b in ref['boundaries']],features[vid]['times'])
                        rr.append((cost,ref['id'],times))
                    rankings[(encoder,penalty)]=sorted(rr,key=lambda r:(r[0],r[1]))
                for ident,s in configs.items():
                    rr=rankings[(s['encoder'],s['temporal_penalty'])][:s['k']]
                    pred=votes_to_peaks([r[2] for r in rr],[1/len(rr)]*len(rr),len(classic[vid]),s['sigma_s'],s['threshold'],s['distance_s'])
                    pred=refine(pred,classic[vid],s['refine_radius_s'],query['duration_s'])+s['offset_s']
                    pred=np.unique(pred[(pred>0)&(pred<query['duration_s'])])
                    row=dict(config_id=ident,video_id=vid,source_group=query['source_group'],fold=folds[vid],**evaluate(pred,query));rows[ident].append(row)
                    if folds[vid]==fold:
                        predictions[(ident,vid)]=pred.tolist();validation_rows.append(row)
                        saved.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='reference_query',outer_fold=fold,video_id=vid,references=len(refs),configs=len(configs))),flush=True)
            selection_scores=[]
            for objective in ['boundary_f1','interval_iou']:
                rank=[]
                for ident,rs in rows.items():
                    train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video'];rank.append((value,ident))
                    selection_scores.append(dict(objective=objective,config_id=ident,**train))
                value,ident=max(rank);held=[r for r in rows[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                cv.extend(dict(objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',selection_scores)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'reference_pools.json',pool_receipts);dump(out/'alignment_receipts.json',pair_receipts)
    # Descriptive out-of-fold configuration table, NOT the selection input.
    grouped=defaultdict(list)
    for r in validation_rows:grouped[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    table(out/'per_video_scores.csv',validation_rows);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(validation_rows),outer_query_evaluations=len(items)*4*len(configs),
               reference_pools_checked=len(pool_receipts),outer_validation_labels_excluded_from_all_reference_pools=True,paid_calls=0,new_model_forwards=0,
               elapsed_seconds=time.perf_counter()-start,execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'])
    assert valid['execution_source_unchanged'];dump(out/'validation.json',valid)
    print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--cohort-run');a=p.parse_args();main(a.run_id,a.cohort_run)
