"""Necessary candidate-budget ceiling; an oracle bound, never predictions."""
from datetime import datetime, timezone
from pathlib import Path
import time

from audit_candidate_support import HERE, VIDEOS, digest, dump, read


def main():
    out = HERE/'runs/output-budget1'
    out.mkdir(exist_ok=False)
    inputs = [HERE/'runs/hsv3-fixed-v1'/(v+'.json') for v in VIDEOS]
    before = {str(p.relative_to(HERE)): digest(p) for p in inputs}
    dump(out/'protocol.json', {
        'created_at': datetime.now(timezone.utc).isoformat(), 'task': 'S15P31E109-193',
        'code_sha256': digest(Path(__file__)), 'inputs': before,
        'rule': 'Necessary TP ceiling per clip=min(reference_count,candidate_cap); no claim this upper bound is attainable with a particular representation/NMS.',
        'restriction': 'Reference-derived bound only. Not a deployable selector, new prediction, threshold or budget adjustment.',
        'selection': 'Same fixed exposed dev3, no new source or sealed data.',
        'new_model_calls': 0, 'new_decodes': 0, 'new_fits': 0,
        'timing_scope': 'JSON load and arithmetic only; excludes prediction/decode/model/E2E.'})
    start = time.perf_counter()
    rows = []
    for p in inputs:
        d = read(p)
        k, n = d['budget'], len(d['references_s'])
        assert n == d['reference_count'] and k == len(d['methods']['mobile']['predictions_s'])
        rows.append({'video_id': d['video_id'], 'source_sha256': d['source_sha256'],
                     'candidate_cap': k, 'human_reference_count': n,
                     'necessary_tp_ceiling': min(n, k), 'necessary_fn_floor': max(0, n-k),
                     'references_with_neighbour_gap_at_most_2s': [
                         {'left_s': a, 'right_s': b, 'gap_s': b-a}
                         for a, b in zip(d['references_s'], d['references_s'][1:]) if b-a <= 2],
                     'current_mobile_tp': d['methods']['mobile']['metrics']['3']['tp']})
    budget = sum(x['candidate_cap'] for x in rows)
    refs = sum(x['human_reference_count'] for x in rows)
    ceiling = sum(x['necessary_tp_ceiling'] for x in rows)
    result = {'protocol_sha256': digest(out/'protocol.json'), 'rows': rows,
              'candidate_budget': budget, 'references': refs,
              'necessary_tp_ceiling': ceiling, 'necessary_fn_floor': refs-ceiling,
              'necessary_recall_ceiling': ceiling/refs,
              'necessary_f1_ceiling_with_exact_budget': 2*ceiling/(budget+refs),
              'compute_wall_s': time.perf_counter()-start,
              'interpretation': 'The107s clip alone has19references but13candidates: at least6misses regardless of ranking. Larger99candidate union is not a same-budget quality gain. No oracle-guided deployment changes.',
              'next_research': 'Audit brief-event/reference granularity and duration-dependent fixed-cap bias; derive any future adaptive policy on approved training data, not these exposed reference counts.'}
    assert all(digest(HERE/p) == h for p, h in before.items())
    dump(out/'result.json', result)
    print(result)


if __name__ == '__main__':
    main()
