"""Benchmark ten frozen detectors; baseline predictions replayed, paper detectors new.

The five paper-derived algorithms never receive references or labels. Metrics use
maximum-cardinality, minimum-total-error one-to-one matching at fixed tolerances.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import time
import numpy as np
import scipy
from scipy.optimize import linear_sum_assignment
import ruptures
from prepare import HERE, ROOT, sha, dump
from methods import detect_all


def table(path, rows):
    with Path(path).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def match(pred, ref, tolerance):
    delta = np.abs(np.asarray(ref)[:, None] - np.asarray(pred)[None, :])
    if not len(ref) or not len(pred):
        return []
    scale = max(1., float(delta.max())) * (len(ref) + 1)
    cost = np.ones((len(ref), len(pred) + len(ref)))
    cost[:, :len(pred)] = np.where(delta <= tolerance + 1e-9, delta / scale, 2.)
    r, c = linear_sum_assignment(cost)
    return [(int(a), int(b)) for a, b in zip(r, c) if b < len(pred) and delta[a, b] <= tolerance + 1e-9]


def metric(tp, npred, nref):
    p, r = tp / npred if npred else 0., tp / nref if nref else 0.
    return dict(tp=tp, fp=npred-tp, fn=nref-tp, n_pred=npred, n_ref=nref,
                precision=p, recall=r, f1=2*tp/(npred+nref) if npred+nref else 0.)


def coverage(pred, duration, radius):
    end = total = 0.
    for value in sorted(pred):
        left, right = max(0., value-radius), min(duration, value+radius)
        total += max(0., right-max(end, left))
        end = max(end, right)
    return total


def evaluate(predictions, inputs, cfg):
    rows, events, contexts = [], [], []
    for item in inputs:
        ident = item['id']
        refs = [b['time_s'] for b in item['boundaries']]
        for method, budgets in predictions[ident].items():
            for bs, raw in budgets.items():
                budget, pred = int(bs), sorted(raw)
                cap = math.ceil(item['duration_s']*budget/60)
                assert len(set(pred)) == len(pred) <= cap
                assert all(math.isfinite(t) and 0 < t < item['duration_s'] for t in pred)
                contexts.append(dict(video_id=ident, method=method, budget_per_minute=budget,
                                     duration_s=item['duration_s'], context_radius1_covered_s=coverage(pred,item['duration_s'],1),
                                     context_radius3_covered_s=coverage(pred,item['duration_s'],3),
                                     context_radius5_covered_s=coverage(pred,item['duration_s'],5)))
                for tol in cfg['tolerances_seconds']:
                    pairs = match(pred, refs, tol)
                    errors = [abs(refs[r]-pred[c]) for r,c in pairs]
                    rows.append(dict(video_id=ident, source_group=item['source_group'], method=method,
                                     budget_per_minute=budget, tolerance_s=tol, requested_cap=cap,
                                     minutes=item['duration_s']/60, **metric(len(pairs),len(pred),len(refs)),
                                     matched_absolute_error_sum_s=sum(errors), matched_mae_s=float(np.mean(errors)) if errors else None))
                    if budget == cfg['primary_budget_per_minute'] and tol == cfg['primary_tolerance_seconds']:
                        by_ref = {r:c for r,c in pairs}
                        for r, boundary in enumerate(item['boundaries']):
                            c = by_ref.get(r)
                            events.append(dict(video_id=ident, method=method, reference_s=boundary['time_s'],
                                               incoming_label=boundary['raw_label'], matched=c is not None,
                                               predicted_s=pred[c] if c is not None else None,
                                               signed_error_s=pred[c]-refs[r] if c is not None else None))
    groups = defaultdict(list)
    for row in rows:
        groups[(row['method'],row['budget_per_minute'],row['tolerance_s'])].append(row)
    aggregates = []
    for (method,budget,tol), values in sorted(groups.items()):
        minutes = sum(r['minutes'] for r in values)
        counts = metric(sum(r['tp'] for r in values),sum(r['n_pred'] for r in values),sum(r['n_ref'] for r in values))
        macro_source = defaultdict(list)
        for r in values:
            macro_source[r['source_group']].append(r['f1'])
        aggregates.append(dict(method=method,budget_per_minute=budget,tolerance_s=tol,**counts,
                               video_macro_f1=float(np.mean([r['f1'] for r in values])),
                               source_group_macro_video_f1=float(np.mean([np.mean(x) for x in macro_source.values()])),
                               fp_per_minute=counts['fp']/minutes,
                               actual_predictions_per_minute=counts['n_pred']/minutes,
                               requested_cap=sum(r['requested_cap'] for r in values),
                               matched_mae_s=sum(r['matched_absolute_error_sum_s'] for r in values)/counts['tp'] if counts['tp'] else None))
    return rows,aggregates,events,contexts


def main(run_id):
    out = HERE / 'runs' / run_id
    frozen = json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    cfg = frozen['config']
    assert sha(HERE/'config.json') == frozen['config_sha256']
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),preparation_protocol_sha256=sha(out/'protocol.json'),
                    source_sha256={p.name:sha(p) for p in [HERE/'run.py',HERE/'methods.py',HERE/'config.json']},
                    numpy=np.__version__,scipy=scipy.__version__,ruptures=ruptures.__version__,python=platform.python_version(),
                    baseline_execution='Replay immutable saved timestamps; no new baseline feature extraction or model inference',
                    paper_execution='New detections from shared pinned DINOv2 patch-mean features',
                    adaptation='Fixed duration-derived KTS/BottomUp counts; label-free PELT budget penalty search; Foote audio novelty adapted to visual features',
                    generative_calls=0,paid_api_calls=0)
    if (out/'detector_protocol.json').exists():
        raise RuntimeError('Detector protocol already exists; do not overwrite a prior attempt')
    dump(out/'detector_protocol.json',protocol)
    prior = ROOT/cfg['reference_run']
    assert sha(prior/'predictions.json') == frozen['historical_predictions_sha256']
    historical = json.loads((prior/'predictions.json').read_text(encoding='utf-8'))
    predictions, timings = {}, []
    pending = {i['id']:i for i in frozen['inputs']}
    started, last_message = time.perf_counter(), 0.
    while pending:
        if (out/'feature_failure.json').exists():
            raise RuntimeError('Feature extraction failed; see feature_failure.json')
        receipts = json.loads((out/'feature_receipts.json').read_text(encoding='utf-8'))
        ready = [i for i in pending if i in receipts]
        if not ready:
            if time.perf_counter()-last_message > 60:
                print(json.dumps(dict(event='waiting_for_features',completed=len(predictions),remaining=len(pending))),flush=True)
                last_message=time.perf_counter()
            if time.perf_counter()-started > 10800:
                raise RuntimeError('Feature extraction wait exceeded three hours')
            time.sleep(5)
            continue
        ident=ready[0]
        item=pending.pop(ident)
        receipt=receipts[ident]
        path=ROOT/receipt['path']
        assert sha(path)==receipt['sha256']
        arrays=dict(np.load(path))
        assert np.array_equal(arrays['times'],np.arange(len(arrays['times']))/2)
        assert abs(len(arrays['times'])/2-item['duration_s']) < 1
        tick=time.perf_counter()
        papers,meta=detect_all(arrays['dino_mean'],item['duration_s'],cfg)
        values={m:historical[ident][m] for m in cfg['baseline_methods']}
        values.update(papers)
        assert set(values)==set(cfg['baseline_methods']+cfg['paper_methods'])
        predictions[ident]=values
        dump(out/'per_video_predictions'/(ident+'.json'),dict(video_id=ident,predictions=values,penalty_search=meta,
                                                             feature_sha256=receipt['sha256']))
        timings.append(dict(video_id=ident,paper_detectors_seconds=time.perf_counter()-tick,
                            baseline_new_detector_seconds=None,baseline_source='saved prediction replay'))
        table(out/'detector_timing.csv',timings)
        dump(out/'detector_progress.json',dict(status='running',videos=len(predictions),total=32,elapsed_seconds=time.perf_counter()-started))
        print(json.dumps(dict(event='detected',video_id=ident,completed=len(predictions),total=32,
                              detector_seconds=round(timings[-1]['paper_detectors_seconds'],2))),flush=True)
    rows,aggregates,events,contexts=evaluate(predictions,frozen['inputs'],cfg)
    dump(out/'predictions.json',predictions)
    table(out/'per_video_scores.csv',rows)
    table(out/'aggregate_scores.csv',aggregates)
    table(out/'boundary_events_primary.csv',events)
    table(out/'hypothetical_context_coverage.csv',contexts)
    assert all(sha(HERE/name)==expected for name,expected in protocol['source_sha256'].items())
    dump(out/'detector_validation.json',dict(status='passed',videos=len(predictions),methods=10,
                                            conditions=len(rows),aggregate_rows=len(aggregates),
                                            baseline_predictions_unchanged=True,source_unchanged=True,
                                            elapsed_seconds=time.perf_counter()-started,
                                            status_scope='Execution checks only; see independent_validation.json for matching audit'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--run-id',required=True)
    main(parser.parse_args().run_id)
