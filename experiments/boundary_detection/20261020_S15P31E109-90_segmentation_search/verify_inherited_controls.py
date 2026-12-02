"""Exact64 inherited arrays/metric rows and16 original training aggregates."""
import argparse
import csv
import gzip
import json
from pathlib import Path
from search import HERE,sha,dump


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main(run_name):
    new=HERE/'runs'/run_name;protocol=json.loads((new/'protocol.json').read_text());old=HERE/'runs'/protocol['config']['source_semantic_run']
    assert json.loads((new/'validation.json').read_text())['status']=='passed'
    target=new/'inherited_control_validation.json';assert not target.exists()
    selected={(r['fold'],r['objective']):r for r in json.loads((old/'selected_by_fold.json').read_text())}
    configs=json.loads((new/'configurations.json').read_text())['configs'];controls={key:r for key,r in configs.items() if r['family']=='inherited'};assert len(controls)==2
    cv={(r['objective'],r['video_id']):r for r in read(old/'crossfit_per_video_scores.csv')};wanted={(r['config_id'],r['video_id']) for r in cv.values()};saved={}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);key=row['config_id'],row['video_id']
            if key in wanted:assert key not in saved;saved[key]=row['times_s']
    assert set(saved)==wanted
    checked=set()
    with gzip.open(new/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line)
            if row['config_id'] not in controls:continue
            policy=controls[row['config_id']]['base_policy'];key=policy,row['video_id'];previous=cv[key]
            assert row['times_s']==saved[previous['config_id'],previous['video_id']] and key not in checked;checked.add(key)
    assert checked==set(cv) and len(checked)==64
    numerical=['tp','fp','fn','n_pred','n_ref','f1','precision','recall','gt_matched_miou','symmetric_matched_iou','iou_sum','n_gt_segments','n_pred_segments']
    rows=[r for r in read(new/'per_video_scores.csv') if r['config_id'] in controls];assert len(rows)==64
    for row in rows:
        previous=cv[controls[row['config_id']]['base_policy'],row['video_id']]
        for field in numerical:
            if field in previous:assert float(row[field])==float(previous[field]),(row['video_id'],field)
    count=0;hashes={}
    for fold in range(4):
        name=f'outer_fold_{fold}_selection_scores.csv';before={(r['objective'],r['config_id']):r for r in read(old.parent/name)}
        after={(r['objective'],r['config_id']):r for r in read(new/name) if r['config_id'] in controls}
        assert len(after)==4
        for (objective,ident),row in after.items():
            source_id=selected[fold,controls[ident]['base_policy']]['config_id'];previous=before[objective,source_id]
            assert {k:v for k,v in row.items() if k!='config_id'}=={k:v for k,v in previous.items() if k!='config_id'};count+=1
        hashes[name]=dict(old_sha256=sha(old.parent/name),new_sha256=sha(new/name))
    assert count==16
    result=dict(status='passed',selected_arrays_exact=64,validation_metric_rows_exact=64,outer_training_metric_rows_exact=16,
        old_prediction_sha256=sha(old/'predictions.jsonl.gz'),new_prediction_sha256=sha(new/'predictions.jsonl.gz'),selection_hashes=hashes,
        verifier_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0,
        scope='Two inherited policies only,not55296 old whole-grid arrays. Exact resolved validation arrays/metrics and original outer-training aggregate fields.')
    dump(target,result);print(json.dumps({k:v for k,v in result.items() if k!='selection_hashes'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_name');main(parser.parse_args().run_name)
