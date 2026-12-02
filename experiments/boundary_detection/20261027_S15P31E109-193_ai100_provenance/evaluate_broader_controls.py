"""Frozen development evaluation; timing controls never consult reference times."""
import ast
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import time
import numpy as np
from audit_candidate_support import matching

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[3]
REPO = WORKSPACE / 'S15P31E109'
FROZEN = REPO / 'experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'
OUT = HERE / 'runs/broader-dev14-controls1'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def write(p, obj):
    with p.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    protocol = read(OUT / 'protocol.json')
    assert not (OUT / 'results.json').exists(), 'Immutable completed run'
    evaluator = FROZEN / 'source/05_ai50_evaluate.py'
    assert sha(evaluator) == protocol['evaluator_sha256']
    assert sha(FROZEN / 'results.json') == protocol['source_results_sha256']
    tree = ast.parse(evaluator.read_text(encoding='utf-8-sig'))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in ('match_boundaries', 'counts_metric')]
    namespace = {}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(evaluator), 'exec'), namespace)
    pairs = namespace['match_boundaries']
    metric = namespace['counts_metric']
    # This addendum is frozen before reading predictions/results, not fitted to outputs.
    write(OUT / 'controls-policy.json', {
        'created_at': datetime.now(timezone.utc).isoformat(), 'code_sha256': sha(Path(__file__)),
        'short_boundary_policy': 'Reference boundaries adjacent to any original annotation segment <=3s; exact intersection with frozen eligible references; deterministic frozen matching, not semantic quality.',
        'uniform_indices': 'floor((i+1)*(N+1)/(K+1))-1, i=0..K-1, sorted eligible interior original timestamps',
        'random_generator': 'numpy.default_rng(seed), choice without replacement; same seed per video; seeds 0..99 all reported',
        'timing_scope': 'Read/hash cached arrays, annotation parsing, control selection and evaluation only; excludes original decode/encoder/API/transport.',
        'calls': 0, 'new_decode': 0, 'new_fit': 0,
    })
    start = time.perf_counter()
    source = read(FROZEN / 'results.json')
    maps = {m: {r['id']: r for r in source[m]['per_clip']} for m in ('baseline', 'mobile')}
    methods = ('baseline', 'mobile', 'uniform', *(f'random_{s:02d}' for s in range(100)))
    total = {m: {str(t): [0, 0, 0] for t in (1, 3, 5)} for m in methods}
    rows = []
    checks = 0
    for item in protocol['inventory']:
        vid = item['id']
        annotation = REPO / item['annotation_relative_path']
        feature = FROZEN / 'features' / (vid + '.npz')
        assert sha(annotation) == item['annotation_sha256']
        assert sha(feature) == item['feature_sha256']
        segments = list(csv.DictReader(io.StringIO(annotation.read_text(encoding='utf-8-sig'))))
        short_edges = {float(r[k]) for r in segments if float(r['end_s'])-float(r['start_s']) <= 3
                       for k in ('start_s', 'end_s')}
        refs = maps['mobile'][vid]['references_s']
        assert refs == maps['baseline'][vid]['references_s'] and len(refs) == item['references']
        short = [r for r in refs if any(abs(r-s) < 1e-7 for s in short_edges)]
        with np.load(feature) as arrays:
            times = arrays['timestamps_s']
            mask = arrays['evaluation_mask'].astype(bool) & arrays['difference_valid'].astype(bool)
            grid = times[mask & (times > 0) & (times < item['duration_s'])]
        assert np.all(np.diff(grid) > 0)
        k = len(maps['mobile'][vid]['predictions_s'])
        assert 0 <= k <= len(grid)
        idx = np.floor((np.arange(k)+1)*(len(grid)+1)/(k+1)).astype(int)-1
        assert len(set(idx)) == k
        predictions = {m: maps[m][vid]['predictions_s'] for m in ('baseline', 'mobile')}
        predictions['uniform'] = grid[idx].tolist()
        for seed in range(100):
            predictions[f'random_{seed:02d}'] = sorted(np.random.default_rng(seed).choice(grid, k, replace=False).tolist())
        scored = {}
        for m, pred in predictions.items():
            scores = {}
            for t in (1, 3, 5):
                assigned = pairs(pred, refs, t)
                tp = len(assigned)
                assert matching(pred, refs, t) == tp
                checks += 1
                c = metric(tp, len(pred)-tp, len(refs)-tp)
                if m in ('baseline', 'mobile'):
                    assert all(c[key] == maps[m][vid]['metrics'][str(t)][key] for key in c)
                matched_refs = {r for _, r in assigned}
                missed = [r for r in refs if r not in matched_refs]
                scores[str(t)] = {**c, 'short_missed': sum(r not in matched_refs for r in short)}
                if m in ('baseline', 'mobile', 'uniform'):
                    scores[str(t)]['missed_reference_s'] = missed
                for i, key in enumerate(('tp', 'fp', 'fn')):
                    total[m][str(t)][i] += c[key]
            scored[m] = {'prediction_count': len(pred), 'metrics': scores}
            if m in ('baseline', 'mobile', 'uniform'):
                scored[m]['predictions_s'] = pred
        rows.append({'id': vid, 'source_sha256': item['video_sha256'], 'reference_count': len(refs),
                     'short_reference_count': len(short), 'eligible_grid_count': len(grid), 'methods': scored})
    micro = {m: {t: metric(*c) for t, c in ts.items()} for m, ts in total.items()}
    distribution = {}
    for t in ('1', '3', '5'):
        values = [micro[f'random_{s:02d}'][t]['f1'] for s in range(100)]
        distribution[t] = {'seeds': list(range(100)), 'f1_each_seed': values,
                           'quantiles_p0_p5_p25_p50_p75_p95_p100': np.quantile(values, [0,.05,.25,.5,.75,.95,1]).tolist(),
                           'mean': float(np.mean(values)), 'std': float(np.std(values)),
                           'mobile_exceeds_seed_count': sum(micro['mobile'][t]['f1'] > v for v in values)}
    result = {'created_at': datetime.now(timezone.utc).isoformat(), 'protocol_sha256': sha(OUT/'protocol.json'),
              'policy_sha256': sha(OUT/'controls-policy.json'), 'videos': len(rows),
              'reference_count': sum(r['reference_count'] for r in rows), 'per_video': rows,
              'micro': micro, 'random_distribution': distribution, 'independent_matching_checks': checks,
              'new_model_calls': 0, 'new_decodes': 0, 'usage': None,
              'elapsed_s': time.perf_counter()-start,
              'limitation': 'Historically exposed human development; random timing diagnostic is not semantic quality or independent final performance. Controls matched mobile count, not baseline count. No contextual predictions yet on these 14.'}
    encoded = json.dumps(result, ensure_ascii=False, indent=2).encode('utf-8')
    assert len(encoded) < protocol['writing_budget_bytes']
    write(OUT/'results.json', result)
    print(json.dumps({'videos':len(rows), 'references':result['reference_count'], 'primary': {m:micro[m]['3'] for m in ('baseline','mobile','uniform')},
                      'random3':distribution['3'], 'elapsed_s':result['elapsed_s'], 'checks':checks, 'bytes':len(encoded)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
