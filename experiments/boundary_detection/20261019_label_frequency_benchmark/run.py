"""Offline boundary benchmark with immutable input receipts and density controls.

No action classifier, trained model, external API, or label edits. Labels enter
only the evaluator. Reuse the existing feature extractor/scores, with a declared
common 1-second NMS so all detectors have the same candidate spacing rule.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import platform
import subprocess
import time

import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parent / '20261016_S15P31E109-31_weekend'
spec = importlib.util.spec_from_file_location('offline_original', OLD / 'run.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(2 ** 20), b''):
            h.update(block)
    return h.hexdigest()


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def table(path, rows):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def norm(label):
    return ' '.join(label.casefold().split())


def metrics(tp, npred, nref):
    return dict(tp=int(tp), fp=int(npred - tp), fn=int(nref - tp), n_pred=int(npred), n_ref=int(nref),
                precision=tp / npred if npred else 0., recall=tp / nref if nref else 0.,
                f1=2 * tp / (npred + nref) if npred + nref else 0.,
                f2=5 * tp / (4 * nref + npred) if 4 * nref + npred else 0.,
                f0_5=1.25 * tp / (.25 * nref + npred) if .25 * nref + npred else 0.)


def match(pred, refs, tolerance):
    """Maximum cardinality first, minimum total timing error second; no reuse."""
    pred = np.asarray(pred, float)
    refs = np.asarray(refs, float)
    if not len(pred) or not len(refs):
        return [], []
    tol = np.broadcast_to(np.asarray(tolerance, float), (len(refs),))
    delta = np.abs(refs[:, None] - pred[None, :])
    # Dummy assignment costs 1; all feasible distances together sum to < 1.
    feasible = delta <= tol[:, None] + 1e-9
    scale = max(float(delta.max()), 1.) * (len(refs) + 1)
    cost = np.ones((len(refs), len(pred) + len(refs)))
    cost[:, :len(pred)] = np.where(feasible, delta / scale, 2.)
    rr, cc = linear_sum_assignment(cost)
    pairs = [(int(r), int(c)) for r, c in zip(rr, cc) if c < len(pred) and feasible[r, c]]
    return pairs, [float(pred[c] - refs[r]) for r, c in pairs]


def make_refs(segs):
    refs = []
    for prev, seg in zip(segs, segs[1:]):
        shorter = min(prev['end_s'] - prev['start_s'], seg['end_s'] - seg['start_s'])
        refs.append(dict(time_s=seg['start_s'], label=norm(seg['label']), raw_label=seg['label'],
                         duration_s=seg['end_s'] - seg['start_s'], adaptive_tol_s=min(1., .1 * shorter),
                         changed_label=norm(prev['label']) != norm(seg['label'])))
    return refs


def inventory():
    manifest = ROOT / 'Dataset/manifest.csv'
    with manifest.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    items = []
    for row in rows:
        vid = row['oid'].removeprefix('sha256:')
        video = ROOT / row['path']
        if video.stat().st_size < 1024:
            raise ValueError('Missing original LFS object: ' + row['video_id'])
        assert sha(video) == vid, row['video_id']
        for col, hcol in [('annotation_path', 'annotation_sha256'), ('review_path', 'review_sha256'), ('audit_path', 'audit_sha256')]:
            assert sha(ROOT / row[col]) == row[hcol], (row['video_id'], col)
        meta = json.loads((ROOT / row['review_path']).read_text(encoding='utf-8-sig'))
        ann = meta['videos'][0]['annotation']
        assert ann['completed'] and all(s['reviewed'] for s in ann['segments'])
        with (ROOT / row['annotation_path']).open(encoding='utf-8-sig', newline='') as f:
            segs = [dict(start_s=float(s['start_s']), end_s=float(s['end_s']), label=s['label']) for s in csv.DictReader(f)]
        assert len(segs) == int(row['segment_count']) == len(ann['segments'])
        for i, (s, reviewed) in enumerate(zip(segs, ann['segments'])):
            assert 0 <= s['start_s'] < s['end_s'] <= float(row['duration_s']) + .6
            assert abs(s['start_s'] - reviewed['start_s']) < .011 and abs(s['end_s'] - reviewed['end_s']) < .011
            if i:
                assert abs(s['start_s'] - segs[i-1]['end_s']) < .02, 'This protocol requires contiguous annotations'
        items.append(dict(id=vid[:12], video=row['path'], video_sha256=vid, label=row['annotation_path'],
                          label_sha256=row['annotation_sha256'], review_sha256=row['review_sha256'], audit_sha256=row['audit_sha256'],
                          duration_s=float(row['duration_s']), source_group=row['source_group'] or vid,
                          author=row['annotator'], dish=row['dish'], segments=segs, boundaries=make_refs(segs)))
    assert len({v['id'] for v in items}) == len(items)
    return items


def feature_job(item, out, old_inputs):
    target = out / 'features' / (item['id'] + '.npz')
    previous = OLD / 'runs/20261016_initial/features' / target.name
    prior = old_inputs.get(item['id'])
    if previous.exists() and prior and prior['video_sha256'] == item['video_sha256']:
        arr = dict(np.load(previous))
        assert np.allclose(arr['times'], np.arange(len(arr['times'])) / 2)
        assert abs(len(arr['times']) / 2 - item['duration_s']) < 1
        return item['id'], arr, dict(source=str(previous.relative_to(ROOT)), sha256=sha(previous), reused=True)
    timing = base.extract(item, target)
    return item['id'], dict(np.load(target)), dict(source=str(target.relative_to(ROOT)), sha256=sha(target), reused=False, **timing)


def order_nms(score, spacing=2):
    chosen = []
    blocked = np.zeros(len(score), bool)
    for i in np.argsort(-np.nan_to_num(score, nan=-1e20), kind='stable'):
        if i < 1 or i >= len(score) - 1 or blocked[i]:
            continue
        chosen.append(int(i))
        blocked[max(0, i-spacing+1):i+spacing] = True
    return chosen


def uniform(k, duration):
    return np.linspace(0, duration, k + 2)[1:-1]


def summary(rows):
    v = metrics(sum(r['tp'] for r in rows), sum(r['n_pred'] for r in rows), sum(r['n_ref'] for r in rows))
    minutes = sum(r['minutes'] for r in rows)
    v.update(videos=len(rows), precision_macro_video=float(np.mean([r['precision'] for r in rows])),
             recall_macro_video=float(np.mean([r['recall'] for r in rows])), f1_macro_video=float(np.mean([r['f1'] for r in rows])),
             fp_per_minute=v['fp'] / minutes, predictions_per_gt=v['n_pred'] / max(v['n_ref'], 1))
    return v


def cluster_ci(rows, trials, seed):
    groups = sorted(set(r['source_group'] for r in rows))
    g = np.array([[sum(r[c] for r in rows if r['source_group'] == group) for c in ('tp', 'n_pred', 'n_ref')] for group in groups], float)
    draws = np.random.default_rng(seed).integers(0, len(g), (trials, len(g)))
    vals = g[draws].sum(axis=1)
    f1 = 2 * vals[:, 0] / np.maximum(1, vals[:, 1] + vals[:, 2])
    return dict(f1_cluster_ci_low=float(np.quantile(f1, .025)), f1_cluster_ci_high=float(np.quantile(f1, .975)), source_groups=len(groups))


def run(out, workers=4):
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    items = inventory()
    print(json.dumps(dict(event='inputs_verified', videos=len(items), segments=sum(len(i['segments']) for i in items)), ensure_ascii=False), flush=True)
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in [HERE/'run.py', HERE/'config.json', OLD/'run.py', Path(base.pmsc.__file__)]}
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(), git_base_commit=base.git('rev-parse', 'HEAD'),
                    code_state='uncommitted new script identified by exact SHA256; base commit is not an execution-code commit',
                    code_sha256=hashes, manifest_sha256=sha(ROOT/'Dataset/manifest.csv'), config=cfg, inputs=items,
                    python=platform.python_version(), numpy=np.__version__, scipy=__import__('scipy').__version__,
                    opencv=base.cv2.__version__, model_calls=0, model=None, thinking_level=None, api_usage=None,
                    notes=['All current exported annotations assumed GT by user; not new human review or consensus.',
                           'No class predictions: class precision/F1, semantic segmental F1/edit, robot task success are unmeasured.',
                           'Offline symmetric 5s windows use future frames; no online latency or robot control claim.',
                           'Known source-group clusters for uncertainty; unknown source relationships may remain.',
                           'S1 score definitions reused; common 1s NMS differs from historical 4s NMS.',
                           'Frequency strata and density quartiles describe this fixed cohort, not held-out class frequencies.'])
    dump(out/'protocol.json', protocol)  # Written before feature extraction or predictions.
    old_protocol = json.loads((OLD/'runs/20261016_initial/protocol.json').read_text(encoding='utf-8'))
    old_inputs = {v['id']: v for v in old_protocol['inputs']}
    features = {}; receipts = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(feature_job, item, out, old_inputs) for item in items]
        for f in as_completed(futures):
            ident, arr, receipt = f.result(); features[ident] = arr; receipts[ident] = receipt
            dump(out/'feature_receipts.json', receipts)
            print(json.dumps(dict(event='features_ready', video_id=ident, completed=len(features), reused=receipt['reused'])), flush=True)
    label_counts = Counter(norm(s['label']) for item in items for s in item['segments'])
    boundary_counts = Counter(r['label'] for item in items for r in item['boundaries'])
    label_rows = []
    for label, count in label_counts.most_common():
        segs = [s for i in items for s in i['segments'] if norm(s['label']) == label]
        label_rows.append(dict(label=label, segments=count, boundaries=boundary_counts[label], duration_s=sum(s['end_s']-s['start_s'] for s in segs),
                               source_groups=len({i['source_group'] for i in items if any(norm(s['label']) == label for s in i['segments'])})))
    table(out/'label_distribution.csv', label_rows)
    density = np.array([len(i['boundaries'])/(i['duration_s']/60) for i in items])
    quartiles = np.quantile(density, [.25, .5, .75])
    for item, value in zip(items, density):
        item['density_per_minute'] = float(value)
        item['density_stratum'] = 'Q' + str(1 + int(np.searchsorted(quartiles, value, side='right')))
    table(out/'video_distribution.csv', [dict(video_id=i['id'], author=i['author'], dish=i['dish'], source_group=i['source_group'],
                                             minutes=i['duration_s']/60, segments=len(i['segments']), boundaries=len(i['boundaries']),
                                             density_per_minute=i['density_per_minute'], density_stratum=i['density_stratum']) for i in items])
    rows = []; events = []; predictions = {}; score_times = []
    for item in items:
        ident = item['id']; f = features[ident]; st = time.perf_counter()
        scores = base.signals(f)
        orders = {method: order_nms(s) for method, s in scores.items()}
        po, pelt_meta = base.pelt_order(f)
        orders['pelt_fixed_grid'] = po
        orders['uniform'] = []
        orders['random_seeded'] = []
        score_times.append(dict(video_id=ident, seconds=time.perf_counter()-st, pelt=pelt_meta))
        refs = item['boundaries']; truth = [r['time_s'] for r in refs]
        predictions[ident] = {}
        for method, order in orders.items():
            predictions[ident][method] = {}
            for budget in cfg['candidate_budgets_per_minute']:
                requested = math.ceil(item['duration_s']/60*budget)
                if method == 'uniform':
                    cand = uniform(requested, item['duration_s'])
                elif method == 'random_seeded':
                    rng = np.random.default_rng(cfg['seed'] + int(ident[:8],16) + budget)
                    cand = np.sort(rng.uniform(0, item['duration_s'], requested))
                else:
                    cand = np.array(order[:requested], float)/2
                predictions[ident][method][str(budget)] = cand.tolist()
                for tolerance in cfg['tolerances_seconds'] + ['adaptive']:
                    tol = [r['adaptive_tol_s'] for r in refs] if tolerance == 'adaptive' else tolerance
                    pairs, errors = match(cand, truth, tol)
                    met = metrics(len(pairs), len(cand), len(refs))
                    rows.append(dict(video_id=ident, source_group=item['source_group'], method=method, budget_per_minute=budget,
                                     tolerance_s=tolerance, requested_k=requested, budget_shortfall=requested-len(cand), minutes=item['duration_s']/60,
                                     **met, matched_mae_s=float(np.mean(np.abs(errors))) if errors else None,
                                     matched_p90_error_s=float(np.quantile(np.abs(errors), .9)) if errors else None))
                    if budget == cfg['primary_budget_per_minute'] and tolerance == cfg['primary_tolerance_seconds']:
                        matched = {r:c for r,c in pairs}
                        for r, ref in enumerate(refs):
                            count = label_counts[ref['label']]
                            freq = 'singleton' if count == 1 else 'few' if count < 5 else 'frequent'
                            duration_bin = '<=2s' if ref['duration_s']<=2 else '2-5s' if ref['duration_s']<=5 else '5-15s' if ref['duration_s']<=15 else '>15s'
                            events.append(dict(video_id=ident, source_group=item['source_group'], method=method, label=ref['label'],
                                               label_frequency=count, frequency_stratum=freq, duration_stratum=duration_bin,
                                               density_stratum=item['density_stratum'], author=item['author'], time_s=ref['time_s'],
                                               hit=int(r in matched), predicted_time_s=float(cand[matched[r]]) if r in matched else None,
                                               signed_error_s=float(cand[matched[r]]-ref['time_s']) if r in matched else None))
        print(json.dumps(dict(event='evaluated', video_id=ident, methods=len(orders))), flush=True)
    dump(out/'predictions.json', predictions)
    table(out/'per_video_scores.csv', rows); table(out/'boundary_events_primary.csv', events)
    table(out/'score_timing.csv', score_times)
    aggregates = []; per_class = []; strata = []
    for method in sorted(predictions[items[0]['id']]):
        for budget in cfg['candidate_budgets_per_minute']:
            for tol in cfg['tolerances_seconds'] + ['adaptive']:
                sub = [r for r in rows if r['method']==method and r['budget_per_minute']==budget and r['tolerance_s']==tol]
                agg = dict(method=method, budget_per_minute=budget, tolerance_s=tol, **summary(sub))
                if budget == cfg['primary_budget_per_minute'] and tol == cfg['primary_tolerance_seconds']:
                    agg.update(cluster_ci(sub, cfg['bootstrap_trials'], cfg['seed']))
                    ev = [r for r in events if r['method']==method]
                    recalls=[]
                    for label in sorted(boundary_counts):
                        cls=[r for r in ev if r['label']==label]; hits=sum(r['hit'] for r in cls)
                        recalls.append(hits/len(cls))
                        per_class.append(dict(method=method,label=label,boundaries=len(cls),hits=hits,recall=hits/len(cls),segments=label_counts[label]))
                    agg['label_macro_boundary_recall']=float(np.mean(recalls))
                    group_f1=[summary([r for r in sub if r['source_group']==g])['f1'] for g in set(r['source_group'] for r in sub)]
                    agg['f1_macro_source_group']=float(np.mean(group_f1))
                    for axis in ['frequency_stratum','duration_stratum','density_stratum','author']:
                        for value in sorted({e[axis] for e in ev}):
                            part=[e for e in ev if e[axis]==value]
                            strata.append(dict(method=method,axis=axis,stratum=value,boundaries=len(part),hits=sum(e['hit'] for e in part),recall=sum(e['hit'] for e in part)/len(part),
                                               label_macro_recall=float(np.mean([np.mean([e['hit'] for e in part if e['label']==l]) for l in {e['label'] for e in part}]))))
                aggregates.append(agg)
    table(out/'aggregate_scores.csv', aggregates); table(out/'per_label_boundary_recall.csv', per_class); table(out/'stratified_recall.csv', strata)
    # Same actual output count controls; no oracle use of GT count.
    controls=[]
    for method in sorted(predictions[items[0]['id']]):
        for budget in cfg['candidate_budgets_per_minute']:
            sub=[r for r in rows if r['method']==method and r['budget_per_minute']==budget and r['tolerance_s']==1]
            actual=summary(sub); uni_tp=0; trials=np.zeros(cfg['random_trials'],int)
            for item in items:
                cand=predictions[item['id']][method][str(budget)]
                truth=[r['time_s'] for r in item['boundaries']]
                uni_tp+=len(match(uniform(len(cand),item['duration_s']),truth,1)[0])
                rng=np.random.default_rng(cfg['seed']+int(item['id'][:8],16)+budget)
                for t in range(len(trials)):
                    trials[t]+=len(match(rng.uniform(0,item['duration_s'],len(cand)),truth,1)[0])
            rf1=2*trials/max(1,actual['n_pred']+actual['n_ref'])
            controls.append(dict(method=method,budget_per_minute=budget,n_pred=actual['n_pred'],actual_f1=actual['f1'],
                                 uniform_same_count_f1=2*uni_tp/max(1,actual['n_pred']+actual['n_ref']),
                                 random_same_count_mean_f1=float(rf1.mean()),random_same_count_p025_f1=float(np.quantile(rf1,.025)),
                                 random_same_count_p975_f1=float(np.quantile(rf1,.975)),f1_lift_over_random=actual['f1']-float(rf1.mean())))
    table(out/'same_count_controls.csv', controls)
    dense=[]
    for refinement in cfg['synthetic_annotation_refinement_factors']:
        for rate in cfg['dense_uniform_candidates_per_minute']:
            totals=dict(tp=0,npred=0,nref=0,naive_hits=0,adaptive_tp=0)
            for item in items:
                segs=[dict(start_s=float(a),end_s=float(b),label=s['label']) for s in item['segments'] for a,b in zip(np.linspace(s['start_s'],s['end_s'],refinement+1)[:-1],np.linspace(s['start_s'],s['end_s'],refinement+1)[1:])]
                refs=make_refs(segs);truth=np.array([r['time_s'] for r in refs])
                cand=uniform(math.ceil(item['duration_s']/60*rate),item['duration_s'])
                totals['tp']+=len(match(cand,truth,1)[0]);totals['npred']+=len(cand);totals['nref']+=len(refs)
                totals['adaptive_tp']+=len(match(cand,truth,[r['adaptive_tol_s'] for r in refs])[0])
                totals['naive_hits']+=int((np.min(np.abs(truth[:,None]-cand[None,:]),axis=1)<=1+1e-9).sum())
            dense.append(dict(synthetic_refinement=refinement,candidates_per_minute=rate,**metrics(totals['tp'],totals['npred'],totals['nref']),
                              naive_many_to_one_recall=totals['naive_hits']/totals['nref'],adaptive_recall=totals['adaptive_tp']/totals['nref']))
    table(out/'dense_prediction_stress.csv',dense)
    secondary=[]
    for method in sorted(predictions[items[0]['id']]):
        tp=nr=npred=0
        for item in items:
            cand=predictions[item['id']][method][str(cfg['primary_budget_per_minute'])]
            truth=[r['time_s'] for r in item['boundaries'] if r['changed_label']]
            tp+=len(match(cand,truth,1)[0]);nr+=len(truth);npred+=len(cand)
        secondary.append(dict(method=method,**metrics(tp,npred,nr)))
    table(out/'changed_label_only_secondary.csv',secondary)
    # Validation re-reads saved predictions and independently checks totals/counts.
    saved=json.loads((out/'predictions.json').read_text(encoding='utf-8'))
    assert sum(len(i['segments']) for i in items)==sum(label_counts.values())
    assert all(r['tp']<=min(r['n_pred'],r['n_ref']) and r['fp']>=0 and r['fn']>=0 for r in rows)
    assert all(len(saved[i['id']][m][str(b)])==len(set(saved[i['id']][m][str(b)])) for i in items for m in saved[i['id']] for b in cfg['candidate_budgets_per_minute'])
    assert all(sha(ROOT/p)==h for p,h in hashes.items())
    for item in items:
        assert sha(ROOT/item['label'])==item['label_sha256']
    checks=dict(status='passed',videos=len(items),segments=sum(len(i['segments']) for i in items),boundaries=sum(len(i['boundaries']) for i in items),
                changed_label_boundaries=sum(r['changed_label'] for i in items for r in i['boundaries']),exact_normalized_labels=len(label_counts),
                singleton_labels=sum(v==1 for v in label_counts.values()),source_groups=len({i['source_group'] for i in items}),
                reused_feature_caches=sum(r['reused'] for r in receipts.values()),new_feature_caches=sum(not r['reused'] for r in receipts.values()),
                minutes=sum(i['duration_s'] for i in items)/60,methods=len(predictions[items[0]['id']]),conditions=len(rows),model_calls=0,
                checks=['video/CSV/review/audit hashes verified','review completion and intervals checked','one-to-one TP bounds','unique predictions',
                        'saved prediction counts','execution source hashes unchanged','reference hashes unchanged'],elapsed_seconds=time.perf_counter()-started)
    dump(out/'validation.json', checks)
    print(json.dumps(dict(event='complete',**checks)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args();run(HERE/'runs'/args.run_id,args.workers)
