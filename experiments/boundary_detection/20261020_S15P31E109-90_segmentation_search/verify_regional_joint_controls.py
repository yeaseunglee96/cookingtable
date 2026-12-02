"""Full three-control array/metric/training replay against committed W41."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from search import HERE,sha,dump


def csv_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main(run):
    folder=HERE/'runs'/run;target=folder/'endpoint_replay_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());before=HERE/'runs'/protocol['config']['joint_endpoint_curve_source_run']
    assert json.loads((folder/'validation.json').read_text())['status']=='passed' and json.loads((before/'publication_validation.json').read_text())['status']=='passed'
    configs=json.loads((folder/'configurations.json').read_text())['configs'];old_configs=json.loads((before/'configurations.json').read_text())['configs']
    ids={key for key,spec in configs.items() if spec.get('representation') in ['legacy4','assignment4','joint75']};assert len(ids)==2016 and all(configs[key]==old_configs[key] for key in ids)
    def arrays(source):
        found={}
        with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line)
                if row['config_id'] in ids:
                    key=row['config_id'],row['video_id'];assert key not in found;found[key]=row['times_s']
        assert len(found)==64512;return found
    old=arrays(before);new=arrays(folder);assert old==new
    old_metrics={(r['config_id'],r['video_id']):r for r in csv_rows(before/'per_video_scores.csv') if r['config_id'] in ids};metrics=0
    for row in csv_rows(folder/'per_video_scores.csv'):
        if row['config_id'] not in ids:continue
        previous=old_metrics[row['config_id'],row['video_id']];assert set(previous)==set(row)
        for key,value in previous.items():
            if key in ['config_id','video_id','source_group']:assert value==row[key]
            else:assert math.isclose(float(value),float(row[key]),rel_tol=1e-10,abs_tol=1e-10)
        metrics+=1
    assert metrics==64512;training=0
    for fold in range(4):
        name=f'outer_fold_{fold}_selection_scores.csv';previous={(r['objective'],r['config_id']):r for r in csv_rows(before/name) if r['config_id'] in ids}
        for row in csv_rows(folder/name):
            if row['config_id'] not in ids:continue
            oldrow=previous[row['objective'],row['config_id']];assert set(oldrow)==set(row)
            for key,value in oldrow.items():
                if key not in ['objective','config_id']:assert math.isclose(float(value),float(row[key]),rel_tol=1e-10,abs_tol=1e-10)
            training+=1
    assert training==len(ids)*2*4
    def selected(source):
        rows=json.loads((source/'family_conditions/selected_by_fold.json').read_text());return {(r['variant'],r['objective'],r['fold']):(r['config_id'],r['development_selection_score']) for r in rows if r['variant'] in ['legacy4','assignment4','joint75']}
    assert selected(folder)==selected(before) and len(selected(folder))==24
    dump(target,dict(status='passed',shared_configurations=2016,prediction_arrays_exact=64512,validation_metric_rows_exact=metrics,training_aggregate_rows_exact=training,selected_choices_exact=24,
                     source_run=before.name,source_prediction_sha256=sha(before/'predictions.jsonl.gz'),new_prediction_sha256=sha(folder/'predictions.jsonl.gz'),verifier_sha256=sha(Path(__file__)),
                     scope='All same-factor activity/content/global-joint75 arrays and metrics,training aggregates and choices exactly replay W41. No independent final or joint-model performance claim.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',prediction_arrays_exact=64512,validation_metric_rows_exact=metrics,training_aggregate_rows_exact=training,selected_choices_exact=24)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
