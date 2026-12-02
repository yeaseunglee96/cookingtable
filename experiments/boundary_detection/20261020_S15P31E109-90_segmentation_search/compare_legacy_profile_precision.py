"""Post-hoc exact-array audit of the shared672 W35/W38 legacy configurations."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import numpy as np
from search import HERE,sha,dump,config_id


def main(run):
    new=HERE/'runs'/run;old=HERE/'runs/20261020_wave35_activity_fusion32';target=new/'legacy_precision_comparison.json';assert not target.exists()
    assert json.loads((new/'validation.json').read_text())['status']=='passed'
    protocol=json.loads((new/'protocol.json').read_text());assert protocol['inputs']==json.loads((old/'protocol.json').read_text())['inputs']
    specs=json.loads((new/'configurations.json').read_text())['configs'];oldspecs=json.loads((old/'configurations.json').read_text())['configs'];mapping={}
    for key,spec in specs.items():
        if spec.get('representation')!='legacy4':continue
        oldspec={k:v for k,v in spec.items() if k!='representation'};ident=config_id(oldspec)
        assert oldspecs[ident]==oldspec;mapping[key]=ident
    assert len(mapping)==672
    wanted=set(mapping.values());saved={}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if r['config_id'] in wanted:saved[r['config_id'],r['video_id']]=r['times_s']
    assert len(saved)==672*32
    selected=json.loads((new/'family_conditions/selected_by_fold.json').read_text());selected_keys={(r['config_id'],i['id']) for r in selected if r['variant']=='legacy4' for i in protocol['inputs'] if protocol['fold_by_video'][i['id']]==r['fold']}
    exact=different=0;selected_exact=selected_different=0;changes=[]
    with gzip.open(new/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key[0] not in mapping:continue
            before=saved[mapping[key[0]],key[1]];same=before==r['times_s'];exact+=int(same);different+=int(not same)
            if key in selected_keys:selected_exact+=int(same);selected_different+=int(not same)
            if not same:changes.append(dict(config_id=key[0],old_config_id=mapping[key[0]],video_id=key[1],before=before,after=r['times_s']))
    assert exact+different==21504 and selected_exact+selected_different==len(selected_keys)
    dump(target,dict(status='passed',shared_configurations=672,arrays_checked=21504,arrays_exact=exact,arrays_different=different,selected_unique_arrays_checked=len(selected_keys),selected_arrays_exact=selected_exact,selected_arrays_different=selected_different,changes=changes,source_prediction_sha256=sha(old/'predictions.jsonl.gz'),new_prediction_sha256=sha(new/'predictions.jsonl.gz'),verifier_sha256=sha(Path(__file__)),scope='Post-hoc matching of equal-factor legacy4 settings;differences are precision-path diagnostics,not a new detector experiment or universal numeric equivalence.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',arrays_checked=21504,arrays_exact=exact,arrays_different=different,selected_exact=selected_exact,selected_different=selected_different)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
