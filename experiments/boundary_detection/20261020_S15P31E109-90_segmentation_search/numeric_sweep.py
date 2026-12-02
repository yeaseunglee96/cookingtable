"""Shared saved-score sweep for additional deterministic numerical features."""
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
from search import HERE,ROOT,SNAPSHOT,sha,dump,table,folds_for,evaluate,aggregate,config_id
from spatial_search import candidates


def run_sweep(run_id,config_name,build):
    cfg=json.loads((HERE/config_name).read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];assert (fs/'validation.json').exists()
    receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'));items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];folds=folds_for(items,cfg['seed'],4)
    out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter();source=Path(build.__code__.co_filename)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(source),sweep_source_sha256=sha(Path(__file__)),config=cfg,config_sha256=sha(HERE/config_name),inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(fs/'protocol.json'),feature_receipts_sha256=sha(fs/'receipts.json'),model_calls=0,paid_calls=0,
                  notes=['Post-hoc development on existing cohort, not independent final test.',cfg['note']])
    dump(out/'protocol.json',protocol);configs={};rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for index,item in enumerate(items):
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256'];features=dict(np.load(ROOT/r['source']));scores=build(features,item,cfg)
            if not configs:
                for signal,distance,threshold,offset in itertools.product(scores,cfg['peak_distance_s'],cfg['thresholds'],cfg['offsets_s']):
                    s=dict(family=cfg['family'],signal=signal,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(s)]=s
                dump(out/'configurations.json',dict(configs=configs));print(json.dumps(dict(event='setup',videos=len(items),configs=len(configs))),flush=True)
            for ident,s in configs.items():
                pred=candidates(scores[s['signal']],item['duration_s'],cfg['fps'],s['distance_s'],s['threshold'],s['offset_s'])
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)));stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',video_id=vid,completed=index+1,total=len(items))),flush=True)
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
    validation=dict(status='passed',videos=len(items),conditions=len(rows),configurations=len(configs),failures=0,model_calls=0,paid_calls=0,labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),execution_source_unchanged=sha(source)==protocol['execution_source_sha256'] and sha(Path(__file__))==protocol['sweep_source_sha256'],elapsed_seconds=time.perf_counter()-start)
    assert validation['labels_unchanged'] and validation['execution_source_unchanged'];dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=final)),flush=True)
