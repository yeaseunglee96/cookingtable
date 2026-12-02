"""Sensitivity to an already-documented exact-label-join reference policy.

Keep every original annotation and primary result. Removing a text-equal join
is not a human correction or evidence that the annotated interval was wrong.
"""
import csv
from datetime import datetime, timezone
from pathlib import Path
import time

from audit_candidate_support import HERE, VIDEOS, METHODS, counts, digest, dump, read
from prepare_context import WS

FROZEN = WS/'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'


def main():
    out = HERE/'runs/reference-granularity1'
    out.mkdir(exist_ok=False)
    old = read(FROZEN/'protocol.json')
    manifest = {r['video_id']: r for r in old['manifest_rows'] if r['video_id'] in VIDEOS}
    assert set(manifest) == set(VIDEOS)
    protocol = {
        'created_at': datetime.now(timezone.utc).isoformat(), 'task': 'S15P31E109-193',
        'code_sha256': digest(Path(__file__)),
        'matching_code_sha256': digest(HERE/'audit_candidate_support.py'),
        'original_reference_protocol_sha256': digest(FROZEN/'protocol.json'),
        'original_same_text_policy': old['same_text_policy'],
        'selection': 'Same previously exposed dev3 and their original human CSV; no new media/final data.',
        'question': 'How much of the fixed-dev miss/candidate budget picture depends on explicitly annotated identical-text joins?',
        'primary': 'All shared contiguous CSV interval edges, including text-equal joins, unchanged.',
        'sensitivity': 'Remove only exact string-equal adjacent labels at a shared edge. No case folding, singular/plural merging or semantic interpretation.',
        'annotation_tolerance_s': 1e-6, 'primary_scoring_tolerance_s': 3,
        'warning': 'Not reference cleanup, new human review or new ground truth. Different denominators are not improvements over primary results.',
        'new_model_calls': 0, 'new_decodes': 0, 'new_fits': 0,
        'timing_scope': 'Existing JSON/CSV read/hash, interval inspection and matching only.'}
    dump(out/'protocol.json', protocol)
    start = time.perf_counter()
    totals = {policy: {m: {'tp': 0, 'fp': 0, 'fn': 0} for m in (*METHODS, 'cached_cosine')}
              for policy in ('primary', 'exact_label_change_sensitivity')}
    rows = []
    for v in VIDEOS:
        meta = manifest[v]
        annotation = WS/'S15P31E109'/meta['annotation_path']
        before = digest(annotation)
        assert before == meta['annotation_sha256']
        with annotation.open(encoding='utf-8-sig', newline='') as handle:
            segments = list(csv.DictReader(handle))
        assert all(float(s['end_s']) > float(s['start_s']) for s in segments)
        spatial = read(HERE/'runs/spatial1'/(v+'.json'))
        cached = read(HERE/'runs/cached-embedding1'/(v+'.json'))
        edges = []
        for left, right in zip(segments, segments[1:]):
            if abs(float(left['end_s'])-float(right['start_s'])) > 1e-6:
                continue
            edges.append({'time_s': float(right['start_s']),
                          'left_label': left['label'], 'right_label': right['label'],
                          'exact_same_text': left['label'] == right['label'],
                          'left_duration_s': float(left['end_s'])-float(left['start_s']),
                          'right_duration_s': float(right['end_s'])-float(right['start_s'])})
        primary = [x['time_s'] for x in edges]
        assert primary == spatial['references_s'] == cached['references_s']
        secondary = [x['time_s'] for x in edges if not x['exact_same_text']]
        predictions = {m: spatial['methods'][m]['predictions_s'] for m in METHODS}
        predictions['cached_cosine'] = cached['predictions_s']
        metrics = {}
        for policy, refs in [('primary', primary), ('exact_label_change_sensitivity', secondary)]:
            metrics[policy] = {}
            for method, pred in predictions.items():
                c = counts(pred, refs, 3)
                if policy == 'primary':
                    saved = cached['metrics']['3'] if method == 'cached_cosine' else spatial['methods'][method]['metrics']['3']
                    assert c == {k: saved[k] for k in c}
                metrics[policy][method] = c
                for k, value in c.items():
                    totals[policy][method][k] += value
        rows.append({'video_id': v, 'source_sha256': spatial['source_sha256'],
                     'original_annotation_sha256': before,
                     'annotation_segments': len(segments),
                     'segments_at_most_2s': sum(float(s['end_s'])-float(s['start_s']) <= 2 for s in segments),
                     'primary_reference_count': len(primary), 'secondary_reference_count': len(secondary),
                     'exact_same_text_join_count': len(primary)-len(secondary),
                     'edges': edges, 'metrics': metrics})
        assert digest(annotation) == before
    for methods in totals.values():
        for c in methods.values():
            c['precision'] = c['tp']/(c['tp']+c['fp']) if c['tp']+c['fp'] else 0
            c['recall'] = c['tp']/(c['tp']+c['fn']) if c['tp']+c['fn'] else 0
            c['f1'] = 2*c['tp']/(2*c['tp']+c['fp']+c['fn']) if 2*c['tp']+c['fp']+c['fn'] else 0
    result = {'protocol_sha256': digest(out/'protocol.json'), 'rows': rows,
              'micro': totals, 'primary_reference_count': sum(r['primary_reference_count'] for r in rows),
              'secondary_reference_count': sum(r['secondary_reference_count'] for r in rows),
              'exact_same_text_join_count': sum(r['exact_same_text_join_count'] for r in rows),
              'primary_saved_method_checks_passed': len(VIDEOS)*(len(METHODS)+1),
              'annotation_files_unchanged': True, 'compute_wall_s': time.perf_counter()-start,
              'adopted': False,
              'next': 'Retain primary task definition. Review short action events and interval transitions separately; any future policy must be derived away from this exposed human cohort.'}
    dump(out/'result.json', result)
    print({k: result[k] for k in ('micro','primary_reference_count','secondary_reference_count','exact_same_text_join_count','primary_saved_method_checks_passed','compute_wall_s')})


if __name__ == '__main__':
    main()
