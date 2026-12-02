"""Second numerical wave: activity onset/offset and peak-slope boundaries."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks,peak_widths
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,signals,folds_for,evaluate,aggregate,config_id


def activity_events(raw,duration,smoothing_s,q,factor,bridge_s,minimum_s,mode,offset):
    score=gaussian_filter1d(raw,sigma=smoothing_s*2) if smoothing_s else np.array(raw,float)
    high=float(np.quantile(score[1:-1],q));low=high*factor
    if high<=1e-12:return np.array([],float)
    intervals=[];start=None
    for i,value in enumerate(score):
        if start is None and value>=high:start=i
        elif start is not None and value<low:
            intervals.append([start,i]);start=None
    if start is not None:intervals.append([start,len(score)-1])
    merged=[]
    for a,b in intervals:
        if merged and (a-merged[-1][1])/2<=bridge_s:merged[-1][1]=b
        else:merged.append([a,b])
    result=[]
    for a,b in merged:
        if (b-a)/2<minimum_s:continue
        if mode in ['onset','both']:result.append(a/2+offset)
        if mode in ['offset','both']:result.append(b/2+offset)
    return np.array(sorted(set(t for t in result if 0<t<duration)),float)


def slope_events(score,duration,distance_s,q,mode,offset):
    p,prop=find_peaks(score,distance=max(1,round(distance_s*2)),prominence=0)
    good=score[p]>0;p=p[good];prom=prop['prominences'][good]
    if not len(p):return np.array([],float)
    keep=prom>=np.quantile(prom,q);p=p[keep]
    if mode=='peak':positions=p.astype(float)
    else:
        rel=.75 if mode.endswith('75') else .5
        widths,height,left,right=peak_widths(score,p,rel_height=rel)
        positions=left if mode.startswith('left') else right if mode.startswith('right') else np.r_[left,right]
    return np.unique([float(t/2+offset) for t in positions if 0<t/2+offset<duration])


def main(run_id):
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    cfg=json.loads((HERE/'config_wave2.json').read_text(encoding='utf-8'))
    basecfg=json.loads((HERE/'config.json').read_text(encoding='utf-8'))
    prior=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'));items=prior['inputs'];folds=folds_for(items,cfg['seed'],4)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),common_source_sha256=sha(HERE/'search.py'),config_sha256=sha(HERE/'config_wave2.json'),
                  config=cfg,inputs=items,fold_by_video=folds,model_calls=0,paid_calls=0,notes=['Wave2 was proposed after viewing wave1 validation and original frames; development-exposed cohort.',
                  'Peak slope positions use interpolation of 2fps score shape, not new subframe visual evidence.'])
    dump(out/'protocol.json',protocol)
    configs={}
    for src,smooth,q,factor,bridge,mode,offset in itertools.product(cfg['activity_sources'],cfg['smoothing_s'],cfg['high_quantiles'],cfg['low_threshold_factors'],cfg['bridge_quiet_gaps_s'],cfg['event_modes'],cfg['event_time_offsets_s']):
        s=dict(family='activity',source=src,smoothing_s=smooth,high_quantile=q,low_factor=factor,bridge_s=bridge,event_mode=mode,offset_s=offset,minimum_s=cfg['minimum_activity_s'])
        configs[config_id(s)]=s
    for src,distance,q,mode,offset in itertools.product(cfg['slope_sources'],cfg['peak_distance_s'],cfg['prominence_quantiles'],cfg['slope_modes'],cfg['event_time_offsets_s']):
        s=dict(family='slope',source=src,distance_s=distance,prominence_quantile=q,event_mode=mode,offset_s=offset)
        configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs))
    receipts=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'));rows=[]
    print(json.dumps(dict(event='setup',configs=len(configs),videos=len(items))),flush=True)
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
            r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];f=dict(np.load(ROOT/r['source']));ss=signals(f,basecfg)
            raw={k:ss[k] for k in ['hsv_full','gray_adjacent']};raw['center_motion']=np.asarray(f['center_motion'],float)
            raw['fusion_motion_color']=.5*base.rank(raw['hsv_full'])+.5*base.rank(raw['center_motion'])
            for ident,s in configs.items():
                if s['family']=='activity':
                    pred=activity_events(raw[s['source']],item['duration_s'],s['smoothing_s'],s['high_quantile'],s['low_factor'],s['bridge_s'],s['minimum_s'],s['event_mode'],s['offset_s'])
                else:pred=slope_events(ss[s['source']],item['duration_s'],s['distance_s'],s['prominence_quantile'],s['event_mode'],s['offset_s'])
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',video_id=vid,completed=index+1,conditions=len(rows))),flush=True)
            dump(out/'execution_progress.json',dict(completed_videos=index+1,total_videos=32,conditions=len(rows),elapsed_seconds=time.perf_counter()-start))
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=ident,**configs[ident],**aggregate(rs)) for ident,rs in grouped.items()])
    chosen=[];crossfit=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            values=[]
            for ident,rs in grouped.items():
                a=aggregate([r for r in rs if r['fold']!=fold]);value=a['f1'] if objective=='boundary_f1' else a['gt_matched_miou_macro_video']
                values.append((value,ident))
            value,ident=max(values);held=[r for r in grouped[ident] if r['fold']==fold]
            chosen.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
            crossfit.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',crossfit);dump(out/'selected_by_fold.json',chosen)
    final=[dict(objective=o,**aggregate([r for r in crossfit if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    validation=dict(status='passed',conditions=len(rows),configurations=len(configs),videos=32,failures=0,model_calls=0,paid_calls=0,
                    execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],
                    labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['execution_source_unchanged'] and validation['labels_unchanged']
    dump(out/'validation.json',validation)
    print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run-id',required=True);main(ap.parse_args().run_id)
