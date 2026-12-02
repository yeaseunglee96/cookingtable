"""Independent ordered matching DP and immutable input/output audits."""
import argparse
import csv
import json
import math
from pathlib import Path
import numpy as np
from prepare import HERE, ROOT, sha, dump


def ordered_match(pred, refs, tolerance):
    """Maximum matches, then minimum error, by ordered sequence alignment.

    An optimal 1D absolute-distance matching has a noncrossing solution.
    Independent from the runner's augmented Hungarian assignment.
    """
    pred,refs=sorted(pred),sorted(refs)
    previous=[(0,0.)]*(len(pred)+1)
    def better(a,b):
        return a if a[0]>b[0] or (a[0]==b[0] and a[1]<=b[1]) else b
    for ref in refs:
        current=[(0,0.)]
        for j,p in enumerate(pred,1):
            best=better(previous[j],current[-1])
            error=abs(ref-p)
            if error<=tolerance+1e-9:
                prior=previous[j-1]
                best=better(best,(prior[0]+1,prior[1]+error))
            current.append(best)
        previous=current
    return previous[-1]


def main(run_id):
    out=HERE/'runs'/run_id
    p=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    predictions=json.loads((out/'predictions.json').read_text(encoding='utf-8'))
    inputs={i['id']:i for i in p['inputs']}
    rows=list(csv.DictReader((out/'per_video_scores.csv').open(encoding='utf-8-sig')))
    checked=0
    for row in rows:
        item=inputs[row['video_id']]
        pred=predictions[item['id']][row['method']][row['budget_per_minute']]
        refs=[b['time_s'] for b in item['boundaries']]
        tp,error=ordered_match(pred,refs,float(row['tolerance_s']))
        assert tp==int(row['tp']) and math.isclose(error,float(row['matched_absolute_error_sum_s']),abs_tol=1e-7)
        assert int(row['fp'])==len(pred)-tp and int(row['fn'])==len(refs)-tp
        assert len(pred)<=math.ceil(item['duration_s']*int(row['budget_per_minute'])/60)
        checked+=1
    old=ROOT/p['config']['reference_run']
    assert sha(old/'protocol.json')==p['historical_protocol_sha256']
    assert sha(old/'predictions.json')==p['historical_predictions_sha256']
    old_rows=list(csv.DictReader((old/'aggregate_scores.csv').open(encoding='utf-8-sig')))
    prior={(r['method'],int(r['budget_per_minute']),float(r['tolerance_s'])):r for r in old_rows if r['tolerance_s']!='adaptive'}
    aggregate=list(csv.DictReader((out/'aggregate_scores.csv').open(encoding='utf-8-sig')))
    replay_checks=0
    for row in aggregate:
        if row['method'] not in p['config']['baseline_methods']:
            continue
        original=prior[(row['method'],int(row['budget_per_minute']),float(row['tolerance_s']))]
        for key in ('tp','fp','fn','n_pred','n_ref','precision','recall','f1'):
            assert math.isclose(float(row[key]),float(original[key]),abs_tol=1e-12),(row['method'],key)
        replay_checks+=1
    receipts=json.loads((out/'feature_receipts.json').read_text(encoding='utf-8'))
    for ident,record in receipts.items():
        cache=ROOT/record['path']
        assert sha(cache)==record['sha256']
        arrays=dict(np.load(cache))
        x=arrays['dino_mean']
        assert x.shape==(len(arrays['times']),768) and np.isfinite(x).all()
        assert np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-5)
        assert np.array_equal(arrays['times'],np.arange(len(x))/2)
    assert sha(ROOT/'Dataset/manifest.csv')==p['manifest_sha256']
    manifest={r['oid'].split(':')[-1]:r for r in csv.DictReader((ROOT/'Dataset/manifest.csv').open(encoding='utf-8-sig'))}
    for item in inputs.values():
        assert sha(ROOT/item['label'])==item['label_sha256']
        current=manifest[item['video_sha256']]
        assert sha(ROOT/current['review_path'])==item['review_sha256']
        assert sha(ROOT/current['audit_path'])==item['audit_sha256']
    checks=dict(status='passed',independent_match_algorithm='Ordered sequence DP: maximum cardinality then minimum absolute error',
                conditions_checked=checked,expected_conditions=32*10*4*4,baseline_aggregate_replay_checks=replay_checks,
                feature_hashes_and_norms_checked=len(receipts),label_hashes_checked=len(inputs),
                review_hashes_checked=len(inputs),audit_hashes_checked=len(inputs),manifest_unchanged=True,
                historical_protocol_unchanged=True,historical_predictions_unchanged=True)
    assert checked==32*10*4*4 and replay_checks==80 and len(receipts)==32
    dump(out/'independent_validation.json',checks)
    print(json.dumps(checks),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--run-id',required=True)
    main(parser.parse_args().run_id)
