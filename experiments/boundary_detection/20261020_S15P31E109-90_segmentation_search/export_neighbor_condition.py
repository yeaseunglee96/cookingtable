"""Export one saved neighbor condition for standard inspection, no new inference."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump,table,aggregate


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def main(run_name,k):
    source=HERE/'runs'/run_name;ablation=source/'neighbor_ablation'
    assert json.loads((ablation/'receipt.json').read_text(encoding='utf-8'))['status']=='passed'
    out=ablation/f'k{k}_inspection';out.mkdir(exist_ok=False)
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    protocol['derived_saved_condition']=dict(source_run=run_name,neighbor_count=k,no_new_inference=True,
        source_protocol_sha256=sha(source/'protocol.json'),derivation_source_sha256=sha(Path(__file__)),
        derivation_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        scope='Fixed-neighbor subordinate condition,not a new independent run. Original execution metadata retained.')
    dump(out/'protocol.json',protocol)
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    configs={i:s for i,s in configs.items() if s.get('neighbors',1)==k};assert len(configs)==432
    dump(out/'configurations.json',dict(configs=configs))
    count=0
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as f,gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as g:
        for line in f:
            if json.loads(line)['config_id'] in configs:g.write(line);count+=1
    assert count==len(configs)*32
    cv=[{key:value for key,value in r.items() if key not in ['variant','policy']} for r in read(ablation/'crossfit_per_video_scores.csv') if r['variant']==f'k{k}']
    assert len(cv)==64
    textual={'objective','config_id','video_id','source_group'}
    cv=[{key:value if key in textual else float(value) for key,value in r.items()} for r in cv]
    table(out/'crossfit_per_video_scores.csv',cv)
    selected=[]
    for s in json.loads((ablation/'selected_by_fold.json').read_text(encoding='utf-8')):
        if s['variant']!=f'k{k}':continue
        r={key:value for key,value in s.items() if key not in ['variant','policy']}
        r['validation']=aggregate([v for v in cv if v['objective']==s['objective'] and v['fold']==s['fold']]);selected.append(r)
    dump(out/'selected_by_fold.json',selected)
    dump(out/'crossfit_summary.json',[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']])
    for name in ['per_video_scores.csv','all_cohort_development_scores.csv']:
        table(out/name,[r for r in read(source/name) if r['config_id'] in configs])
    dump(out/'validation.json',dict(status='passed',videos=32,configurations=len(configs),conditions=count,
        scope='Verified subset export from completed saved W29 predictions,not new model inference or a separate independent experiment',
        source_prediction_sha256=sha(source/'predictions.jsonl.gz'),exported_prediction_sha256=sha(out/'predictions.jsonl.gz'),
        source_ablation_receipt_sha256=sha(ablation/'receipt.json'),model_calls=0,paid_calls=0))
    dump(out/'failures.json',[])
    print(json.dumps(dict(status='exported_saved_condition',folder=str(out),conditions=count)))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');p.add_argument('--neighbors',type=int,choices=[1,3,7],required=True);a=p.parse_args();main(a.run_name,a.neighbors)
