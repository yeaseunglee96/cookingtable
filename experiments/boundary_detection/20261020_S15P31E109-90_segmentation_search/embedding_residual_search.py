"""Remove static appearance and rebalance residual feature directions, no encoder training."""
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
import ruptures as rpt
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,select_peaks,refine


def unit(x):
    return (x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)).astype(np.float32)


def variants(x,dimensions=32):
    z=x-x.mean(axis=0);u,s,v=np.linalg.svd(z,full_matrices=False);d=min(dimensions,int((s>max(float(s[0]),1e-8)*1e-6).sum()))
    result={'raw':unit(x),'centered':unit(z),'robust_dimensions':unit(base.pmsc.robust_scale(x))}
    for power,name in [(1,'svd32'),(.5,'svd32_halfwhite'),(0,'svd32_white')]:
        result[name]=unit(u[:,:d]*s[:d]**power) if d else np.zeros((len(x),1),np.float32)
    return result


def novelty(x,window):
    w=max(1,round(window*2));total=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)]);idx=np.arange(w,len(x)-w)
    a=(total[idx]-total[idx-w])/w;b=(total[idx+w]-total[idx])/w;na=np.linalg.norm(a,axis=1);nb=np.linalg.norm(b,axis=1)
    valid=(na>1e-8)&(nb>1e-8);value=np.zeros(len(idx));value[valid]=np.maximum(0,1-np.einsum('ij,ij->i',a[valid],b[valid])/(na[valid]*nb[valid]));value[(na>1e-8)^(nb>1e-8)]=1
    out=np.zeros(len(x));out[idx]=value;return out


def main(run_id,cohort_run):
    cfg=json.loads((HERE/'config_embedding_residuals.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    if cohort_run:items=json.loads((HERE/'runs'/cohort_run/'protocol.json').read_text(encoding='utf-8'))['inputs']
    else:
        assert (fs/'validation.json').exists() and len(receipts)==32
        items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();folds=folds_for(items,cfg['seed'],4)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  config=cfg,config_sha256=sha(HERE/'config_embedding_residuals.json'),inputs=items,fold_by_video=folds,feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},
                  cohort_run=cohort_run,paid_calls=0,new_model_forwards=0,note=cfg['note'])
    dump(out/'protocol.json',protocol);old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'));oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'));configs={};rows=[]
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as saved:
        for index,item in enumerate(items):
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];e=dict(np.load(ROOT/r['source']))
            r=old[vid];assert sha(ROOT/r['source'])==r['sha256'];hsv=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full'];spaces={};scores={}
            for encoder,key in [('clip','clip'),('dino','dino_mean')]:
                for name,x in variants(e[key],cfg['svd_dimensions']).items():
                    feature_name=encoder+'_'+name;spaces[feature_name]=x;scores[feature_name+'_adjacent']=np.r_[0,.5*((x[1:]-x[:-1])**2).sum(axis=1)]
                    for window in cfg['windows_s']:
                        s=novelty(x,window);signal=feature_name+f'_w{window}';scores[signal]=s;a,b=base.rank(s),base.rank(hsv)
                        scores[signal+'_hsv_mean']=(a+b)/2;scores[signal+'_hsv_geometric']=np.sqrt(a*b)
            if not configs:
                for signal,distance,threshold,offset in itertools.product(scores,cfg['peak_distance_s'],cfg['thresholds'],cfg['offsets_s']):
                    s=dict(family='residual_embedding_peaks',signal=signal,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(s)]=s
                for feature_name,kernel,minimum,penalty,radius in itertools.product(spaces,cfg['cpd_kernels'],cfg['cpd_min_segment_s'],cfg['cpd_penalties'],cfg['refine_radius_s']):
                    s=dict(family='residual_embedding_cpd',feature_name=feature_name,kernel=kernel,minimum_s=minimum,penalty=penalty,refine_radius_s=radius);configs[config_id(s)]=s
                for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
                    s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
                dump(out/'configurations.json',dict(configs=configs));print(json.dumps(dict(event='setup',configs=len(configs),videos=len(items))),flush=True)
            changes={}
            for feature_name,kernel,minimum in itertools.product(spaces,cfg['cpd_kernels'],cfg['cpd_min_segment_s']):
                solver=rpt.KernelCPD(kernel=kernel,min_size=round(minimum*2),jump=1).fit(np.ascontiguousarray(spaces[feature_name]))
                for penalty in cfg['cpd_penalties']:changes[(feature_name,kernel,minimum,penalty)]=np.asarray(solver.predict(pen=penalty)[:-1])/2
            for ident,s in configs.items():
                if s['family']=='residual_embedding_peaks':pred=select_peaks(scores[s['signal']],item['duration_s'],s['distance_s'],s['threshold'])+s['offset_s']
                elif s['family']=='residual_embedding_cpd':pred=refine(changes[(s['feature_name'],s['kernel'],s['minimum_s'],s['penalty'])],hsv,s['refine_radius_s'],item['duration_s'])
                else:pred=np.asarray(oldpred[vid][s['method']][str(s['budget'])])
                pred=np.unique(pred[(pred>0)&(pred<item['duration_s'])]);rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)));saved.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='residual_video_done',completed=index+1,total=len(items),video_id=vid)),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()]);selected=[];cv=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            ranking=[]
            for k,rs in grouped.items():
                train=aggregate([r for r in rs if r['fold']!=fold]);value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video'];ranking.append((value,k))
            value,k=max(ranking);held=[r for r in grouped[k] if r['fold']==fold];selected.append(dict(objective=objective,fold=fold,config_id=k,configuration=configs[k],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    validation=dict(status='passed',videos=len(items),conditions=len(rows),configurations=len(configs),model_calls=0,paid_calls=0,failures=0,execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['execution_source_unchanged'] and validation['labels_unchanged'];dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--cohort-run');p.add_argument('--wait-for-features',action='store_true');a=p.parse_args()
    if a.wait_for_features:
        cfg=json.loads((HERE/'config_embedding_residuals.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];last=0
        while not (fs/'validation.json').exists():
            if time.monotonic()-last>60:print(json.dumps(dict(event='waiting_for_full_embeddings')),flush=True);last=time.monotonic()
            time.sleep(5)
    main(a.run_id,a.cohort_run)
