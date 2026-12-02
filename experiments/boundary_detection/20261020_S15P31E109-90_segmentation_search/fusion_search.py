"""Lag-tolerant fusion of state change, adjacent color, activity onsets/offsets."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d,maximum_filter1d
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id
from spatial_search import spatial_signals,candidates


def fusion_signals(dense,classic,cfg):
    fps=8;times=dense['times'];spcfg=json.loads((HERE/'config_wave3_spatial.json').read_text(encoding='utf-8'))
    spatial=spatial_signals(dense,spcfg)
    color=np.interp(times,np.arange(len(classic))/2,classic)
    motion=dense['motion'];local=np.maximum(0,motion.max(axis=1)-np.median(motion,axis=1))
    level=gaussian_filter1d(local,sigma=2)
    delta=np.r_[0,np.diff(level)]
    onset=gaussian_filter1d(np.maximum(delta,0),sigma=2)
    offset=gaussian_filter1d(np.maximum(-delta,0),sigma=2)
    sources={'hsv':color,'state':spatial['color_w0.5_top4'],'state_long':spatial['color_w2_top4'],
             'onset':onset,'offset':offset,'activity_change':onset+offset}
    ranked={k:base.rank(v) for k,v in sources.items()};result={}
    for pair,lag,mode in itertools.product(cfg['source_pairs'],cfg['coincidence_radius_s'],cfg['fusion_modes']):
        raw=[ranked[k] for k in pair]
        values=[maximum_filter1d(v,size=2*round(lag*fps)+1,mode='nearest') if lag else v for v in raw]
        matrix=np.stack(values)
        if mode=='mean':score=matrix.mean(axis=0)
        elif mode=='minimum':score=matrix.min(axis=0)
        elif mode=='geometric':score=np.prod(np.maximum(matrix,1e-12),axis=0)**(1/len(values))
        elif mode=='first25':score=.25*values[0]+.75*np.mean(values[1:],axis=0)
        elif mode=='first75':score=.75*values[0]+.25*np.mean(values[1:],axis=0)
        else:raise ValueError(mode)
        # Retain actual event precision after tolerance pooling, rather than
        # claiming the center of a widened plateau is a new visual measurement.
        score=score*(.5+.5*matrix[0] if not lag else .5+.5*raw[0])
        result['+'.join(pair)+f'__lag{lag}__{mode}']=score
    return result


def main(run_id):
    cfg=json.loads((HERE/'config_fusion.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set']
    assert (fs/'validation.json').exists()
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'));prior=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];folds=folds_for(items,cfg['seed'],4)
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config=cfg,config_sha256=sha(HERE/'config_fusion.json'),inputs=items,fold_by_video=folds,
                  dependencies={p:sha(HERE/p) for p in ['search.py','spatial_search.py','config_wave3_spatial.json']},
                  feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts_sha256=sha(fs/'receipts.json'),model_calls=0,paid_calls=0,
                  notes=['Development proposal after earlier wave outcomes; no final-test claim.',
                         '2fps historical HSV is interpolated to the 8fps grid; no new HSV temporal evidence is claimed.',
                         'Motion onset/offset are numeric positive/negative slopes, not verified hand detections.'])
    dump(out/'protocol.json',protocol);configs={};rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
            r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];dense=dict(np.load(ROOT/r['source']))
            r=prior[vid];assert sha(ROOT/r['source'])==r['sha256'];classic=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full']
            scores=fusion_signals(dense,classic,cfg)
            if not configs:
                for signal,distance,threshold,offset in itertools.product(scores,cfg['peak_distance_s'],cfg['thresholds'],cfg['offsets_s']):
                    s=dict(family='lagged_state_activity_fusion',signal=signal,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(s)]=s
                dump(out/'configurations.json',dict(configs=configs));print(json.dumps(dict(event='setup',videos=len(items),configs=len(configs))),flush=True)
            for ident,s in configs.items():
                pred=candidates(scores[s['signal']],item['duration_s'],8,s['distance_s'],s['threshold'],s['offset_s'])
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',completed=index+1,video_id=vid,conditions=len(rows))),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    selected=[];cv=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            ranking=[]
            for k,rs in grouped.items():
                train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video'];ranking.append((value,k))
            value,k=max(ranking);held=[r for r in grouped[k] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=k,configuration=configs[k],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    validation=dict(status='passed',videos=len(items),conditions=len(rows),configurations=len(configs),failures=0,paid_calls=0,model_calls=0,
                    execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['execution_source_unchanged'] and validation['labels_unchanged'];dump(out/'validation.json',validation)
    print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);a=p.parse_args();main(a.run_id)
