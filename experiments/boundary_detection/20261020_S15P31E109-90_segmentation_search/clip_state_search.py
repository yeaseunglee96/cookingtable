"""Frozen CLIP action descriptors with numeric minimum-dwell state decoding."""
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
from scipy.ndimage import gaussian_filter1d
from state_decode import decode
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,refine


def main(run_id,cohort_run):
    cfg=json.loads((HERE/'config_clip_states.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];textfs=HERE/'feature_sets'/cfg['text_feature_set']
    textvalid=json.loads((textfs/'validation.json').read_text(encoding='utf-8'));assert textvalid['status']=='passed' and textvalid['paid_api_calls']==0
    feature=ROOT/textvalid['feature_source'];assert sha(feature)==textvalid['feature_sha256'];text=np.load(feature)['features']
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    if cohort_run:items=json.loads((HERE/'runs'/cohort_run/'protocol.json').read_text(encoding='utf-8'))['inputs']
    else:
        assert (fs/'validation.json').exists() and len(receipts)==32
        items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();folds=folds_for(items,cfg['seed'],4)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  decoder_source_sha256=sha(HERE/'state_decode.py'),config=cfg,config_sha256=sha(HERE/'config_clip_states.json'),inputs=items,fold_by_video=folds,feature_receipts={i['id']:receipts[i['id']] for i in items},
                  feature_protocol_sha256=sha(fs/'protocol.json'),text_protocol_sha256=sha(textfs/'protocol.json'),text_validation=textvalid,cohort_run=cohort_run,
                  paid_calls=0,new_model_forwards_in_evaluator=0,notes=[cfg['note'],'Human annotations stay unchanged, including same-label splits. Vocabulary is generic proposed cooking phrases, not a verified semantic ontology.',
                   'Boundary and interval metrics only; do not report semantic classification accuracy or calibrated confidence from cosine. Development-exposed cohort.'])
    dump(out/'protocol.json',protocol);configs={}
    for calibration,smooth,minimum,penalty,radius,offset in itertools.product(cfg['calibration'],cfg['smoothing_s'],cfg['minimum_state_s'],cfg['switch_penalties'],cfg['refine_radius_s'],cfg['offsets_s']):
        s=dict(family='clip_text_state_dp',calibration=calibration,smoothing_s=smooth,minimum_s=minimum,switch_penalty=penalty,refine_radius_s=radius,offset_s=offset);configs[config_id(s)]=s
    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
        s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'));oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'));rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as saved,gzip.open(out/'decoded_state_candidates.jsonl.gz','wt',encoding='utf-8',newline='\n') as state_saved:
        for index,item in enumerate(items):
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];features=dict(np.load(ROOT/r['source']));raw=features['clip']@text.T
            r=old[vid];assert sha(ROOT/r['source'])==r['sha256'];hsv=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full'];assert len(raw)==len(hsv)
            paths={}
            for calibration,smooth,minimum,penalty in itertools.product(cfg['calibration'],cfg['smoothing_s'],cfg['minimum_state_s'],cfg['switch_penalties']):
                emissions=raw.copy()
                if calibration=='video_class_centered':emissions-=np.median(emissions,axis=0)
                if smooth:emissions=gaussian_filter1d(emissions,sigma=smooth*2,axis=0)
                states=decode(emissions,penalty,round(minimum*2));changes=np.flatnonzero(np.diff(states))+1;paths[(calibration,smooth,minimum,penalty)]=changes/2.
                edges=np.r_[0,changes,len(states)]
                state_saved.write(json.dumps(dict(video_id=vid,calibration=calibration,smoothing_s=smooth,minimum_s=minimum,switch_penalty=penalty,
                  segments=[dict(start_s=float(a/2),end_s=float(min(b/2,item['duration_s'])),action=cfg['actions'][int(states[a])]) for a,b in zip(edges[:-1],edges[1:])],
                  note='Decoded segments precede optional HSV refinement/time offset; not human labels.'),separators=(',',':'))+'\n')
            for ident,s in configs.items():
                if s['family']=='clip_text_state_dp':pred=refine(paths[(s['calibration'],s['smoothing_s'],s['minimum_s'],s['switch_penalty'])],hsv,s['refine_radius_s'],item['duration_s'])+s['offset_s']
                else:pred=np.asarray(oldpred[vid][s['method']][str(s['budget'])])
                pred=np.unique(pred[(pred>0)&(pred<item['duration_s'])]);rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                saved.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='state_video_done',completed=index+1,total=len(items),video_id=vid,configs=len(configs))),flush=True)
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
    validation=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(rows),paid_calls=0,new_model_forwards_in_evaluator=0,
                    execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'] and sha(HERE/'state_decode.py')==protocol['decoder_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['execution_source_unchanged'] and validation['labels_unchanged'];dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--cohort-run');p.add_argument('--wait-for-features',action='store_true');a=p.parse_args()
    if a.wait_for_features:
        cfg=json.loads((HERE/'config_clip_states.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];last=0
        while not (fs/'validation.json').exists():
            if time.monotonic()-last>60:print(json.dumps(dict(event='waiting_for_full_clip_images')),flush=True);last=time.monotonic()
            time.sleep(5)
    main(a.run_id,a.cohort_run)
