"""Export an already verified saved activity-fusion family for original-frame QA."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump,table,aggregate


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main(run_name,family,short_name):
    assert short_name and len(short_name)<=8 and short_name.isalnum()
    source=HERE/'runs'/run_name;analysis=source/'family_conditions'
    source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'));text_states=bool(source_protocol['config'].get('vocabularies'))
    membership='state_membership_validation.json' if text_states else 'profile_membership_validation.json'
    assert json.loads((source/membership).read_text(encoding='utf-8'))['family_boundary_rows_checked']==(128 if text_states else 384 if source_protocol['config'].get('local_content_profiles') else 320 if (source_protocol['config'].get('joint_content_weights') or source_protocol['config'].get('late_profile_fusion') or source_protocol['config'].get('view_content_profiles')) else 256 if source_protocol['config'].get('content_feature_set') else 192)
    assert json.loads((source/'inherited_control_validation.json').read_text(encoding='utf-8'))['status']=='passed'
    assert json.loads((analysis/'independent_interval_validation.json').read_text(encoding='utf-8'))['status']=='passed'
    receipt=json.loads((analysis/'receipt.json').read_text(encoding='utf-8'));assert receipt['status']=='passed'
    assert family in receipt['family_configurations'];field=receipt.get('restriction_field','family')
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs'];configs={key:s for key,s in configs.items() if s.get(field)==family}
    assert len(configs)==receipt['family_configurations'][family]
    cv=[{key:value for key,value in r.items() if key not in ['policy','variant']} for r in read(analysis/'crossfit_per_video_scores.csv') if r['variant']==family]
    textual={'objective','config_id','video_id','source_group'};cv=[{key:value if key in textual else float(value) for key,value in r.items()} for r in cv]
    assert len(cv)==len({(r['objective'],r['video_id']) for r in cv})==64
    selected=[{key:value for key,value in r.items() if key not in ['policy','variant']} for r in json.loads((analysis/'selected_by_fold.json').read_text(encoding='utf-8')) if r['variant']==family]
    assert len(selected)==8 and all(r['config_id'] in configs for r in selected)
    out=source/short_name;out.mkdir(exist_ok=False)
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    protocol['derived_saved_condition']=dict(source_run=run_name,analysis_name='family_conditions',variant=family,no_new_inference=True,
        source_protocol_sha256=sha(source/'protocol.json'),derivation_source_sha256=sha(Path(__file__)),
        derivation_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),scope='Saved-family subset for inspection,not a new independent experiment.')
    dump(out/'protocol.json',protocol);dump(out/'configurations.json',dict(configs=configs));count=0
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as incoming,gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as outgoing:
        for line in incoming:
            if json.loads(line)['config_id'] in configs:outgoing.write(line);count+=1
    assert count==len(configs)*32
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    dump(out/'crossfit_summary.json',[dict(objective=objective,**aggregate([r for r in cv if r['objective']==objective])) for objective in ['boundary_f1','interval_iou']])
    for name in ['per_video_scores.csv','all_cohort_development_scores.csv']:table(out/name,[r for r in read(source/name) if r['config_id'] in configs])
    dump(out/'validation.json',dict(status='passed',videos=32,configurations=len(configs),conditions=count,source_prediction_sha256=sha(source/'predictions.jsonl.gz'),
        exported_prediction_sha256=sha(out/'predictions.jsonl.gz'),source_receipt_sha256=sha(analysis/'receipt.json'),model_calls=0,paid_calls=0,
        scope='Verified subset extraction from completed saved predictions;independent matching and frame review remain separate.'))
    dump(out/'failures.json',[])
    path=analysis/'inspection_exports.json';exports=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    exports[family]=dict(directory='../'+short_name,status='saved_export_created_review_pending',validation_sha256=sha(out/'validation.json'));dump(path,exports)
    print(json.dumps(dict(status='exported_saved_family',folder=str(out),conditions=count)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_name');parser.add_argument('--family',required=True);parser.add_argument('--short-name',required=True)
    args=parser.parse_args();main(args.run_name,args.family,args.short_name)
