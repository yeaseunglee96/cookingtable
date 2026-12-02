"""Coordinator's independent checks; read-only outside coordination outputs."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def maximum_matching_count(predicted, references, tolerance):
    if not len(predicted) or not len(references):
        return 0
    # Independent rectangular assignment with binary weights, no greedy reuse.
    allowed = np.abs(np.subtract.outer(predicted, references)) <= tolerance
    a, b = linear_sum_assignment(allowed.astype(np.int32), maximize=True)
    return int(allowed[a, b].sum())


def metric(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=tp/(tp+fp) if tp+fp else 0.,
                recall=tp/(tp+fn) if tp+fn else 0.,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.)


def synthetic_matching_check():
    sys.path.insert(0, str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location('worker_evaluate', EXPERIMENT / 'evaluate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rng = np.random.default_rng(8421)
    checks = 0
    for _ in range(2000):
        # Include ties, empty arrays, close references and exact tolerance edges.
        p = np.sort(rng.integers(0, 80, rng.integers(0, 15)) / 4.)
        r = np.sort(rng.integers(0, 80, rng.integers(0, 15)) / 4.)
        for tolerance in (0., 1., 3.):
            pairs = module.match_boundaries(p, r, tolerance)
            expected = maximum_matching_count(p, r, tolerance)
            assert len(pairs) == expected, (p, r, tolerance, pairs, expected)
            checks += 1
    return dict(checks=checks, result='PASS', worker_evaluate_sha256=sha(EXPERIMENT/'evaluate.py'),
                basis='Independent scipy binary maximum assignment versus sorted greedy; synthetic only, no video score')


def verify_report(report, metas):
    assert report['reference_status'] == 'unreviewed_ai_only'
    totals = {str(t): np.zeros(3, dtype=np.int64) for t in (1, 3)}
    seen = set()
    for row in report['per_clip']:
        cid = row['id']
        assert cid not in seen and cid in metas
        seen.add(cid)
        meta = metas[cid]
        assert row['source_identity'] == meta['source_identity']
        unknown = meta['unknown_intervals_closed_s']
        expected_ref = sorted(set(float(t) for t in meta['boundary_times_s']
                                  if 0 < t < meta['duration_s'] and not any(a <= t <= b for a,b in unknown)))
        assert row['references_s'] == expected_ref, cid
        predicted = row['predictions_s']
        assert predicted == sorted(set(predicted))
        assert all(0 < t < meta['duration_s'] and not any(a <= t <= b for a,b in unknown)
                   for t in predicted), cid
        for tolerance in (1, 3):
            key = str(tolerance)
            tp = maximum_matching_count(predicted, expected_ref, tolerance)
            values = [tp, len(predicted)-tp, len(expected_ref)-tp]
            expected = metric(*values)
            actual = row['metrics'][key]
            for field, value in expected.items():
                assert abs(actual[field] - value) < 1e-12, (cid, tolerance, field)
            pairs = actual['pairs_s']
            assert len(pairs) == tp and len({a for a,b in pairs}) == tp and len({b for a,b in pairs}) == tp
            assert all(a in predicted and b in expected_ref and abs(a-b)<=tolerance for a,b in pairs)
            totals[key] += values
    assert seen == set(metas)
    for tolerance, counts in totals.items():
        expected = metric(*map(int, counts))
        for key, value in expected.items():
            assert abs(report['micro'][tolerance][key] - value) < 1e-12
    return len(seen)*2


def verify_run(run):
    dataset = read(EXPERIMENT/'data/dataset.json')
    selection = read(run/'selection.json')
    validation = read(run/'validation_results.json')
    assert selection['dataset_sha256'] == sha(EXPERIMENT/'data/dataset.json')
    counts = 0
    validation_metas = {v['id']:v for v in dataset['videos'] if v['split']=='validation'}
    for name, report in validation.items():
        counts += verify_report(report['best'], validation_metas)
        best = max(report['sweep'], key=lambda r:(r['micro']['1']['f1'], -r['micro']['1']['fp'], r['threshold']))
        assert best['threshold'] == report['best']['threshold']
        frozen = selection['models'].get(name, selection['baselines'].get(name))
        assert frozen['threshold'] == best['threshold']
    chosen = max(selection['models'], key=lambda name:(validation[name]['best']['micro']['1']['f1'],
                  -validation[name]['best']['micro']['1']['fp'], selection['models'][name]['threshold']))
    assert chosen == selection['selected_model']
    test_path = run/'test_results.json'
    if test_path.exists():
        test = read(test_path)
        assert test['selection_sha256'] == sha(run/'selection.json')
        test_metas = {v['id']:v for v in dataset['videos'] if v['split']=='test'}
        for name, report in test['results'].items():
            counts += verify_report(report, test_metas)
            frozen = selection['models'].get(name, selection['baselines'].get(name))
            assert report['threshold'] == frozen['threshold']
    return dict(result='PASS', independently_checked_clip_tolerance_rows=counts,
                test_present=test_path.exists(), selection_sha256=sha(run/'selection.json'),
                limitation='Validates arithmetic and recorded references, not correctness of AI labels or calibration')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path)
    args = parser.parse_args()
    result = {'synthetic': synthetic_matching_check()}
    if args.run:
        result['run'] = verify_run(args.run)
    (HERE/'evaluation_verification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
