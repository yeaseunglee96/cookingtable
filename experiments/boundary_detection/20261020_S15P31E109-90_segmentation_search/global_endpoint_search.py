"""Control for episode-end hypothesis using already available global features.

Same fixed hysteresis parameters as the spatial experiment; no new inference.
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
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id
from spatial_dino_search import normalize,window_change,hysteresis


def main(run_id):
    started=time.perf_counter();out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    cfg=json.loads((HERE/'config_spatial_dino.json').read_text(encoding='utf-8'))
    feature_set=HERE/'feature_sets/20261020_local_clip_dino_2fps'
    assert json.loads((feature_set/'validation.json').read_text(encoding='utf-8'))['videos']==32
    er=json.loads((feature_set/'receipts.json').read_text(encoding='utf-8'))
    cr=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];folds=folds_for(items,cfg['seed'],4)
    oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),shared_signal_code_sha256=sha(HERE/'spatial_dino_search.py'),config=cfg,config_sha256=sha(HERE/'config_spatial_dino.json'),inputs=items,fold_by_video=folds,
                  feature_protocol_sha256=sha(feature_set/'protocol.json'),feature_receipts=er,model_calls=0,paid_calls=0,
                  notes=['Global DINO patch means already extracted and SHA-verified; this run does not call any model.',
                         'Controls quiet-end hypothesis with global adjacent, global 1s/3s window and classical HSV signals. Uses same hysteresis quantiles, merge gaps and start/peak/end definitions as spatial run.',
                         'The spatial sweep additionally includes other signals and peak candidates; differing search spaces prevent a pure causal attribution to pooling. Compare named configuration subsets when evaluating pooling alone.',
                         'All current videos development-exposed; two historical missed boundaries motivated the hypothesis. Cross-fitting is development evidence, not final independent evaluation.',
                         'Human boundaries remain unchanged. GT counts and labels never enter candidate generation.'])
    dump(out/'protocol.json',protocol);configs={}
    for name,quantiles,gap,position in itertools.product(['global_adjacent','global_w1','global_w3','classic_hsv'],cfg['hysteresis_quantiles'],cfg['hysteresis_merge_gap_s'],cfg['hysteresis_positions']):
        s=dict(family='global_endpoint_hysteresis',signal=name,low_q=quantiles[0],high_q=quantiles[1],merge_gap_s=gap,position=position);configs[config_id(s)]=s
    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
        s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for item in items:
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];assert sha(ROOT/er[vid]['source'])==er[vid]['sha256']
            with np.load(ROOT/er[vid]['source']) as loaded:x=normalize(loaded['dino_mean'].astype(float));times=loaded['times'].copy()
            assert sha(ROOT/cr[vid]['source'])==cr[vid]['sha256']
            with np.load(ROOT/cr[vid]['source']) as loaded:classic=base.signals({k:loaded[k] for k in loaded.files})
            assert len(times)==len(classic['hsv_full']) and np.array_equal(times,np.arange(len(times))/2)
            scores=dict(global_adjacent=np.r_[0,np.maximum(0,1-np.sum(x[:-1]*x[1:],axis=1))],global_w1=window_change(x,1),global_w3=window_change(x,3),classic_hsv=classic['hsv_full'])
            for ident,s in configs.items():
                if s['family']=='global_endpoint_hysteresis':pred=hysteresis(scores[s['signal']],s['low_q'],s['high_q'],s['merge_gap_s'],s['position'])
                else:pred=np.asarray(oldpred[vid][s['method']][str(s['budget'])],float)
                pred=np.unique(pred);pred=pred[(pred>0)&(pred<item['duration_s'])]
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',video_id=vid,configs=len(configs),conditions=len(rows))),flush=True)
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
            selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(rows),failures=0,model_calls=0,paid_calls=0,
               source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],shared_source_unchanged=sha(HERE/'spatial_dino_search.py')==protocol['shared_signal_code_sha256'],
               labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-started)
    assert valid['source_unchanged'] and valid['shared_source_unchanged'] and valid['labels_unchanged']
    dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);main(p.parse_args().run_id)
