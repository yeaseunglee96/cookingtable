"""Higher-rate spatial numerical detector, respecting original human intervals."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from scipy.signal import find_peaks
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id


def pool(x,kind):
    if kind=='mean':return x.mean(axis=1)
    if kind=='maximum':return x.max(axis=1)
    if kind=='top4':return np.sort(x,axis=1)[:,-4:].mean(axis=1)
    if kind=='excess_over_median':return x.max(axis=1)-np.median(x,axis=1)
    raise ValueError(kind)


def shifts(raw,window,fps):
    shape=raw.shape;x=base.pmsc.robust_scale(raw.reshape(len(raw),-1))
    w=max(1,round(window*fps));total=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)])
    idx=np.arange(w,len(x)-w);delta=np.zeros_like(x)
    delta[idx]=(total[idx+w]-total[idx])/w-(total[idx]-total[idx-w])/w
    delta=delta.reshape(shape)
    return np.linalg.norm(delta,axis=2)/math.sqrt(shape[2]) if raw.ndim==3 else np.abs(delta)


def spatial_signals(f,cfg):
    result={};fps=cfg['fps']
    for window in cfg['windows_s']:
        color=shifts(f['color'],window,fps);motion=shifts(f['motion'],window,fps)
        for kind in cfg['pooling']:
            result[f'color_w{window}_{kind}']=pool(color,kind)
            result[f'motion_change_w{window}_{kind}']=pool(motion,kind)
    for kind in cfg['pooling']:result['raw_motion_'+kind]=pool(f['motion'],kind)
    h=f['hist'];result['hist_adjacent']=np.r_[0,np.sqrt(np.maximum(0,1-np.sqrt(np.maximum(0,h[:-1]*h[1:])).sum(axis=1)))]
    result['fusion_state_motion']=.5*base.rank(result['color_w0.5_top4'])+.5*base.rank(result['motion_change_w0.5_top4'])
    result['fusion_hist_local']=.5*base.rank(result['hist_adjacent'])+.5*base.rank(result['color_w0.5_excess_over_median'])
    result['fusion_multiscale']=np.mean([base.rank(result[f'color_w{w}_top4']) for w in [.25,.5,1,2]],axis=0)
    return result


def candidates(score,duration,fps,distance,threshold,offset):
    p,prop=find_peaks(score,distance=max(1,round(distance*fps)),prominence=0)
    ok=score[p]>0;p=p[ok];prom=prop['prominences'][ok]
    if not len(p):return np.array([],float)
    if threshold.startswith('prom_q'):p=p[prom>=np.quantile(prom,int(threshold.split('q')[1])/100)]
    elif threshold.startswith('height_q'):p=p[score[p]>=np.quantile(score[1:-1],int(threshold.split('q')[1])/100)]
    elif threshold.startswith('budget_'):
        k=math.ceil(duration/60*int(threshold.split('_')[1]));p=p[np.argsort(-score[p],kind='stable')[:k]]
    else:raise ValueError(threshold)
    t=p/fps+offset
    return np.array(sorted(t[(t>0)&(t<duration)]))


def main(run_id):
    cfg=json.loads((HERE/'config_wave3_spatial.json').read_text(encoding='utf-8'))
    feature_set=HERE/'feature_sets'/cfg['feature_set'];assert (feature_set/'validation.json').exists(),'feature set incomplete'
    receipts=json.loads((feature_set/'receipts.json').read_text(encoding='utf-8'))
    prior=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'));items=prior['inputs'];folds=folds_for(items,cfg['seed'],4)
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config_sha256=sha(HERE/'config_wave3_spatial.json'),config=cfg,inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(feature_set/'protocol.json'),feature_receipts_sha256=sha(feature_set/'receipts.json'),model_calls=0,paid_calls=0,
                  notes=['Post-hoc development on already seen cohort after wave1/2; no new final-test claim.','No trained model; grid/color/motion numerical features at 8fps.'])
    dump(out/'protocol.json',protocol)
    features={};scores={}
    for item in items:
        assert sha(ROOT/item['label'])==item['label_sha256'];r=receipts[item['id']];p=ROOT/r['source'];assert sha(p)==r['sha256']
        f=dict(np.load(p));assert len(f['times'])==r['samples'];scores[item['id']]=spatial_signals(f,cfg)
    configs={}
    for signal,distance,threshold,offset in itertools.product(scores[items[0]['id']],cfg['peak_distance_s'],cfg['thresholds'],cfg['time_offsets_s']):
        spec=dict(family='spatial8',signal=signal,distance_s=distance,threshold=threshold,offset_s=offset)
        configs[config_id(spec)]=spec
    dump(out/'configurations.json',dict(configs=configs))
    print(json.dumps(dict(event='setup',configs=len(configs),videos=32)),flush=True)
    rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id']
            for ident,spec in configs.items():
                pred=candidates(scores[vid][spec['signal']],item['duration_s'],cfg['fps'],spec['distance_s'],spec['threshold'],spec['offset_s'])
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            dump(out/'execution_progress.json',dict(completed_videos=index+1,total_videos=32,conditions=len(rows),elapsed_seconds=time.perf_counter()-start))
            print(json.dumps(dict(event='video_done',video_id=vid,completed=index+1,conditions=len(rows))),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    selected=[];crossfit=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            rank=[]
            for k,rs in grouped.items():
                train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video']
                rank.append((value,k))
            value,k=max(rank);held=[r for r in grouped[k] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=k,configuration=configs[k],development_selection_score=value,validation=aggregate(held)))
            crossfit.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',crossfit);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in crossfit if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    validation=dict(status='passed',videos=32,conditions=len(rows),configurations=len(configs),failures=0,paid_calls=0,model_calls=0,
                    execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],
                    labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['execution_source_unchanged'] and validation['labels_unchanged'];dump(out/'validation.json',validation)
    print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);main(p.parse_args().run_id)
