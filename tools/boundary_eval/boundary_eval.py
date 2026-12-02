"""Shared boundary-F1 evaluator over saved predictions and human-reviewed references.

Each run used to copy ai50_evaluate.py (sha e7454a94...) into its source folder and
hand-write a compare script around it. This module keeps the same matcher and
counts so historical numbers reproduce, and adds what those scripts repeated:
reviewed-only reference loading, per-condition fingerprints, and a comparison that
refuses mismatched conditions. No inference, fitting or model calls.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PREDICTIONS = 'robotable.boundary-predictions.v1'
SCHEMA_RESULT = 'robotable.boundary-eval-result.v1'
DEFAULT_TOLERANCES = (1.0, 3.0, 5.0)
# Same short-event definition as ai50_evaluate.short_boundaries.
SHORT_SEGMENT_S = 3.0
EDGE_EPS = 1e-7
# Repository validator tolerance between review JSON and exported CSV seconds.
EXPORT_EPS = .0011
COMPARE_AXES = ('references', 'evaluator', 'tolerances_s', 'aggregation', 'coverage')


def sha_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def sha_file(path):
    return sha_bytes(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def match_boundaries(predictions, references, tolerance):
    """Verbatim ai50_evaluate matcher: earliest feasible pair, maximum cardinality.

    Pair order is deterministic; shifts describe this matching, not min-cost alignment.
    """
    p, r = sorted(map(float, predictions)), sorted(map(float, references))
    i = j = 0
    pairs = []
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tolerance:
            i += 1
        elif r[j] < p[i] - tolerance:
            j += 1
        else:
            pairs.append((p[i], r[j]))
            i += 1
            j += 1
    return pairs


def counts_metric(tp, fp, fn):
    return {'tp': tp, 'fp': fp, 'fn': fn, 'precision': tp / (tp + fp) if tp + fp else 0.,
            'recall': tp / (tp + fn) if tp + fn else 0.,
            'f1': 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.}


def read_csv_segments(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ['start_s', 'end_s', 'label']:
            raise ValueError(f'unexpected CSV header {reader.fieldnames}')
        return [{'start_s': float(x['start_s']), 'end_s': float(x['end_s']), 'label': x['label']} for x in reader]


def reviewed_reference(row, root=None):
    """Return reference edges for one manifest row, or raise with the reason.

    Mirrors 20261026_S15P31E109-193_human_dev/evaluate.py: hashes must match, and every
    segment must carry its own reviewed:true flag. An overall completed flag or the
    annotator's name never substitutes for the per-segment checkbox.
    """
    root = Path(root or ROOT)
    for field, hashfield in [('annotation_path', 'annotation_sha256'), ('review_path', 'review_sha256'),
                             ('audit_path', 'audit_sha256')]:
        if sha_file(root / row[field]) != row[hashfield]:
            raise ValueError(f'hash mismatch: {field}')
    segments = read_csv_segments(root / row['annotation_path'])
    review = json.loads((root / row['review_path']).read_text(encoding='utf-8'))
    oid = row['oid'].removeprefix('sha256:')
    record = next((x for x in review.get('videos', []) if x.get('sha256') == oid), None)
    if record is None:
        raise ValueError('review JSON has no record for this OID')
    annotation = record['annotation']
    if annotation.get('author') != row['annotator']:
        raise ValueError('review author differs from manifest annotator')
    saved = annotation['segments']
    if not (len(saved) == len(segments) == int(row['segment_count'])):
        raise ValueError('segment count differs between CSV, review JSON and manifest')
    unreviewed = [i for i, s in enumerate(saved) if s.get('reviewed') is not True]
    if unreviewed:
        raise ValueError(f'segments without reviewed:true: {unreviewed}')
    for left, right in zip(saved, segments):
        if left['label'] != right['label'] or any(abs(left[k] - right[k]) > EXPORT_EPS for k in ('start_s', 'end_s')):
            raise ValueError('CSV export differs from review JSON')
    if any(not (s['start_s'] >= 0 and s['end_s'] > s['start_s']) for s in segments) or \
            any(a['end_s'] > b['start_s'] + EDGE_EPS for a, b in zip(segments, segments[1:])):
        raise ValueError('segments overlap or are empty')
    duration = float(row['duration_s'])
    # Every shared internal edge counts, including repeated identical text, as in frozen_v3.
    shared = sorted({b['start_s'] for a, b in zip(segments, segments[1:])
                     if abs(a['end_s'] - b['start_s']) < EDGE_EPS and 0 < b['start_s'] < duration})
    short_ends = {float(s[k]) for s in segments if s['end_s'] - s['start_s'] <= SHORT_SEGMENT_S
                  for k in ('start_s', 'end_s')}
    short = [t for t in shared if any(abs(t - c) < EDGE_EPS for c in short_ends)]
    return {'video_id': row['video_id'], 'oid': row['oid'], 'annotator': row['annotator'],
            'duration_s': duration, 'references_s': shared, 'short_references_s': short,
            'annotation_sha256': row['annotation_sha256'], 'review_sha256': row['review_sha256']}


def load_references(manifest='Dataset/manifest.csv', root=None):
    """Load every manifest row; rows that fail a check are excluded with the reason, never kept."""
    root = Path(root or ROOT)
    path = root / manifest
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    included, excluded = {}, {}
    for row in rows:
        try:
            included[row['video_id']] = reviewed_reference(row, root)
        except (OSError, KeyError, ValueError) as error:
            excluded[row['video_id']] = f'{type(error).__name__}: {error}'
    return {'manifest': manifest, 'manifest_sha256': sha_file(path), 'videos': included, 'excluded': excluded}


def boundaries_from_segments(segments):
    """Start of every segment after the first whose label differs from the previous one.

    Per-second label grids repeat the same label across adjacent seconds; only a
    label change is a predicted boundary. Labels are compared exactly; synonyms are
    not merged (same rule as the dev107 contextual_exact_label_grid prediction).
    """
    ordered = sorted(segments, key=lambda s: float(s['start_s']))
    return [float(b['start_s']) for a, b in zip(ordered, ordered[1:]) if a['label'] != b['label']]


def prediction_times(entry):
    if 'boundaries_s' in entry:
        return sorted(map(float, entry['boundaries_s']))
    if 'segments' in entry:
        return boundaries_from_segments(entry['segments'])
    raise ValueError('prediction entry needs boundaries_s or segments')


def evaluate(predictions, references, tolerances=DEFAULT_TOLERANCES):
    """Per-clip and micro (pooled TP/FP/FN) metrics.

    A reference video without a prediction is reported as missing and left out of the
    pool, not scored as zero recall, so coverage is visible next to every number.
    """
    tolerances = tuple(float(t) for t in tolerances)
    per_clip, missing = [], []
    totals = {t: [0, 0, 0] for t in tolerances}
    short_total = short_missed = 0
    for video_id, ref in sorted(references['videos'].items()):
        if video_id not in predictions:
            missing.append(video_id)
            continue
        pred = prediction_times(predictions[video_id])
        refs = ref['references_s']
        metrics = {}
        for t in tolerances:
            pairs = match_boundaries(pred, refs, t)
            tp = len(pairs)
            metrics[key(t)] = counts_metric(tp, len(pred) - tp, len(refs) - tp)
            for i, v in enumerate((tp, len(pred) - tp, len(refs) - tp)):
                totals[t][i] += v
        pairs3 = match_boundaries(pred, refs, 3.0)
        matched = {r for _, r in pairs3}
        short_total += len(ref['short_references_s'])
        short_missed += sum(t not in matched for t in ref['short_references_s'])
        per_clip.append({'video_id': video_id, 'predictions_s': pred, 'references_s': refs, 'metrics': metrics,
                         'missed_s_3': [r for r in refs if r not in matched],
                         'false_positives_s_3': [p for p in pred if p not in {x for x, _ in pairs3}]})
    unknown_ids = sorted(set(predictions) - set(references['videos']))
    return {'per_clip': per_clip,
            'micro': {key(t): counts_metric(*totals[t]) for t in tolerances},
            'short_reference_count_3': short_total, 'short_missed_3': short_missed,
            'short_omission_rate_3': short_missed / short_total if short_total else None,
            'coverage': {'evaluated': [x['video_id'] for x in per_clip], 'missing_prediction': missing,
                         'prediction_without_reference': unknown_ids}}


def key(t):
    return str(int(t)) if float(t).is_integer() else str(t)


def conditions(references, scores, tolerances):
    evaluated = scores['coverage']['evaluated']
    subset = {v: references['videos'][v]['references_s'] for v in evaluated}
    return {'references': {'manifest_sha256': references['manifest_sha256'], 'kind': 'personal human-reviewed (per-segment reviewed:true)',
                           'evaluated_reference_sha256': sha_bytes(canonical(subset)),
                           'reference_count': sum(len(x) for x in subset.values())},
            'evaluator': sha_file(__file__),
            'tolerances_s': [float(t) for t in tolerances],
            'aggregation': 'micro pooled TP/FP/FN; F1=2TP/(2TP+FP+FN); earliest-feasible one-to-one matching',
            'coverage': sorted(evaluated)}


def run_evaluation(predictions_path, manifest='Dataset/manifest.csv', tolerances=DEFAULT_TOLERANCES, root=None):
    raw = Path(predictions_path).read_bytes()
    doc = json.loads(raw)
    if doc.get('schema_version') != SCHEMA_PREDICTIONS:
        raise ValueError(f'expected schema_version {SCHEMA_PREDICTIONS}')
    references = load_references(manifest, root)
    scores = evaluate(doc['predictions'], references, tolerances)
    return {'schema_version': SCHEMA_RESULT, 'created_at': datetime.now(timezone.utc).isoformat(),
            'method': doc.get('method'), 'predictions_sha256': sha_bytes(raw),
            # Provenance is copied as given; unknown stays unknown and is not a failed match.
            'provenance': doc.get('provenance', 'unknown'),
            'conditions': conditions(references, scores, tolerances),
            'excluded_references': references['excluded'], 'new_model_calls': 0, **scores}


def compare(left, right, tolerance=3.0):
    """Delta only when every condition axis matches; otherwise list the blocking axes."""
    blocked = []
    for axis in COMPARE_AXES:
        a, b = left['conditions'].get(axis), right['conditions'].get(axis)
        if a is None or b is None:
            blocked.append('unknown:' + axis)
        elif canonical(a) != canonical(b):
            blocked.append('different:' + axis)
    values = [side['micro'].get(key(tolerance), {}).get('f1') for side in (left, right)]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        blocked.append('unknown_or_invalid_value')
    return {'metric': f'micro_boundary_f1_{key(tolerance)}s', 'left': left.get('method'), 'right': right.get('method'),
            'comparable': not blocked, 'blocked_reasons': blocked,
            'left_value': values[0], 'right_value': values[1],
            'right_minus_left': values[1] - values[0] if not blocked else None,
            'interpretation': 'Descriptive saved-output comparison; not a causal ablation or generalization claim.'}


def write_new(path, value):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f'{path} exists; keep completed results and choose a new run path')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='command', required=True)
    e = sub.add_parser('evaluate')
    e.add_argument('--predictions', required=True)
    e.add_argument('--out', required=True)
    e.add_argument('--manifest', default='Dataset/manifest.csv')
    e.add_argument('--tolerances', type=float, nargs='+', default=list(DEFAULT_TOLERANCES))
    c = sub.add_parser('compare')
    c.add_argument('left')
    c.add_argument('right')
    c.add_argument('--tolerance', type=float, default=3.0)
    args = ap.parse_args(argv)
    if args.command == 'evaluate':
        result = run_evaluation(args.predictions, args.manifest, args.tolerances)
        write_new(args.out, result)
        m = result['micro'].get('3')
        cov = result['coverage']
        print(f"evaluated={len(cov['evaluated'])} missing={len(cov['missing_prediction'])} "
              f"excluded_refs={len(result['excluded_references'])}" + (f" micro_f1_3s={m['f1']:.4f}" if m else ''))
        return 0
    left, right = (json.loads(Path(p).read_text(encoding='utf-8')) for p in (args.left, args.right))
    out = compare(left, right, args.tolerance)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out['comparable'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
