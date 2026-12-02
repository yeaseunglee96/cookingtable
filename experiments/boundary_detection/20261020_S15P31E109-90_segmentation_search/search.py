"""Local numerical segmentation search; references enter only the evaluator.

No trained model, new model inference, paid API, oracle count, or label rewrite.
Parameter selection uses source-group cross-fitting; all results stay visible.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import gzip
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time

import numpy as np
import ruptures as rpt
from scipy.optimize import linear_sum_assignment
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PRIOR=HERE.parent/'20261019_label_frequency_benchmark'
SNAPSHOT=PRIOR/'runs/20261019_fixed_labels_v1'
sys.path.insert(0,str(PRIOR))
from run import base,sha,dump,table,match,metrics


def folds_for(items,seed,nfold):
    groups=sorted({i['source_group'] for i in items},key=lambda g:hashlib.sha256((seed+'|'+g).encode()).hexdigest())
    group_fold={g:j%nfold for j,g in enumerate(groups)}
    return {i['id']:group_fold[i['source_group']] for i in items}


def window_shift(x,seconds):
    x=base.pmsc.robust_scale(x)
    w=max(1,round(seconds*2));n=len(x)
    total=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)])
    out=np.zeros(n)
    idx=np.arange(w,n-w)
    delta=(total[idx+w]-total[idx])/w-(total[idx]-total[idx-w])/w
    out[idx]=np.linalg.norm(delta,axis=1)/math.sqrt(x.shape[1])
    return out


def hist_shift(x,seconds):
    w=max(1,round(seconds*2));n=len(x);out=np.zeros(n)
    total=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)])
    idx=np.arange(w,n-w)
    left=(total[idx]-total[idx-w])/w;right=(total[idx+w]-total[idx])/w
    left/=np.maximum(left.sum(1,keepdims=True),1e-12);right/=np.maximum(right.sum(1,keepdims=True),1e-12)
    out[idx]=np.sqrt(np.maximum(0,1-np.sqrt(np.maximum(0,left*right)).sum(1)))
    return out


def signals(f,cfg):
    result=base.signals(f)
    result.pop('feature_color')  # Exact duplicate of lab_center_tw5.
    groups={'full_color':f['full_features'][:,:15],'full_all':f['full_features'],
            'center_color':f['center_features'][:,:15],'center_all':f['center_features']}
    for group,x in groups.items():
        for window in cfg['windows_s']:
            result[f'{group}_mean_w{window}']=window_shift(x,window)
    hist=np.c_[f['full_hs'],f['full_v']]
    for window in cfg['windows_s']:
        result[f'hist_w{window}']=hist_shift(hist,window)
    short=[base.rank(result[f'full_color_mean_w{w}']) for w in [0.5,1,2]]
    long=[base.rank(result[f'full_color_mean_w{w}']) for w in [3,5,8]]
    result['multi_short_mean']=np.mean(short,axis=0)
    result['multi_short_max']=np.max(short,axis=0)
    result['multi_short_long_geomean']=np.sqrt(np.mean(short,axis=0)*np.mean(long,axis=0))
    result['fusion_adjacent_and_state']=np.mean([base.rank(result['hsv_full']),base.rank(result['full_color_mean_w1']),base.rank(result['center_all_mean_w2'])],axis=0)
    result['fusion_full_center_min']=np.minimum(base.rank(result['hsv_full']),base.rank(result['hsv_center_proxy']))
    result['fusion_full_center_max']=np.maximum(base.rank(result['hsv_full']),base.rank(result['hsv_center_proxy']))
    result['adjacent_smooth_halfsecond']=gaussian_filter1d(result['hsv_full'],sigma=1)
    return {k:np.nan_to_num(np.asarray(v,float),nan=0,posinf=0,neginf=0) for k,v in result.items()}


def select_peaks(score,duration,distance_s,mode):
    peak,prop=find_peaks(score,distance=max(1,round(distance_s*2)),prominence=0)
    peak=peak[score[peak]>0]
    if not len(peak):return np.array([],float)
    # Re-evaluate the same distance-limited peaks to align property arrays.
    p,properties=find_peaks(score,distance=max(1,round(distance_s*2)),prominence=0)
    good=score[p]>0;prom=properties['prominences'][good]
    if mode.startswith('budget_'):
        count=math.ceil(duration/60*float(mode.split('_')[1]))
        order=np.argsort(-score[peak],kind='stable')[:count]
        peak=peak[order]
    elif mode.startswith('height_q'):
        q=int(mode.split('q')[1])/100
        peak=peak[score[peak]>=np.quantile(score[1:-1],q)]
    elif mode.startswith('prom_q'):
        q=int(mode.split('q')[1])/100
        peak=peak[prom>=np.quantile(prom,q)]
    elif mode.startswith('robust_z'):
        z=float(mode.split('z')[1]);median=float(np.median(score[1:-1]));mad=float(np.median(np.abs(score[1:-1]-median)))
        peak=peak[score[peak]>=median+z*1.4826*max(mad,1e-12)]
    else:raise ValueError(mode)
    return np.sort(peak/2.)


def refine(times,adjacent,radius_s,duration):
    if not radius_s:return np.array(times,float)
    found=[]
    for t in times:
        center=round(t*2);radius=round(radius_s*2)
        lo=max(1,center-radius);hi=min(len(adjacent)-1,center+radius)
        if lo>hi:continue
        i=lo+int(np.argmax(adjacent[lo:hi+1]));found.append(i/2)
    return np.array(sorted(set(t for t in found if 0<t<duration)),float)


def interval_scores(pred,segs,duration):
    edges=np.r_[0,np.sort(pred),duration]
    intervals=np.c_[edges[:-1],edges[1:]]
    truth=np.array([[s['start_s'],s['end_s']] for s in segs])
    overlap=np.maximum(0,np.minimum(truth[:,None,1],intervals[None,:,1])-np.maximum(truth[:,None,0],intervals[None,:,0]))
    union=(truth[:,1]-truth[:,0])[:,None]+(intervals[:,1]-intervals[:,0])[None,:]-overlap
    iou=overlap/np.maximum(union,1e-12)
    rr,cc=linear_sum_assignment(-iou)
    total=float(iou[rr,cc].sum())
    return dict(iou_sum=total,n_gt_segments=len(truth),n_pred_segments=len(intervals),
                gt_matched_miou=total/len(truth),symmetric_matched_iou=total/max(len(truth),len(intervals)),
                predicted_matched_miou=total/len(intervals),gt_mean_best_iou=float(iou.max(axis=1).mean()))


def evaluate(pred,item):
    pred=np.unique(np.array(pred,float))
    pred=pred[(pred>0)&(pred<item['duration_s'])]
    truth=[r['time_s'] for r in item['boundaries']]
    tp=len(match(pred,truth,1)[0]);m=metrics(tp,len(pred),len(truth))
    for tol in [.5,2]:m['recall_at_'+str(tol)]=len(match(pred,truth,tol)[0])/len(truth)
    m.update(interval_scores(pred,item['segments'],item['duration_s']))
    m['fp_per_minute']=m['fp']/(item['duration_s']/60)
    return m


def aggregate(rows):
    m=metrics(sum(r['tp'] for r in rows),sum(r['n_pred'] for r in rows),sum(r['n_ref'] for r in rows))
    m.update(videos=len(rows),f1_macro_video=float(np.mean([r['f1'] for r in rows])),
             gt_matched_miou_macro_video=float(np.mean([r['gt_matched_miou'] for r in rows])),
             gt_matched_miou_micro=sum(r['iou_sum'] for r in rows)/sum(r['n_gt_segments'] for r in rows),
             symmetric_matched_iou_macro_video=float(np.mean([r['symmetric_matched_iou'] for r in rows])))
    return m


def config_id(spec):
    return hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:14]


def run(run_id):
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    started=time.perf_counter();cfg=json.loads((HERE/'config.json').read_text(encoding='utf-8'))
    prior=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))
    items=prior['inputs'];folds=folds_for(items,cfg['seed'],cfg['group_folds'])
    for item in items:
        assert sha(ROOT/item['label'])==item['label_sha256']
    assert sha(ROOT/'Dataset/manifest.csv')==prior['manifest_sha256']
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    dirty=subprocess.check_output(['git','status','--porcelain','--',str(HERE.relative_to(ROOT))],cwd=ROOT,text=True).strip()
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=commit,execution_source_sha256=sha(Path(__file__)),
                  config_sha256=sha(HERE/'config.json'),git_worktree_for_experiment=dirty,config=cfg,inputs=items,fold_by_video=folds,
                  prior_input_protocol_sha256=sha(SNAPSHOT/'protocol.json'),prior_receipts_sha256=sha(SNAPSHOT/'feature_receipts.json'),
                  model_calls=0,paid_calls=0,python=platform.python_version(),numpy=np.__version__,ruptures=rpt.__version__,
                  status='running',notes=['Existing 32-video cohort was already development-exposed; cross-fitting is not a new final test.',
                                          'Numerical score/penalty functions only; no trained model or labels in detector.'])
    dump(out/'protocol.json',protocol)
    receipts=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    features={};signal_by_video={}
    for item in items:
        record=receipts[item['id']];path=ROOT/record['source']
        if not path.exists():
            path=out/'features'/(item['id']+'.npz');base.extract(item,path)
            record=dict(source=path.relative_to(ROOT).as_posix(),sha256=sha(path),reconstructed=True)
        else:assert sha(path)==record['sha256']
        f=dict(np.load(path));features[item['id']]=f;signal_by_video[item['id']]=signals(f,cfg)
        receipts[item['id']]=record
    dump(out/'feature_receipts.json',receipts)
    names=list(signal_by_video[items[0]['id']]);fingerprints={};aliases={};unique=[]
    for name in names:
        h=hashlib.sha256()
        for item in items:h.update(signal_by_video[item['id']][name].tobytes())
        digest=h.hexdigest()
        if digest in fingerprints:aliases[name]=fingerprints[digest]
        else:fingerprints[digest]=name;unique.append(name)
    specifications=[]
    for name,distance,mode in itertools.product(unique,cfg['peak_min_distances_s'],cfg['peak_threshold_modes']):
        specifications.append(dict(family='peaks',signal=name,distance_s=distance,threshold=mode))
    for group,kernel,min_s,penalty,radius in itertools.product(cfg['cpd_feature_groups'],cfg['cpd_kernels'],cfg['cpd_min_segment_s'],cfg['cpd_penalties'],cfg['cpd_refinement_radii_s']):
        specifications.append(dict(family='kernel_cpd',group=group,kernel=kernel,min_segment_s=min_s,penalty=penalty,refine_radius_s=radius))
    for method,budget in itertools.product(['uniform','hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid'],[3,6]):
        specifications.append(dict(family='prior_fixed_baseline',method=method,budget=budget))
    configs={config_id(s):s for s in specifications};assert len(configs)==len(specifications)
    dump(out/'configurations.json',dict(configs=configs,duplicate_signals_removed=aliases))
    print(json.dumps(dict(event='setup',videos=len(items),signals=len(unique),configurations=len(configs))),flush=True)
    old_predictions=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    all_rows=[];failures=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as predfile:
        for ix,item in enumerate(items):
            vid=item['id'];f=features[vid];scores=signal_by_video[vid];cp_cache={}
            for group,kernel,min_s in itertools.product(cfg['cpd_feature_groups'],cfg['cpd_kernels'],cfg['cpd_min_segment_s']):
                raw=f['center_features'] if group.startswith('center') else f['full_features']
                if group.endswith('color'):raw=raw[:,:15]
                x=base.pmsc.robust_scale(raw)/math.sqrt(raw.shape[1])
                solver=rpt.KernelCPD(kernel=kernel,min_size=max(2,round(min_s*2)),jump=1).fit(np.ascontiguousarray(x))
                for penalty in cfg['cpd_penalties']:
                    try:cp_cache[(group,kernel,min_s,penalty)]=np.array(solver.predict(pen=penalty)[:-1])/2
                    except Exception as exc:
                        failures.append(dict(video_id=vid,stage='cpd',group=group,kernel=kernel,min_segment_s=min_s,penalty=penalty,error=type(exc).__name__+': '+str(exc)))
                        cp_cache[(group,kernel,min_s,penalty)]=None
            for ident,specification in configs.items():
                spec=specification
                if spec['family']=='peaks':
                    pred=select_peaks(scores[spec['signal']],item['duration_s'],spec['distance_s'],spec['threshold'])
                elif spec['family']=='kernel_cpd':
                    raw=cp_cache[(spec['group'],spec['kernel'],spec['min_segment_s'],spec['penalty'])]
                    if raw is None:continue
                    pred=refine(raw,scores['hsv_full'],spec['refine_radius_s'],item['duration_s'])
                else:pred=np.sort(old_predictions[vid][spec['method']][str(spec['budget'])])
                pred=np.unique(pred);pred=pred[(pred>0)&(pred<item['duration_s'])]
                row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item))
                all_rows.append(row)
                predfile.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            dump(out/'execution_progress.json',dict(completed_videos=ix+1,total_videos=len(items),conditions=len(all_rows),failures=len(failures),elapsed_seconds=time.perf_counter()-started))
            print(json.dumps(dict(event='video_done',video_id=vid,completed=ix+1,conditions=len(all_rows),failures=len(failures))),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(all_rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(all_rows)
    dump(out/'failures.json',failures)
    grouped=defaultdict(list)
    for r in all_rows:grouped[r['config_id']].append(r)
    aggregates=[dict(config_id=ident,**configs[ident],**aggregate(rs)) for ident,rs in grouped.items() if len(rs)==len(items)]
    table(out/'all_cohort_development_scores.csv',aggregates)
    selected=[];crossfit=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(cfg['group_folds']):
            scored=[]
            for ident,rs in grouped.items():
                if len(rs)!=len(items):continue
                train=[r for r in rs if r['fold']!=fold]
                a=aggregate(train);value=a['f1'] if objective=='boundary_f1' else a['gt_matched_miou_macro_video']
                scored.append((value,ident,a))
            value,ident,train_summary=max(scored,key=lambda x:(x[0],x[1]))
            held=[r for r in grouped[ident] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,
                                 validation=aggregate(held)))
            crossfit.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',crossfit)
    dump(out/'selected_by_fold.json',selected)
    final=[]
    for objective in ['boundary_f1','interval_iou']:
        rs=[r for r in crossfit if r['objective']==objective]
        final.append(dict(objective=objective,**aggregate(rs)))
    dump(out/'crossfit_summary.json',final)
    checks=dict(status='passed',videos=len(items),configurations=len(configs),complete_configurations=len(aggregates),conditions=len(all_rows),
                failures=len(failures),source_group_disjoint_folds=all(len({folds[i['id']] for i in items if i['source_group']==g})==1 for g in {i['source_group'] for i in items}),
                input_labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],
                tp_bounds=all(0<=r['tp']<=min(r['n_ref'],r['n_pred']) for r in all_rows),iou_bounds=all(0<=r['gt_matched_miou']<=1+1e-9 for r in all_rows),
                elapsed_seconds=time.perf_counter()-started,model_calls=0,paid_calls=0)
    assert all(checks[k] for k in ['source_group_disjoint_folds','input_labels_unchanged','execution_source_unchanged','tp_bounds','iou_bounds'])
    dump(out/'validation.json',checks)
    print(json.dumps(dict(event='complete',validation=checks,crossfit=final)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);run(parser.parse_args().run_id)
