"""Compare unchanged global exemplar branches against saved W10 predictions."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE,sha,dump


def main(old_name='20261020_wave10_context_exemplar_full32',new_name='20261020_wave27_spatial_context32',receipt_name='global_control_prediction_validation.json',common_only=False,expected_configs=None):
    old=HERE/'runs'/old_name;new=HERE/'runs'/new_name
    assert json.loads((new/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    target=new/receipt_name;assert not target.exists(),'Preserve existing receipt'
    a=json.loads((old/'configurations.json').read_text(encoding='utf-8'))['configs'];b=json.loads((new/'configurations.json').read_text(encoding='utf-8'))['configs']
    if common_only:a={k:v for k,v in a.items() if k in b}
    assert a and all(k in b and b[k]==v for k,v in a.items())
    if expected_configs is not None:assert len(a)==expected_configs
    pa=json.loads((old/'reference_pools.json').read_text(encoding='utf-8'));pb=json.loads((new/'reference_pools.json').read_text(encoding='utf-8'));assert pa==pb
    previous={}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if r['config_id'] not in a:continue
            key=(r['config_id'],r['video_id']);assert key not in previous;previous[key]=r['times_s']
    videos=len(json.loads((old/'protocol.json').read_text(encoding='utf-8'))['inputs']);assert len(previous)==len(a)*videos
    checked=set();different=[]
    with gzip.open(new/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if r['config_id'] not in a:continue
            key=(r['config_id'],r['video_id']);assert key in previous and key not in checked;checked.add(key)
            if previous[key]!=r['times_s']:different.append(dict(config_id=key[0],video_id=key[1],old_times_s=previous[key],new_times_s=r['times_s']))
    assert checked==set(previous)
    result=dict(status='passed' if not different else 'mismatches_found_inspect_before_attributing_effect',
                old_run=old.name,new_run=new.name,global_configurations=len(a),prediction_records_checked=len(checked),
                reference_pools_exactly_equal=True,common_only=common_only,expected_configurations=expected_configs,mismatched_prediction_records=len(different),differences=different,
                old_prediction_sha256=sha(old/'predictions.jsonl.gz'),new_prediction_sha256=sha(new/'predictions.jsonl.gz'),
                code_sha256=sha(Path(__file__)),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip(),model_calls=0,paid_calls=0,
                scope='Exact saved global-control predictions and reference pools only; this does not validate new spatial branch accuracy or generalization.')
    dump(target,result);print(json.dumps({k:v for k,v in result.items() if k!='differences'}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old-run',default='20261020_wave10_context_exemplar_full32');p.add_argument('--new-run',default='20261020_wave27_spatial_context32');p.add_argument('--receipt-name',default='global_control_prediction_validation.json');p.add_argument('--common-only',action='store_true');p.add_argument('--expected-configs',type=int);a=p.parse_args();main(a.old_run,a.new_run,a.receipt_name,a.common_only,a.expected_configs)
