"""Finite score consensus diagnostic on individually reviewed development labels."""
import argparse
import json
from pathlib import Path
import sys
import time
import traceback
import importlib.util

H = Path(__file__).resolve().parent
P = H.with_name('20261026_S15P31E109-193_reviewed_resume')
sys.path.insert(0, str(P))
_spec = importlib.util.spec_from_file_location('reviewed_consensus_core', P/'run.py')
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)
import numpy as np
from scipy.optimize import linear_sum_assignment


def independently_count(pred, ref, tol):
    # Dummy assignments permit unmatched nodes; feasible edges get reward large
    # enough that cardinality takes priority over total distance.
    if not pred or not ref:
        return [0, len(pred), len(ref)]
    d = np.abs(np.asarray(pred)[:, None] - np.asarray(ref)[None, :])
    reward = np.zeros((len(pred), len(ref) + len(pred)))
    reward[:, :len(ref)] = np.where(d <= tol, (min(len(pred), len(ref)) + 1) * (tol + 1) - d, -1)
    r, c = linear_sum_assignment(reward, maximize=True)
    tp = sum(int(y < len(ref) and d[x, y] <= tol) for x, y in zip(r, c))
    return [tp, len(pred) - tp, len(ref) - tp]


def main(out):
    start = time.perf_counter()
    core.dump(out / 'protocol.json', {
        'jira': 'S15P31E109-193', 'at': core.now(),
        'source_sha256': core.sha(__file__), 'loader_sha256': core.sha(core.__file__),
        'hypothesis': 'Agreement of normalized frozen TCN and MobileNet scores may suppress false positives while retaining recall.',
        'reference_policy': 'Only individual reviewed:true segments; fail closed on any unchecked segment in reused full-cohort cache.',
        'budget': '6 consensus candidates + 2 frozen controls, 6 leave-source-group-out folds; no fitting, decode, encoder or provider calls',
        'candidates': {'weights': [.25, .5, .75], 'operators': ['arithmetic', 'geometric']},
        'selection': 'Outer-fit clips only: precision >= frozen mobile fit precision and recall >= frozen mobile fit recall; choose largest F1 then precision, stable order. Fallback frozen mobile.',
        'threshold': 'Normalize each score by its previously frozen threshold; threshold1 and frozen mobile NMS, no new threshold search.',
        'exposure': 'Historically exposed, consistency-selected development16, 5 known URL groups plus all unknown sources combined. Not independent final evaluation.',
        'promotion': False, 'paid_calls': 0, 'final_test': False,
        'falsification': 'Pooled held-out F1 must improve with precision and recall both no lower than frozen mobile; otherwise no demonstrated benefit.'})
    items, frozen = core.load(out, True)
    selections = frozen['model_freeze']
    controls = {}
    archived = core.read(core.FROZEN / 'results.json')
    for method in ('baseline', 'mobile'):
        s = selections[method + '_selection']
        controls[method] = core.metric(items, method, s['threshold'], s['nms_s'])
        assert controls[method]['micro'] == archived[method]['micro']
        assert [r['predictions_s'] for r in controls[method]['per_clip']] == [r['predictions_s'] for r in archived[method]['per_clip']]
    nms = selections['mobile_selection']['nms_s']
    configs = [{'method': 'mobile'}] + [dict(method=op, weight=w) for op in ('arithmetic', 'geometric') for w in (.25, .5, .75)]
    scored = []
    for cfg in configs:
        rows = []
        for i in items:
            if cfg['method'] == 'mobile':
                v = i['mobile'] / selections['mobile_selection']['threshold']
            else:
                a = np.maximum(i['baseline'], 0) / selections['baseline_selection']['threshold']
                b = np.maximum(i['mobile'], 0) / selections['mobile_selection']['threshold']
                w = cfg['weight']
                v = w*a + (1-w)*b if cfg['method'] == 'arithmetic' else a**w * b**(1-w)
            rows.append({**i, 'consensus': v})
        scored.append(rows)
    core.dump(out / 'all_candidates.json', [dict(config=c, result=core.metric(s, 'consensus', 1., nms)) for c, s in zip(configs, scored)])
    folds = []; held_rows = []
    for group in sorted({i['group'] for i in items}):
        fit_ids = {i['id'] for i in items if i['group'] != group}
        held_ids = {i['id'] for i in items if i['group'] == group}
        assert not fit_ids & held_ids
        fit = [core.metric([i for i in rows if i['id'] in fit_ids], 'consensus', 1., nms) for rows in scored]
        base = fit[0]['micro']['3']
        feasible = [k for k, result in enumerate(fit) if result['micro']['3']['precision'] >= base['precision'] and result['micro']['3']['recall'] >= base['recall']]
        chosen = max(feasible, key=lambda k: (fit[k]['micro']['3']['f1'], fit[k]['micro']['3']['precision'], -k))
        held = core.metric([i for i in scored[chosen] if i['id'] in held_ids], 'consensus', 1., nms)
        held_rows.extend(held['per_clip'])
        folds.append({'group': group, 'fit_ids': sorted(fit_ids), 'held_ids': sorted(held_ids), 'selected': configs[chosen], 'fit_metrics': [r['micro'] for r in fit], 'held': held})
    assert sorted(r['id'] for r in held_rows) == sorted(i['id'] for i in items)
    totals = {str(t): [0, 0, 0] for t in (1, 3, 5)}
    verification = 0
    for r in held_rows:
        for tol in (1, 3, 5):
            counts = independently_count(r['predictions_s'], r['references_s'], tol)
            assert counts == [r['metrics'][str(tol)][k] for k in ('tp', 'fp', 'fn')]
            totals[str(tol)] = [a+b for a, b in zip(totals[str(tol)], counts)]
            verification += 1
    pooled = {t: core.NS['counts_metric'](*counts) for t, counts in totals.items()}
    base = controls['mobile']['micro']['3']; new = pooled['3']
    benefit = new['f1'] > base['f1'] and new['precision'] >= base['precision'] and new['recall'] >= base['recall']
    # Reload to verify original input identity and review state after evaluation.
    core.load(out / 'after', True)
    assert core.read(out/'input_checks.json') == core.read(out/'after/input_checks.json')
    result = {'at': core.now(), 'status': 'COMPLETE', 'reviewed_clips': len(items), 'groups': len(folds),
              'baseline': {k: v['micro'] for k, v in controls.items()}, 'pooled_held': pooled,
              'folds': folds, 'per_clip': held_rows, 'benefit_demonstrated': benefit,
              'elapsed_s': time.perf_counter()-start,
              'verification': {'independent_assignment_checks': verification, 'input_identities_unchanged': True,
                               'frozen_control_predictions_equal': True, 'media_decode': False, 'encoder_replay': False},
              'next_action': 'Inspect fold regressions and false positives before a new, separately frozen hypothesis; no operational replacement.'}
    core.dump(out / 'results.json', result)
    core.dump(out / 'completion.json', {k: result[k] for k in ('at','status','benefit_demonstrated','elapsed_s','verification')})
    print(json.dumps({k: result[k] for k in ('status','reviewed_clips','groups','baseline','pooled_held','benefit_demonstrated','elapsed_s')}, ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); args = ap.parse_args()
    if Path(args.run).name != args.run: raise ValueError('run must be one path component')
    out = H/'runs'/args.run
    out.mkdir(parents=True, exist_ok=False)
    try:
        main(out)
    except Exception:
        core.dump(out/'failure.json', {'at': core.now(), 'status':'FAILED', 'traceback':traceback.format_exc()})
        raise
