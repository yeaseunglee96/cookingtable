"""Read-only fixed-dev candidate coverage, distinct from one-to-one event recall.

No threshold search, new prediction producer, decoding, model invocation or fit.
Union is an unranked diagnostic pool with a larger budget, never an adoption.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
METHODS = ('baseline', 'mobile', 'hsv_topK', 'rgb_mad',
           'illumination_centered_mad', 'gray_gradient_mad')
VIDEOS = ('sha256-dccab305e722', 'sha256-714664eea0a8', 'sha256-cb17d5707819')


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def dump(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def matching(predictions, references, tolerance):
    """Independent maximum-cardinality bipartite matching; no assignment claims."""
    assigned = {}

    def visit(i, seen):
        for j, ref in enumerate(references):
            if j in seen or abs(predictions[i] - ref) > tolerance:
                continue
            seen.add(j)
            if j not in assigned or visit(assigned[j], seen):
                assigned[j] = i
                return True
        return False

    return sum(visit(i, set()) for i in range(len(predictions)))


def sorted_matching(predictions, references, tolerance):
    """Second cardinality calculation on equal-radius sorted 1-D intervals."""
    p, r = sorted(predictions), sorted(references)
    i = j = count = 0
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tolerance:
            i += 1
        elif r[j] < p[i] - tolerance:
            j += 1
        else:
            count += 1
            i += 1
            j += 1
    return count


def counts(predictions, references, tolerance):
    tp = matching(predictions, references, tolerance)
    assert tp == sorted_matching(predictions, references, tolerance)
    return {'tp': tp, 'fp': len(predictions) - tp, 'fn': len(references) - tp}


def main():
    out = HERE / 'runs/candidate-support1'
    out.mkdir(exist_ok=False)
    paths = [HERE / 'runs/spatial1' / (v + '.json') for v in VIDEOS]
    hashes = {str(p.relative_to(HERE)): digest(p) for p in paths}
    protocol = {
        'created_at': datetime.now(timezone.utc).isoformat(),
        'task': 'S15P31E109-193', 'code_sha256': digest(Path(__file__)),
        'question': 'Do rejected cheap methods contain complementary candidate support, or only noise? Where do all candidates remain absent?',
        'selection': 'Exact previously frozen three exposed dev sources; no quality-based reselection.',
        'source_files': hashes, 'methods': list(METHODS), 'primary_tolerance_s': 3,
        'reference_status': 'Previously exposed personal human-reviewed boundaries; not independent final.',
        'distinction': 'Any-candidate support is not one-to-one TP/recall. Neighbouring boundaries may share one prediction. Maximum matching is separately verified.',
        'union_policy': 'Exact deduplicated mobile+HSV and all-six candidate pools, no re-ranking/NMS/reference-guided filtering. Larger budgets explicit; diagnostic only.',
        'new_model_calls': 0, 'new_decodes': 0, 'new_fits': 0,
        'timing_scope': 'JSON read, source checks and candidate-support/matching computation only; excludes historical feature/decode/model/transport time.',
    }
    dump(out / 'protocol.json', protocol)
    start = time.perf_counter()
    rows = []
    totals = {m: {'predictions': 0, 'supported_references': 0, 'tp': 0, 'fp': 0, 'fn': 0}
              for m in (*METHODS, 'mobile_hsv_pool', 'all_pool')}
    graph_checks = 0
    for path in paths:
        d = read(path)
        refs = d['references_s']
        predictions = {m: d['methods'][m]['predictions_s'] for m in METHODS}
        for m in METHODS:
            for tol in (1, 3, 5):
                actual = counts(predictions[m], refs, tol)
                assert actual == {k: d['methods'][m]['metrics'][str(tol)][k] for k in actual}
                graph_checks += 1
        predictions['mobile_hsv_pool'] = sorted(set(predictions['mobile'] + predictions['hsv_topK']))
        predictions['all_pool'] = sorted(set(x for m in METHODS for x in predictions[m]))
        supports = {m: {i for i, ref in enumerate(refs) if any(abs(p - ref) <= 3 for p in pred)}
                    for m, pred in predictions.items()}
        per_method = {}
        for m, pred in predictions.items():
            c = counts(pred, refs, 3)
            per_method[m] = {**c, 'predictions': len(pred),
                             'supported_references': len(supports[m]),
                             'supported_but_competing_count': len(supports[m]) - c['tp']}
            for key in totals[m]:
                totals[m][key] += per_method[m][key]
        rows.append({
            'video_id': d['video_id'], 'source_sha256': d['source_sha256'],
            'reference_count': len(refs), 'methods': per_method,
            'hsv_additional_support_over_mobile_s': [refs[i] for i in sorted(supports['hsv_topK'] - supports['mobile'])],
            'mobile_support_not_in_hsv_s': [refs[i] for i in sorted(supports['mobile'] - supports['hsv_topK'])],
            'no_support_in_any_method_s': [ref for i, ref in enumerate(refs) if i not in supports['all_pool']],
            'references': [{'time_s': ref,
                            'supporting_methods': [m for m in METHODS if i in supports[m]],
                            'nearest_distance_s': {m: min((abs(p-ref) for p in predictions[m]), default=None) for m in METHODS}}
                           for i, ref in enumerate(refs)]})
    for c in totals.values():
        c['precision'] = c['tp'] / (c['tp'] + c['fp']) if c['tp'] + c['fp'] else 0
        c['recall'] = c['tp'] / (c['tp'] + c['fn']) if c['tp'] + c['fn'] else 0
        c['f1'] = 2*c['tp'] / (2*c['tp']+c['fp']+c['fn']) if 2*c['tp']+c['fp']+c['fn'] else 0
    result = {'protocol_sha256': digest(out/'protocol.json'), 'rows': rows,
              'micro': totals, 'saved_metric_graph_checks_passed': graph_checks,
              'compute_wall_s': time.perf_counter() - start,
              'adoption': False,
              'limitations': ['Diagnostic unranked pools increase output budget and can oversegment.',
                             'Support does not resolve crowded-boundary competition or prove semantics.',
                             'No learned selector or human relabeling performed; no causal parameter attribution.']}
    assert all(digest(HERE / p) == h for p, h in hashes.items())
    dump(out / 'result.json', result)
    print(json.dumps({'out': str(out), 'micro': totals,
                      'source_hashes_unchanged': True, 'saved_graph_checks': graph_checks,
                      'compute_wall_s': result['compute_wall_s']}))


if __name__ == '__main__':
    main()
