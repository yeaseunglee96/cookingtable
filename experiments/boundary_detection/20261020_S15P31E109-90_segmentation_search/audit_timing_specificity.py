"""Frozen-policy timing diagnostic at fixed predicted counts; no model calls.

Uniform-count and circular-phase controls are diagnostic counterfactuals, not
deployable policies. They do not select settings or alter the human labels.
"""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump, table, match


def evenly_spaced(count, duration):
    return np.arange(1, count + 1, dtype=float) * duration / (count + 1)


def circular_shift(times, duration, offset):
    return np.sort((np.asarray(times, float) + offset) % duration)


def counts(pred, refs):
    tp = len(match(pred, refs, 1)[0])
    return tp, len(pred), len(refs)


def f1(tp, n_pred, n_ref):
    return 2 * tp / max(1, n_pred + n_ref)


def spacing_cv(times, duration):
    gaps = np.diff(np.r_[0, times, duration])
    return float(np.std(gaps) / np.mean(gaps))


def main(run_names, output_name, samples=200, seed=90):
    assert samples > 1
    out = HERE / 'diagnostics' / output_name
    out.mkdir(parents=True, exist_ok=False)
    start_source = sha(Path(__file__))
    rows, summaries, inputs = [], [], {}
    for run_name in run_names:
        folder = HERE / 'runs' / run_name
        protocol = json.loads((folder / 'protocol.json').read_text(encoding='utf-8'))
        assert json.loads((folder / 'validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        items = {i['id']: i for i in protocol['inputs']}
        selected = json.loads((folder / 'selected_by_fold.json').read_text(encoding='utf-8'))
        keys = {(s['config_id'], vid) for s in selected for vid in items
                if protocol['fold_by_video'][vid] == s['fold']}
        pred = {}
        with gzip.open(folder / 'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                r = json.loads(line)
                key = r['config_id'], r['video_id']
                if key in keys:
                    assert key not in pred
                    pred[key] = r['times_s']
        assert set(pred) == keys
        inputs[run_name] = {name: sha(folder / name) for name in
                            ['protocol.json', 'selected_by_fold.json', 'predictions.jsonl.gz']}
        for objective in ['boundary_f1', 'interval_iou']:
            shifts_tp = np.zeros(samples, int)
            actual_tp = uniform_tp = n_pred = n_ref = 0
            for vid in sorted(items):
                i = items[vid]
                assert sha(ROOT / i['label']) == i['label_sha256']
                chosen = next(s for s in selected if s['objective'] == objective
                              and s['fold'] == protocol['fold_by_video'][vid])
                times = np.asarray(pred[chosen['config_id'], vid])
                refs = np.asarray([b['time_s'] for b in i['boundaries']])
                duration = i['duration_s']
                tp, npred, nref = counts(times, refs)
                utp = counts(evenly_spaced(npred, duration), refs)[0]
                # Identical deterministic phases per video/policy/run allow paired
                # comparisons. One common shift retains circular gap structure.
                rng = np.random.default_rng(seed + sorted(items).index(vid))
                phases = rng.uniform(0, duration, samples)
                stp = np.array([counts(circular_shift(times, duration, t), refs)[0] for t in phases])
                shifts_tp += stp
                actual_tp += tp
                uniform_tp += utp
                n_pred += npred
                n_ref += nref
                rows.append(dict(run=run_name, objective=objective, video_id=vid,
                                 duration_s=duration, shifted_mean_tp=float(stp.mean()),
                                 n_pred=npred, n_ref=nref, actual_tp=tp, uniform_tp=utp,
                                 actual_f1=f1(tp, npred, nref), uniform_f1=f1(utp, npred, nref),
                                 shifted_mean_f1=float(np.mean(2*stp/max(1,npred+nref))),
                                 predicted_gap_cv=spacing_cv(times,duration),
                                 human_gap_cv=spacing_cv(refs,duration)))
            shifted = 2*shifts_tp/max(1,n_pred+n_ref)
            actual = f1(actual_tp,n_pred,n_ref)
            summary = dict(run=run_name, objective=objective, n_pred=n_pred,n_ref=n_ref,
                           actual_tp=actual_tp,uniform_tp=uniform_tp,actual_f1=actual,
                           uniform_f1=f1(uniform_tp,n_pred,n_ref),
                           shifted_mean_f1=float(shifted.mean()),
                           shifted_f1_2_5=float(np.quantile(shifted,.025)),
                           shifted_f1_97_5=float(np.quantile(shifted,.975)),
                           excess_f1_over_phase_mean=actual-float(shifted.mean()))
            summaries.append(summary)
    table(out/'per_video.csv', rows)
    density=[]
    def bucket(row):
        rate=60*row['n_ref']/row['duration_s']
        return 'under_2_per_min' if rate<2 else '2_to_4_per_min' if rate<4 else 'at_least_4_per_min'
    for run in run_names:
        for objective in ['boundary_f1','interval_iou']:
            for name in ['under_2_per_min','2_to_4_per_min','at_least_4_per_min']:
                subset=[r for r in rows if r['run']==run and r['objective']==objective and bucket(r)==name]
                npred=sum(r['n_pred'] for r in subset);nref=sum(r['n_ref'] for r in subset)
                tp=sum(r['actual_tp'] for r in subset);utp=sum(r['uniform_tp'] for r in subset)
                shifted_tp=sum(r['shifted_mean_tp'] for r in subset)
                density.append(dict(run=run,objective=objective,human_density=name,videos=len(subset),
                    n_pred=npred,n_ref=nref,actual_tp=tp,uniform_tp=utp,shifted_mean_tp=shifted_tp,
                    actual_precision=tp/max(1,npred),actual_recall=tp/max(1,nref),actual_f1=f1(tp,npred,nref),
                    uniform_precision=utp/max(1,npred),uniform_recall=utp/max(1,nref),uniform_f1=f1(utp,npred,nref),
                    phase_mean_precision=shifted_tp/max(1,npred),phase_mean_recall=shifted_tp/max(1,nref),
                    phase_mean_f1=f1(shifted_tp,npred,nref),excess_recall_over_phase=(tp-shifted_tp)/max(1,nref)))
    table(out/'density_slices.csv',density)
    dump(out/'summary.json',summaries)
    lines = ['# Fixed-count timing specificity', '',
             'Frozen selected predictions only. Same per-video counts; no label merging, parameter selection, model inference or paid calls. Uniform interior spacing and 200 seeded circular shifts are diagnostic timing counterfactuals, not deployable models. Circular shifting preserves count and circular gaps but changes endpoint relationships. Phase ranges are descriptive null distributions, not independent generalization confidence intervals or calibrated significance tests. Original primary metric remains one-to-one boundary F1 at +/-1 second.', '',
             '| Run / selected policy | Actual F1 | Same-count uniform F1 | Phase mean F1 | Phase 2.5-97.5% range | Actual minus phase mean |',
             '|---|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append(f"| {s['run']} / {s['objective']} | {s['actual_f1']:.1%} | {s['uniform_f1']:.1%} | {s['shifted_mean_f1']:.1%} | {s['shifted_f1_2_5']:.1%}-{s['shifted_f1_97_5']:.1%} | {100*s['excess_f1_over_phase_mean']:+.1f}pp |")
    lines += ['', '[Density slices](density_slices.csv) keep counts fixed within each video, aggregate TP/counts before computing precision/recall/F1, and compare actual recall with mean phase-control recall. Fractional phase TP is an expectation over saved seeded shifts, not observed detector TP. Excess recall is a descriptive diagnostic, not a substitute primary metric.', '',
              'Boundary spacing CV includes the first/last intervals and is descriptive; zero means exactly uniform full-video spacing. High CV does not establish semantic correctness. Retain precision, recall, FP/minute, density/rarity slices, interval matching and original-frame inspection alongside this timing diagnostic.', '']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    assert sha(Path(__file__)) == start_source
    dump(out/'receipt.json',dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),
         execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
         source_sha256=start_source,input_hashes=inputs,samples=samples,seed=seed,
         videos_per_policy=len(items),per_video_rows=len(rows),model_calls=0,paid_calls=0,
         scope='Development-exposed frozen-policy fixed-count diagnostic, not independent final evaluation'))
    print(json.dumps(summaries))


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--runs',nargs='+',required=True)
    p.add_argument('--output-name',required=True)
    a=p.parse_args()
    main(a.runs,a.output_name)
