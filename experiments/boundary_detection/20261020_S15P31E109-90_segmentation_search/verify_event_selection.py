"""Post-hoc audit of saved training rankings and held-out selected aggregates."""
import argparse
import csv
import itertools
import json
import math
from pathlib import Path
from search import HERE,sha,dump,aggregate
from event_profile_model import rule_for_config


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def numeric(rows):
    strings={'objective','policy','variant','config_id','video_id','source_group'}
    return [{key:value if key in strings else float(value) for key,value in row.items()} for row in rows]


def same(left,right):
    assert set(left)==set(right)
    for key in left:assert math.isclose(float(left[key]),float(right[key]),rel_tol=1e-10,abs_tol=1e-10),(key,left[key],right[key])


def main(run):
    folder=HERE/'runs'/run;target=folder/'selection_consistency_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];configs=json.loads((folder/'configurations.json').read_text())['configs'];variants=cfg['event_candidate_rules']
    objectives=['boundary_f1','interval_iou'];train={};ranking_rows=0;inputs={name:sha(folder/name) for name in ['protocol.json','configurations.json']}
    for fold in range(4):
        path=folder/f'outer_fold_{fold}_selection_scores.csv';raw=read(path);assert len(raw)==len(configs)*2
        lookup={(row['objective'],row['config_id']):row for row in raw};assert set(lookup)==set(itertools.product(objectives,configs))
        train[fold]=lookup;ranking_rows+=len(raw);inputs[path.name]=sha(path)
    choices=summary_rows=0
    for directory,restricted in [(folder,False),(folder/'family_conditions',True)]:
        names=['selected_by_fold.json','crossfit_per_video_scores.csv','summary.json' if restricted else 'crossfit_summary.json']
        selected=json.loads((directory/names[0]).read_text());scores=numeric(read(directory/names[1]));summary=json.loads((directory/names[2]).read_text())
        expected_choices=set(itertools.product(variants if restricted else [None],objectives,range(4)))
        assert {(r['variant'] if restricted else None,r['objective'],r['fold']) for r in selected}==expected_choices and len(selected)==len(expected_choices)
        for row in selected:
            variant=row['variant'] if restricted else None;objective=row['objective'];fold=row['fold'];field='f1' if objective=='boundary_f1' else 'gt_matched_miou_macro_video'
            eligible=[ident for ident,spec in configs.items() if not restricted or rule_for_config(spec)==variant]
            value,ident=max((float(train[fold][objective,key][field]),key) for key in eligible)
            assert row['config_id']==ident and row['configuration']==configs[ident] and math.isclose(row['development_selection_score'],value,abs_tol=1e-10,rel_tol=1e-10)
            held=[r for r in scores if r['objective']==objective and r['fold']==fold and (not restricted or r['variant']==variant)]
            assert held and all(r['config_id']==ident for r in held);same(aggregate(held),row['validation']);choices+=1
        for row in summary:
            if restricted:held=[r for r in scores if r['policy']==row['policy']];expected={k:v for k,v in row.items() if k!='policy'}
            else:held=[r for r in scores if r['objective']==row['objective']];expected={k:v for k,v in row.items() if k!='objective'}
            assert len(held)==32;same(aggregate(held),expected);summary_rows+=1
        for name in names:inputs[(directory/name).relative_to(folder).as_posix()]=sha(directory/name)
    assert choices==8+8*len(variants) and summary_rows==2+2*len(variants)
    dump(target,dict(status='passed',training_ranking_rows_checked=ranking_rows,selected_choices_checked=choices,selected_summary_rows_checked=summary_rows,input_hashes=inputs,verifier_sha256=sha(Path(__file__)),scope='All saved rank maxima/tie choices and held-out selected aggregates rechecked. Does not independently recompute every outer-training query metric or undo development exposure.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',training_ranking_rows_checked=ranking_rows,selected_choices_checked=choices,selected_summary_rows_checked=summary_rows)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
