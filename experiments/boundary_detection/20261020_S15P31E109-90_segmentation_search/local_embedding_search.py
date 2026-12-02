"""Temporal CLIP/DINO descriptors plus classical signals; no API requests."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
import ruptures as rpt
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,select_peaks,refine


def cosine_window(x,seconds,fps=2):
    w=max(1,round(seconds*fps));total=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)])
    idx=np.arange(w,len(x)-w);a=(total[idx]-total[idx-w])/w;b=(total[idx+w]-total[idx])/w
    a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12);b/=np.maximum(np.linalg.norm(b,axis=1,keepdims=True),1e-12)
    out=np.zeros(len(x));out[idx]=np.maximum(0,1-np.einsum('ij,ij->i',a,b));return out


def descriptor_signals(embedding,classic,cfg):
    scores={}
    for name,key in [('clip','clip'),('dino','dino_mean')]:
        x=embedding[key]
        scores[name+'_adjacent']=np.r_[0,np.maximum(0,1-np.einsum('ij,ij->i',x[:-1],x[1:]))]
        for w in cfg['windows_s']:scores[f'{name}_cos_w{w}']=cosine_window(x,w)
    scores['classic_hsv_adjacent']=classic['hsv_full']
    for w in [.5,1,2,3,5]:
        c=base.rank(scores[f'clip_cos_w{w}']);d=base.rank(scores[f'dino_cos_w{w}']);h=base.rank(classic['hsv_full'])
        scores[f'clip_dino_mean_w{w}']=(c+d)/2
        scores[f'clip_dino_min_w{w}']=np.minimum(c,d)
        scores[f'dino_hsv_mean_w{w}']=(d+h)/2
        scores[f'clip_hsv_mean_w{w}']=(c+h)/2
        scores[f'clip_dino_hsv_w{w}']=(c+d+h)/3
    return scores


def main(run_id,partial=False):
    cfg=json.loads((HERE/'config_local_embeddings.json').read_text(encoding='utf-8'));feature_set=HERE/'feature_sets'/cfg['feature_set']
    receipts=json.loads((feature_set/'receipts.json').read_text(encoding='utf-8'))
    all_items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    items=[i for i in all_items if i['id'] in receipts]
    if not partial:assert len(items)==32 and (feature_set/'validation.json').exists(),'all-cohort embeddings not complete'
    assert len(items)>=4
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();folds=folds_for(items,cfg['seed'],4)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),config_sha256=sha(HERE/'config_local_embeddings.json'),config=cfg,inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(feature_set/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},
                  scope='partial pilot, only compare matched video cohort' if partial else 'all 32 current videos',paid_calls=0,new_model_forwards_in_this_evaluator=0,
                  notes=['User-approved local CLIP/DINO descriptors; extraction forwards are separately recorded in feature_set.',
                         'All current videos development-exposed; group cross-fitting does not restore independent final test.'])
    dump(out/'protocol.json',protocol)
    classical_receipts=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    embeddings={};signals={};oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    for item in items:
        vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
        er=receipts[vid];p=ROOT/er['source'];assert sha(p)==er['sha256'];e=dict(np.load(p));embeddings[vid]=e
        cr=classical_receipts[vid];cp=ROOT/cr['source'];assert sha(cp)==cr['sha256'];f=dict(np.load(cp));classic=base.signals(f)
        assert len(e['times'])==len(f['times']);signals[vid]=descriptor_signals(e,classic,cfg)
    configs={}
    for name,distance,threshold,offset in itertools.product(signals[items[0]['id']],cfg['peak_distance_s'],cfg['thresholds'],cfg['time_offsets_s']):
        spec=dict(family='embedding_peaks',signal=name,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(spec)]=spec
    for model,kernel,min_s,pen,radius in itertools.product(['clip','dino_mean'],cfg['cpd_kernels'],cfg['cpd_min_segment_s'],cfg['cpd_penalties'],cfg['refine_radius_s']):
        spec=dict(family='embedding_cpd',embedding=model,kernel=kernel,min_segment_s=min_s,penalty=pen,refine_radius_s=radius);configs[config_id(spec)]=spec
    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
        spec=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(spec)]=spec
    dump(out/'configurations.json',dict(configs=configs));rows=[]
    print(json.dumps(dict(event='setup',videos=len(items),configs=len(configs),partial=partial)),flush=True)
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id'];ss=signals[vid];cpds={};e=embeddings[vid]
            for model,kernel,min_s in itertools.product(['clip','dino_mean'],cfg['cpd_kernels'],cfg['cpd_min_segment_s']):
                solver=rpt.KernelCPD(kernel=kernel,min_size=max(2,round(min_s*2)),jump=1).fit(np.ascontiguousarray(e[model]))
                for pen in cfg['cpd_penalties']:cpds[(model,kernel,min_s,pen)]=np.array(solver.predict(pen=pen)[:-1])/2
            for ident,spec in configs.items():
                if spec['family']=='embedding_peaks':
                    pred=select_peaks(ss[spec['signal']],item['duration_s'],spec['distance_s'],spec['threshold'])+spec['offset_s']
                elif spec['family']=='embedding_cpd':
                    pred=refine(cpds[(spec['embedding'],spec['kernel'],spec['min_segment_s'],spec['penalty'])],ss['classic_hsv_adjacent'],spec['refine_radius_s'],item['duration_s'])
                else:pred=np.array(oldpred[vid][spec['method']][str(spec['budget'])])
                pred=np.unique(pred);pred=pred[(pred>0)&(pred<item['duration_s'])]
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',completed=index+1,total=len(items),video_id=vid,conditions=len(rows))),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    selected=[];cv=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            ranking=[]
            for ident,rs in grouped.items():
                train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video'];ranking.append((value,ident))
            value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
            cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),conditions=len(rows),configurations=len(configs),failures=0,paid_calls=0,scope=protocol['scope'],
               execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],elapsed_seconds=time.perf_counter()-start)
    assert valid['execution_source_unchanged'];dump(out/'validation.json',valid)
    print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--partial-pilot',action='store_true');a=p.parse_args();main(a.run_id,a.partial_pilot)
