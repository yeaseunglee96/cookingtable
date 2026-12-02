"""Posthoc fixed-parameter transfer of saved one-way choices;no new detector outputs."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess
import time
import networkx as nx
from search import HERE,ROOT,sha,dump,table,aggregate,config_id
from verify_interval_matching import verify as verify_intervals


def main(run):
    root=HERE/'runs'/run;out=root/'matched_transfer';out.mkdir(exist_ok=False);start=time.perf_counter()
    assert json.loads((root/'selection_consistency_validation.json').read_text())['status']=='passed'
    assert json.loads((root/'reciprocal_prediction_validation.json').read_text())['status']=='passed'
    protocol=json.loads((root/'protocol.json').read_text());items={r['id']:r for r in protocol['inputs']}
    configs=json.loads((root/'configurations.json').read_text())['configs']
    choices=[r for r in json.loads((root/'family_conditions/selected_by_fold.json').read_text()) if r['variant']=='one_way'];assert len(choices)==8
    with (root/'per_video_scores.csv').open(encoding='utf-8-sig',newline='') as stream:raw=list(csv.DictReader(stream))
    textual={'config_id','video_id','source_group'}
    raw={(r['config_id'],r['video_id']):{k:v if k in textual else float(v) for k,v in r.items()} for r in raw};assert len(raw)==87616
    selected=[];rows=[]
    for choice in choices:
        assert choice['configuration']['method']=='one_way'
        for method in ['reverse1','reverse3','reverse7']:
            spec=dict(choice['configuration'],method=method);ident=config_id(spec);assert configs[ident]==spec
            held=[dict(policy=method+'/'+choice['objective'],variant=method,objective=choice['objective'],**raw[ident,vid]) for vid in items if protocol['fold_by_video'][vid]==choice['fold']]
            assert all(r['fold']==choice['fold'] for r in held)
            selected.append(dict(policy=method+'/'+choice['objective'],variant=method,objective=choice['objective'],fold=choice['fold'],
                config_id=ident,configuration=spec,source_one_way_config_id=choice['config_id'],validation=aggregate(held)))
            rows+=held
    assert len(selected)==24 and len(rows)==192
    wanted={(r['config_id'],r['video_id']) for r in rows};predictions={}
    with gzip.open(root/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:predictions[key]=r['times_s']
    assert set(predictions)==wanted
    for row in rows:
        pred=predictions[row['config_id'],row['video_id']];truth=[r['time_s'] for r in items[row['video_id']]['boundaries']];g=nx.Graph()
        for p,t in enumerate(pred):
            for j,ref in enumerate(truth):
                if abs(t-ref)<=1+1e-9:g.add_edge(('p',p),('g',j))
        tp=len(nx.max_weight_matching(g,maxcardinality=True))
        expected=dict(tp=tp,fp=len(pred)-tp,fn=len(truth)-tp,n_pred=len(pred),n_ref=len(truth),
            precision=tp/len(pred) if pred else 0.,recall=tp/len(truth),f1=2*tp/(len(pred)+len(truth)))
        assert all(abs(row[k]-v)<=1e-12 for k,v in expected.items())
    derived=dict(protocol);derived['derived_saved_parameter_transfer']=dict(source_run=run,source_variant='one_way',
        rule='Keep each outer-training-selected one-way window/negative mode/mixture/floor/spacing/cap;replace only method with reverse1/3/7. No new selection or score generation.',
        posthoc=True,not_independent_experiment=True)
    dump(out/'protocol.json',derived);dump(out/'selected_by_fold.json',selected);table(out/'crossfit_per_video_scores.csv',rows)
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for (ident,vid),times in sorted(predictions.items()):stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=times),separators=(',',':'))+'\n')
    summary=[dict(policy=policy,**aggregate([r for r in rows if r['policy']==policy])) for policy in sorted({r['policy'] for r in rows})];dump(out/'summary.json',summary)
    verify_intervals(out)
    baseline={r['policy']:r for r in json.loads((root/'family_conditions/summary.json').read_text())}
    lines=['# Fixed-parameter reverse-support transfer (posthoc)','',
        'This separates score filtering from operating-point reselection. Each outer fold retains the original one-way-selected window,negative mode,mixture,floor,spacing and cap;only the reverse-support method changes. All predictions were already saved by W53. No new metric-based configuration choice,new inference or GT edits. This descriptive posthoc analysis is not an independent experiment.', '',
        '| Method / source objective | TP | FP | F1 fixed parameters | Same-policy IoU fixed parameters | F1 after per-condition reselection | IoU after reselection |','|---|---:|---:|---:|---:|---:|---:|']
    for r in summary:
        reselected=baseline[r['policy']];lines.append(f"| {r['policy']} | {r['tp']} | {r['fp']} | {100*r['f1']:.2f}% | {100*r['gt_matched_miou_macro_video']:.2f}% | {100*reselected['f1']:.2f}% | {100*reselected['gt_matched_miou_macro_video']:.2f}% |")
    lines+=['','Every192transferred metric row received independent NetworkX boundary matching/scalar P/R/F1 and interval overlap checks. Transfer-policy utility optima were not independently replayed here;all original87616outputs already passed candidate/positive utility/spacing/cap constraints. The original one-way choices were verified against stored training ranks. Repeated development exposure remains.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    names=['report_reciprocal_transfer.py','verify_interval_matching.py','search.py']
    dump(out/'receipt.json',dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},input_hashes={n:sha(root/n) for n in ['protocol.json','configurations.json','per_video_scores.csv','predictions.jsonl.gz','selection_consistency_validation.json','family_conditions/selected_by_fold.json','family_conditions/summary.json']},
        choices_transferred=24,selected_metric_rows_checked=192,policies=6,unique_saved_prediction_rows=len(predictions),
        outputs={n:sha(out/n) for n in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz','summary.json','independent_interval_validation.json','report.md']},
        seconds=time.perf_counter()-start,posthoc=True,model_calls=0,paid_calls=0,new_detector_predictions=0))
    print(json.dumps(dict(status='passed',rows=192,choices=24,policies=6)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
