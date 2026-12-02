"""Independent candidate reconstruction and Hungarian verification; imports no runner."""
import argparse
import csv
import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
B = HERE.parent
ROOT = HERE.parents[3]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def ordering(values, paired):
    # Separate implementation of the frozen selector definition, no AST/import reuse.
    interior = list(range(1, len(values) - 1))
    key = lambda i: (-float(values[i]), i)
    peaks = sorted([i for i in interior if values[i] >= values[i-1] and values[i] > values[i+1]], key=key)
    centers = peaks + sorted(interior, key=key)
    sequence = [j for i in centers for j in ((i-1, i+1) if paired else (i,))]
    if paired:
        sequence.extend(range(len(values)))
    return list(dict.fromkeys(sequence))


def assignment(gt, candidates, tol):
    # Rectangular Hungarian assignment, with an unmatched dummy for every GT.
    # A lost match costs more than the largest possible total valid distance.
    n, m = len(gt), len(candidates)
    if not n or not m:
        return 0, 0.0
    distance = np.abs(np.asarray(gt)[:, None] - np.asarray(candidates)[None, :])
    penalty = (min(n, m) + 1) * (tol + 1)
    cost = np.full((n, m+n), penalty, dtype=float)
    cost[:, :m] = np.where(distance <= tol, distance, penalty * 2)
    rr, cc = linear_sum_assignment(cost)
    pairs = [(r,c) for r,c in zip(rr,cc) if c < m and distance[r,c] <= tol]
    return len(pairs), sum(float(distance[r,c]) for r,c in pairs)


def main(run):
    out = HERE / f'{run}_independent_validation.json'
    assert not out.exists(), 'Do not overwrite validation evidence'
    proto = load(HERE/'protocol.json')
    assert sha(HERE/'cohort.json') == proto['cohort_sha256']
    assert sha(HERE/'input_audit.json') == proto['input_audit_sha256']
    videos = load(HERE/'cohort.json')['videos']
    execution = B/'runs'/run
    receipt = load(execution/'execution_receipt.json')
    assert receipt['status'] == 'completed' and receipt['contract_sha256'] == sha(HERE/'protocol.json')
    for name, expected in receipt['outputs'].items():
        assert sha(execution/name) == expected, name
    candidates = load(execution/'candidates.json')
    model_rows = 0
    reconstructed = 0
    for source in proto['score_sources']:
        score_path = ROOT/source['path']
        assert sha(score_path) == source['sha256']
        source_proto_path = ROOT/source['protocol_path']
        assert sha(source_proto_path) == source['protocol_sha256']
        source_proto = load(source_proto_path)
        s91 = ROOT/'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
        features = {}
        for ref in source_proto['feature_receipts']:
            p = s91/ref['path']
            assert sha(p) == ref['sha256']
            features.update(load(p))
        with np.load(score_path, allow_pickle=False) as z:
            for video in videos:
                vid = video['id']
                original = ROOT/features[vid]['source']
                assert sha(original) == features[vid]['sha256']
                assert features[vid]['oid'] == video['oid']
                with np.load(original, allow_pickle=False) as feature:
                    times = feature['times'].copy()
                score = z[vid]
                assert len(times) == len(score) and np.isfinite(score).all()
                assert np.allclose(np.diff(times), .5) and np.all(np.diff(times)>0)
                for adapter in proto['selectors']:
                    method = source['name']+'__'+adapter
                    indices = ordering(score, paired=adapter == 'native_observation_times')
                    valid = [i for i in indices if 0 < times[i] < video['duration_s']]
                    for rate in proto['rates_per_minute']:
                        requested = round(rate*video['duration_s']/60)
                        wanted = sorted(float(times[i]) for i in valid[:requested])
                        got = candidates[method][vid][str(rate)]
                        assert got == wanted, (method, vid, rate, 'candidate reconstruction')
                        assert len(set(got)) == len(got) <= requested
                        reconstructed += 1
    # Baseline candidates must be unchanged frozen inputs, not reselected outputs.
    for v in videos:
        raw = subprocess.check_output(['git','-C',str(ROOT),'show',proto['pinned_baseline_commit']+':'+v['baseline_candidate_path']])
        assert hashlib.sha256(raw).hexdigest() == v['baseline_candidate_sha256']
        baseline = json.loads(raw)
        for method in proto['baseline_methods']:
            for rate in proto['rates_per_minute']:
                assert candidates[method][v['id']][str(rate)] == baseline['methods'][method][str(rate)]
    summary = load(execution/'summary.json')
    detail = list(csv.DictReader((execution/'per_video.csv').open(encoding='utf-8-sig', newline='')))
    keyed = {(r['method'],int(r['budget_per_min']),float(r['tolerance_s']),r['video_id']):r for r in detail}
    assert len(keyed) == len(detail) == 15*3*4*32
    assert len(summary) == 15*3*4
    conditions = 0
    for row in summary:
        method, rate, tol = row['method'],row['budget_per_min'],row['tolerance_s']
        tp_total = predicted_total = 0
        error_total, f1s = 0.0, []
        for video in videos:
            pred = candidates[method][video['id']][str(rate)]
            n = len(video['boundaries'])
            tp, error = assignment(video['boundaries'],pred,tol)
            observed = keyed[method,rate,tol,video['video_id']]
            assert int(observed['found']) == tp and int(observed['candidates']) == len(pred)
            assert int(observed['labels']) == n
            assert int(observed['target_candidates']) == round(rate*video['duration_s']/60)
            f1 = 2*tp/(n+len(pred)) if n+len(pred) else 0.0
            assert abs(float(observed['f1'])-f1)<1e-10
            assert abs(float(observed['precision'])-(tp/len(pred) if pred else 0))<1e-10
            assert abs(float(observed['recall'])-(tp/n if n else 0))<1e-10
            if tp:
                assert abs(float(observed['matched_mae_s'])-error/tp)<1e-8
            else:
                assert observed['matched_mae_s'] in ('','None')
            f1s.append(f1); tp_total+=tp; predicted_total+=len(pred); error_total+=error
            conditions+=1
        assert row['found']==tp_total and row['labels']==419 and row['candidates']==predicted_total and row['videos']==32
        assert abs(row['precision']-tp_total/predicted_total)<1e-10
        assert abs(row['recall']-tp_total/419)<1e-10
        assert abs(row['f1']-2*tp_total/(419+predicted_total))<1e-10
        assert abs(row['macro_f1']-np.mean(f1s))<1e-10
        if tp_total:
            assert abs(row['matched_mae_s']-error_total/tp_total)<1e-8
    result = dict(jira='S15P31E109-105',status='passed',verified_utc=datetime.now(timezone.utc).isoformat(),
                  run=run, contract_sha256=sha(HERE/'protocol.json'),execution_receipt_sha256=sha(execution/'execution_receipt.json'),
                  verifier_sha256=sha(Path(__file__)),numpy=np.__version__,scipy=scipy.__version__,python=platform.python_version(),
                  independent_selector_candidate_lists=reconstructed,independent_matching_conditions=conditions,
                  summary_rows=len(summary),per_video_rows=len(detail),algorithm='independently coded selector + rectangular Hungarian with unmatched dummies; no runner imports',
                  original_inputs_mutated=False,training=False,api_calls=0)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    args=p.parse_args()
    assert args.run.replace('_','').replace('-','').isalnum()
    main(args.run)
