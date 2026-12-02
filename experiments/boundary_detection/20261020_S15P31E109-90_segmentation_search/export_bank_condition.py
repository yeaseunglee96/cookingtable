"""Export a saved reference-bank condition for standard inspection,no new inference."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump,table,aggregate


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def main(run_name,analysis_name,variant,output_name=None):
    source=HERE/'runs'/run_name;assert analysis_name in ['bank_ablation','bank_ablation_fixed3'];ablation=source/analysis_name
    receipt=json.loads((ablation/'receipt.json').read_text(encoding='utf-8'));assert receipt['status']=='passed'
    assert variant in ['all_bank','balanced_bank','automatic']
    if output_name is not None:assert output_name and output_name.replace('_','').replace('-','').isalnum()
    out=ablation/(output_name or (variant+'_inspection'));out.mkdir(exist_ok=False)
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    protocol['derived_saved_condition']=dict(source_run=run_name,analysis_name=analysis_name,variant=variant,require_neighbors=receipt['require_neighbors'],no_new_inference=True,
        source_protocol_sha256=sha(source/'protocol.json'),derivation_source_sha256=sha(Path(__file__)),
        derivation_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        scope='Saved reference-bank subordinate condition,not a new independent run. Original execution metadata retained.')
    dump(out/'protocol.json',protocol)
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    if receipt['require_neighbors'] is not None:configs={i:s for i,s in configs.items() if s.get('neighbors',1)==receipt['require_neighbors']}
    if variant!='automatic':
        bank='all' if variant=='all_bank' else 'balanced'
        configs={i:s for i,s in configs.items() if s.get('reference_balance','all')==bank}
    assert configs and len(configs)==receipt['identical_other_settings_per_bank']*(2 if variant=='automatic' else 1)
    dump(out/'configurations.json',dict(configs=configs))
    count=0
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as f,gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as g:
        for line in f:
            if json.loads(line)['config_id'] in configs:g.write(line);count+=1
    assert count==len(configs)*32
    cv=[{key:value for key,value in r.items() if key not in ['variant','policy']} for r in read(ablation/'crossfit_per_video_scores.csv') if r['variant']==variant]
    assert len(cv)==64
    textual={'objective','config_id','video_id','source_group'}
    cv=[{key:value if key in textual else float(value) for key,value in r.items()} for r in cv]
    table(out/'crossfit_per_video_scores.csv',cv)
    selected=[]
    for s in json.loads((ablation/'selected_by_fold.json').read_text(encoding='utf-8')):
        if s['variant']!=variant:continue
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
    pointer=ablation/'inspection_exports.json';exports=json.loads(pointer.read_text(encoding='utf-8')) if pointer.exists() else {}
    exports[variant]=dict(directory=out.name,status='saved_export_created_review_pending',validation_sha256=sha(out/'validation.json'));dump(pointer,exports)
    print(json.dumps(dict(status='exported_saved_condition',folder=str(out),conditions=count)))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');p.add_argument('--analysis',choices=['bank_ablation','bank_ablation_fixed3'],required=True);p.add_argument('--variant',choices=['all_bank','balanced_bank','automatic'],required=True);p.add_argument('--output-name');a=p.parse_args();main(a.run_name,a.analysis,a.variant,a.output_name)
