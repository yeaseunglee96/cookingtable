"""Finish only saved transfer validation/report after a preserved policy-key schema failure."""
import argparse
import csv
import gzip
import json
import subprocess
import time
import networkx as nx
from search import HERE,ROOT,sha,dump
from verify_interval_matching import verify as verify_intervals


def main(run):
    root=HERE/'runs'/run;folder=root/'matched_transfer';audit=folder/'interval_audit'
    failure=json.loads((folder/'failure.json').read_text());assert failure['status']=='failed_interval_adapter_schema_partial_outputs_preserved'
    assert all(sha(folder/n)==h for n,h in failure['preserved_partial_hashes'].items())
    assert not audit.exists() and not (folder/'receipt.json').exists() and not (folder/'report.md').exists()
    start=time.perf_counter();commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    protocol=json.loads((folder/'protocol.json').read_text());items={r['id']:r for r in protocol['inputs']}
    with (folder/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
    assert len(rows)==192 and len({(r['policy'],r['video_id']) for r in rows})==192
    predictions={}
    with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id'];assert key not in predictions;predictions[key]=r['times_s']
    for row in rows:
        pred=predictions[row['config_id'],row['video_id']];truth=[r['time_s'] for r in items[row['video_id']]['boundaries']];graph=nx.Graph()
        for p,t in enumerate(pred):
            for g,ref in enumerate(truth):
                if abs(t-ref)<=1+1e-9:graph.add_edge(('p',p),('g',g))
        tp=len(nx.max_weight_matching(graph,maxcardinality=True));expected=dict(tp=tp,fp=len(pred)-tp,fn=len(truth)-tp,n_pred=len(pred),n_ref=len(truth),
            precision=tp/len(pred) if pred else 0.,recall=tp/len(truth),f1=2*tp/(len(pred)+len(truth)))
        assert all(abs(float(row[k])-v)<=1e-12 for k,v in expected.items())
    audit.mkdir();dump(audit/'protocol.json',protocol)
    (audit/'crossfit_per_video_scores.csv').write_bytes((folder/'crossfit_per_video_scores.csv').read_bytes())
    with gzip.open(audit/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(dict(policy=row['policy'],config_id=row['config_id'],video_id=row['video_id'],times_s=predictions[row['config_id'],row['video_id']]),separators=(',',':'))+'\n')
    verify_intervals(audit)
    summary=json.loads((folder/'summary.json').read_text());assert len(summary)==6
    baseline={r['policy']:r for r in json.loads((root/'family_conditions/summary.json').read_text())}
    lines=['# Fixed-parameter reverse-support transfer (posthoc)','',
        'Retain each outer-training-selected one-way window,negative mode,mixture,floor,spacing and cap;change only reverse-support method. All predictions were previously saved in W53. No new selection,detector output,GT edit or inference. Same-cohort descriptive analysis,not an independent experiment.', '',
        '| Method / source objective | TP | FP | F1 fixed parameters | Same-policy IoU fixed parameters | F1 after reselection | IoU after reselection |','|---|---:|---:|---:|---:|---:|---:|']
    for r in summary:
        selected=baseline[r['policy']];lines.append(f"| {r['policy']} | {r['tp']} | {r['fp']} | {100*r['f1']:.2f}% | {100*r['gt_matched_miou_macro_video']:.2f}% | {100*selected['f1']:.2f}% | {100*selected['gt_matched_miou_macro_video']:.2f}% |")
    lines+=['','The first exporter omitted policy keys required by the interval verifier. Its original partial outputs,error logs and hashes are preserved. This completion creates a separate policy-keyed interval-audit copy;original numeric rows/prediction arrays remain byte-identical.192boundary/scalar rows were rechecked,then192interval rows independently checked. Utility optima were not independently replayed for these transfer policies;all original87616outputs already passed candidate/positive-utility/spacing/cap constraints.','']
    (folder/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    assert all(sha(folder/n)==h for n,h in failure['preserved_partial_hashes'].items())
    outputs=['report.md','interval_audit/protocol.json','interval_audit/crossfit_per_video_scores.csv','interval_audit/predictions.jsonl.gz','interval_audit/independent_interval_validation.json']
    dump(folder/'receipt.json',dict(status='passed',execution_code_commit=commit,source_hashes={n:sha(HERE/n) for n in ['finish_reciprocal_transfer.py','verify_interval_matching.py']},
        original_failure_sha256=sha(folder/'failure.json'),original_partial_hashes=failure['preserved_partial_hashes'],
        choices_transferred=24,selected_boundary_rows_checked=192,selected_interval_rows_checked=192,policies=6,
        policy_keyed_audit_prediction_rows=192,original_numeric_bytes_unchanged=True,outputs={n:sha(folder/n) for n in outputs},
        seconds=time.perf_counter()-start,posthoc=True,new_detector_predictions=0,paid_calls=0,scope='Saved fixed-parameter transfer only;policy-key schema adapter repaired in separate validation copy. Original failed export preserved;no benchmark restart.'))
    print(json.dumps(dict(status='passed',boundary_rows=192,interval_rows=192,original_bytes_unchanged=True)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
