"""Numerical detection on approved frozen spatial DINO features; no new training.

Consume verified per-video features while extraction runs. Full cohort/folds are
fixed at setup. Never present partial-cohort results as the full benchmark.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,select_peaks


def normalize(x):
    return x / np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)


def window_change(x,seconds,fps=2):
    w=max(1,round(seconds*fps));out=np.zeros(x.shape[:-1],float)
    total=np.concatenate([np.zeros((1,)+x.shape[1:]),np.cumsum(x,axis=0,dtype=np.float64)])
    idx=np.arange(w,len(x)-w)
    a=normalize((total[idx]-total[idx-w])/w);b=normalize((total[idx+w]-total[idx])/w)
    out[idx]=np.maximum(0,1-np.sum(a*b,axis=-1))
    return out


def tile_aggregates(values):
    return dict(max=values.max(axis=1),top3=np.partition(values,-3,axis=1)[:,-3:].mean(axis=1),
                median=np.median(values,axis=1),center_max=values[:,[5,6,9,10]].max(axis=1),
                foreground_max=np.maximum(0,values.max(axis=1)-np.median(values,axis=1)))


def spatial_signals(features,hsv,cfg):
    x=normalize(np.asarray(features['dino_tiles'],np.float64));g=normalize(np.asarray(features['dino_mean'],np.float64))
    scores={};adjacent=np.zeros(x.shape[:-1]);adjacent[1:]=np.maximum(0,1-np.sum(x[:-1]*x[1:],axis=-1))
    for key,value in tile_aggregates(adjacent).items():scores['tile_adjacent_'+key]=value
    scores['global_adjacent']=np.r_[0,np.maximum(0,1-np.sum(g[:-1]*g[1:],axis=-1))]
    for w in cfg['windows_s']:
        for key,value in tile_aggregates(window_change(x,w)).items():scores[f'tile_w{w}_{key}']=value
        scores[f'global_w{w}']=window_change(g,w)
        scores[f'tile_hsv_w{w}']=(base.rank(scores[f'tile_w{w}_max'])+base.rank(hsv))/2
    scores['classic_hsv']=np.asarray(hsv,float)
    return {k:np.maximum(0,np.nan_to_num(v)) for k,v in scores.items()}


def hysteresis(score,low_q,high_q,merge_gap,position,fps=2):
    score=np.asarray(score,float)
    if len(score)<3 or np.ptp(score)<=1e-12:return np.array([],float)
    low=np.quantile(score,low_q);high=np.quantile(score,high_q)
    # Strict low threshold prevents an all-zero background becoming one episode.
    active=score>low
    edges=np.diff(np.r_[False,active,False].astype(int))
    groups=list(zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)))
    merged=[]
    for start,end in groups:
        if merged and start-merged[-1][1]<=round(merge_gap*fps):merged[-1]=(merged[-1][0],end)
        else:merged.append((start,end))
    result=[]
    for start,end in merged:
        peak=start+int(np.argmax(score[start:end]))
        if score[peak]<high or score[peak]<=0:continue
        # End is first sample after activity; it can equal video length and is filtered later.
        index=start if position=='start' else end if position=='end' else peak
        result.append(index/fps)
    return np.asarray(result,float)


def read_available(path):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,json.JSONDecodeError):return None


def main(run_id,wait,postprocess):
    start=time.perf_counter();cfg=json.loads((HERE/'config_spatial_dino.json').read_text(encoding='utf-8'))
    feature_set=HERE/'feature_sets'/cfg['feature_set'];assert (feature_set/'protocol.json').exists()
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];assert len(items)==32
    folds=folds_for(items,cfg['seed'],cfg['group_folds']);out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config=cfg,config_sha256=sha(HERE/'config_spatial_dino.json'),inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(feature_set/'protocol.json'),feature_receipts={},paid_calls=0,new_model_forwards_in_this_evaluator=0,
                  scope='all 32 current videos; no crossfit selection until all features and numerical rows are complete',
                  notes=['Fixed DINO spatial feature inference is recorded separately in feature_set. This evaluator uses only saved arrays.',
                         'All videos are development-exposed. Hypothesis follows earlier error inspection; cross-fitting does not restore an independent final test.',
                         'Max/top3/median/center/median-subtracted max pool the 16 tiles. Foreground is an algebraic name, not verified object localization.',
                         'Hysteresis episode end is first low-activity sample, not a recognized human action end. No GT count, timestamp or density enters candidate generation.',
                         'Peak thresholds are per-video quantiles, robust scores or rate caps. No uniform time-position fill. GT is preserved without merging.',
                         'Elapsed wall time can include waiting for extraction. Numerical per-video compute time is recorded separately.'])
    dump(out/'protocol.json',protocol);rows=[];configs=None;completed=[];feature_receipts={};compute_seconds=0;wait_seconds=0
    classical=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'));oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    def wait_until(ready,description):
        nonlocal wait_seconds
        waiting=time.perf_counter();last=0
        while True:
            failure=read_available(feature_set/'failure.json')
            if failure:raise RuntimeError('Feature extractor reported failure; preserve this run without restarting: '+str(failure.get('exception_type')))
            value=ready()
            if value is not None:wait_seconds+=time.perf_counter()-waiting;return value
            if not wait:raise RuntimeError('Features not complete: '+description)
            if time.monotonic()-last>=60:print(json.dumps(dict(event='waiting_for_features',waiting_for=description,completed_videos=len(completed))),flush=True);last=time.monotonic()
            time.sleep(5)
    try:
        with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
            for item in items:
                vid=item['id']
                def available():
                    r=read_available(feature_set/'receipts.json')
                    return r.get(vid) if r else None
                er=wait_until(available,vid);compute_start=time.perf_counter();assert sha(ROOT/item['label'])==item['label_sha256']
                path=ROOT/er['source'];assert sha(path)==er['sha256'];feature_receipts[vid]=er
                with np.load(path) as loaded:features={k:loaded[k] for k in ['dino_tiles','dino_mean','times']}
                cr=classical[vid];path=ROOT/cr['source'];assert sha(path)==cr['sha256']
                with np.load(path) as loaded:classic=base.signals({k:loaded[k] for k in loaded.files})
                assert len(features['times'])==len(classic['hsv_full'])
                assert np.array_equal(features['times'],np.arange(len(features['times']))/2)
                scores=spatial_signals(features,classic['hsv_full'],cfg)
                if configs is None:
                    configs={}
                    for name,distance,threshold,offset in itertools.product(scores,cfg['peak_distance_s'],cfg['thresholds'],cfg['time_offsets_s']):
                        s=dict(family='spatial_dino_peaks',signal=name,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(s)]=s
                    for name,quantiles,gap,position in itertools.product(['tile_adjacent_max','tile_adjacent_top3','tile_adjacent_foreground_max','tile_w1_max','tile_w3_max'],cfg['hysteresis_quantiles'],cfg['hysteresis_merge_gap_s'],cfg['hysteresis_positions']):
                        s=dict(family='spatial_dino_hysteresis',signal=name,low_q=quantiles[0],high_q=quantiles[1],merge_gap_s=gap,position=position);configs[config_id(s)]=s
                    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
                        s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
                    dump(out/'configurations.json',dict(configs=configs))
                for ident,s in configs.items():
                    if s['family']=='spatial_dino_peaks':pred=select_peaks(scores[s['signal']],item['duration_s'],s['distance_s'],s['threshold'])+s['offset_s']
                    elif s['family']=='spatial_dino_hysteresis':pred=hysteresis(scores[s['signal']],s['low_q'],s['high_q'],s['merge_gap_s'],s['position'])
                    else:pred=np.asarray(oldpred[vid][s['method']][str(s['budget'])],float)
                    pred=np.unique(pred);pred=pred[(pred>0)&(pred<item['duration_s'])]
                    rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                    stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                stream.flush();compute_seconds+=time.perf_counter()-compute_start;completed.append(vid)
                dump(out/'run_state.json',dict(status='in_progress_no_crossfit_selection_yet',completed_videos=completed,total_videos=len(items),conditions=len(rows),compute_seconds=compute_seconds,wait_seconds=wait_seconds,paid_calls=0))
                print(json.dumps(dict(event='video_done',video_id=vid,completed=len(completed),total=len(items),configs=len(configs),conditions=len(rows))),flush=True)
        validation=wait_until(lambda:read_available(feature_set/'validation.json'),'full_feature_validation')
        assert validation['status']=='passed' and validation['videos']==32
        protocol['feature_receipts']=feature_receipts;protocol['feature_validation_sha256']=sha(feature_set/'validation.json');dump(out/'protocol.json',protocol)
        with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        grouped=defaultdict(list)
        for row in rows:grouped[row['config_id']].append(row)
        table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
        selected=[];cv=[]
        for objective in ['boundary_f1','interval_iou']:
            for fold in range(4):
                ranking=[];selection_rows=[]
                for ident,rs in grouped.items():
                    training=aggregate([r for r in rs if r['fold']!=fold]);value=training['f1'] if objective=='boundary_f1' else training['gt_matched_miou_macro_video']
                    ranking.append((value,ident));selection_rows.append(dict(config_id=ident,**training))
                table(out/f'outer_fold_{fold}_{objective}_selection_scores.csv',selection_rows)
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                cv.extend(dict(objective=objective,**r) for r in held)
        table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
        final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
        dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
        valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(rows),failures=0,paid_calls=0,new_model_forwards_in_this_evaluator=0,
                   source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],feature_protocol_unchanged=sha(feature_set/'protocol.json')==protocol['feature_protocol_sha256'],
                   labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start,compute_seconds=compute_seconds,wait_seconds=wait_seconds)
        assert valid['source_unchanged'] and valid['feature_protocol_unchanged'] and valid['labels_unchanged']
        dump(out/'validation.json',valid);dump(out/'run_state.json',dict(status='numerical_complete_visual_review_pending',validation=valid))
        print(json.dumps(dict(event='numerical_complete',validation=valid,crossfit=final)),flush=True)
        if postprocess:
            for script in ['analyze_run.py','verify_interval_matching.py','make_viewer.py']:
                subprocess.run([sys.executable,str(HERE/script),str(out)],check=True)
            result=subprocess.check_output(['node',str(HERE/'verify_viewer.cjs'),str(out/'timeline_viewer.html')],text=True)
            (out/'viewer_validation.json').write_text(result,encoding='utf-8')
            dump(out/'run_state.json',dict(status='numerical_and_independent_checks_complete_agent_frame_review_pending',validation=valid))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed',exception_type=type(error).__name__,message=str(error),completed_videos=completed,conditions=len(rows),paid_calls=0,new_model_forwards_in_this_evaluator=0))
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--wait-for-features',action='store_true');p.add_argument('--postprocess',action='store_true');a=p.parse_args()
    main(a.run_id,a.wait_for_features,a.postprocess)
