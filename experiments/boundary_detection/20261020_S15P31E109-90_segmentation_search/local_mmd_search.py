"""Fixed local distribution-change scores; frozen features and no model calls."""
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
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,select_peaks,refine
from local_mmd import kernel_matrix,sliding_mmd_squared
from spatial_context_input import attach_spatial


def main(run_id):
    cfg=json.loads((HERE/'config_local_mmd.json').read_text(encoding='utf-8'))
    fs=HERE/'feature_sets'/cfg['feature_set']
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    assert json.loads((fs/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    assert len(items)==32 and len(receipts)==32
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter();folds=folds_for(items,cfg['seed'],4)
    dependencies=['search.py','local_mmd.py','spatial_context_input.py']
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        execution_source_sha256=sha(Path(__file__)),config=cfg,config_sha256=sha(HERE/'config_local_mmd.json'),
        inputs=items,fold_by_video=folds,dependencies={p:sha(HERE/p) for p in dependencies},
        feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts={i['id']:receipts[i['id']] for i in items},
        reference_status='Personal human-reviewed annotations assumed GT, not consensus',
        scope='Development-exposed 32-video cohort; group cross-fitting, not independent final test',
        method='Biased squared MMD sliding-window change score. No IID hypothesis test, learned weights or encoder/head training.',
        model_calls=0,paid_calls=0,new_model_forwards=0,python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__)
    dump(out/'protocol.json',protocol)
    data={};classic={}
    old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    prior=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    for item in items:
        vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
        r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256']
        data[vid]=dict(np.load(ROOT/r['source']))
        r=old[vid];assert sha(ROOT/r['source'])==r['sha256']
        classic[vid]=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full']
        assert len(classic[vid])==len(data[vid]['times'])
    protocol['spatial_features']=attach_spatial(data,items,cfg);dump(out/'protocol.json',protocol)
    configs={}
    kernels=[('linear',1)]+[('rbf',s) for s in cfg['rbf_scale_multipliers']]
    for encoder,space,(kernel,scale),window,gate,distance,threshold,offset,radius in itertools.product(
        cfg['encoders'],cfg['spaces'],kernels,cfg['windows_s'],cfg['hsv_gate_power'],cfg['peak_distance_s'],cfg['thresholds'],cfg['offsets_s'],cfg['refine_radius_s']):
        s=dict(family='local_distribution_change',encoder=encoder,space=space,kernel=kernel,scale=scale,
               window_s=window,hsv_gate_power=gate,distance_s=distance,threshold=threshold,offset_s=offset,refine_radius_s=radius)
        configs[config_id(s)]=s
    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
        s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));rows=[];scales=[]
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id'];curves={};hsv=classic[vid];gate=np.maximum(base.rank(hsv),1e-12)
            for encoder,space in itertools.product(cfg['encoders'],cfg['spaces']):
                x=np.asarray(data[vid][encoder],np.float64)
                x/=np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
                if space=='motion':x=np.vstack([np.zeros((1,x.shape[1])),np.diff(x,axis=0)])
                else:assert space=='state'
                for kernel,scale in kernels:
                    gram,denominator=kernel_matrix(x,kernel,scale)
                    scales.append(dict(video_id=vid,encoder=encoder,space=space,kernel=kernel,scale=scale,rbf_denominator=denominator))
                    for window in cfg['windows_s']:
                        curves[encoder,space,kernel,scale,window]=sliding_mmd_squared(gram,max(1,round(window*2)))
            for ident,s in configs.items():
                if s['family']=='prior_fixed_baseline':pred=np.asarray(prior[vid][s['method']][str(s['budget'])])
                else:
                    score=curves[s['encoder'],s['space'],s['kernel'],s['scale'],s['window_s']]*gate**s['hsv_gate_power']
                    pred=select_peaks(score,item['duration_s'],s['distance_s'],s['threshold'])
                    pred=refine(pred,hsv,s['refine_radius_s'],item['duration_s'])+s['offset_s']
                pred=np.unique(pred[(pred>0)&(pred<item['duration_s'])])
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='mmd_video_done',completed=index+1,total=len(items),video_id=vid,configurations=len(configs))),flush=True)
            stream.flush()
            dump(out/'run_state.json',dict(status='in_progress_no_crossfit_selection_yet',
                completed_videos=[i['id'] for i in items[:index+1]],conditions=len(rows),
                configurations=len(configs),total_videos=len(items)))
    dump(out/'run_state.json',dict(status='performing_crossfit_selection',
        completed_videos=[i['id'] for i in items],conditions=len(rows)))
    table(out/'per_video_scores.csv',rows);dump(out/'mmd_scale_receipts.json',scales)
    grouped=defaultdict(list)
    for r in rows:grouped[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    selected=[];cv=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            ranking=[];selection=[]
            for ident,rs in grouped.items():
                train=aggregate([r for r in rs if r['fold']!=fold])
                value=train['f1'] if objective=='boundary_f1' else train['gt_matched_miou_macro_video']
                ranking.append((value,ident));selection.append(dict(objective=objective,config_id=ident,**train))
            table(out/f'outer_fold_{fold}_{objective}_selection_scores.csv',selection)
            value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
            cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(rows),paid_calls=0,new_model_forwards=0,
        execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],
        dependencies_unchanged=all(sha(HERE/p)==h for p,h in protocol['dependencies'].items()),
        labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert valid['execution_source_unchanged'] and valid['dependencies_unchanged'] and valid['labels_unchanged']
    dump(out/'run_state.json',dict(status='numerical_complete_independent_and_visual_review_pending',
        completed_videos=[i['id'] for i in items],conditions=len(rows)))
    dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);a=p.parse_args();main(a.run_id)
