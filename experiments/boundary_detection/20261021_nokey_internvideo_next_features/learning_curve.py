"""Learning curve for the learned fusion models: F1 vs number of training videos (13 spreadsheet videos).

    python learning_curve.py --run 20261022_learning_curve_v1        (computer_vision env)

Reuses the cached 21-curve features of runs/20261022_learned_fusion_v1 (features_<video>.npz) and the
same models/hyper-parameters as learned_fusion.py. For each held-out -91 fold, training videos are
subsampled by source group from the remaining videos (boosted trees and logistic regression: the
other three folds; TCN: the other folds except its validation fold) with 3 random repeats per size.
Out-of-fold scores over all 13 videos are turned into candidates (take(ranked_peaks(gap=3))) and
scored against spreadsheet boundaries with the s1bench one-to-one matcher. No new features, no API.
"""
import argparse
import csv
import json

import numpy as np

import learned_fusion as LF

WS, M, R, H = LF.WS, LF.M, LF.R, LF.H
SIZES = [1, 2, 4, 6, 8, 99]  # 99 = every available training video
REPEATS = 3
TOLS = [1.0, 5.0]
BUDGETS = ['4', '8']


def load():
    src = WS.HERE / 'runs/20261022_learned_fusion_v1'
    s13 = json.loads((WS.HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in R.load_manifest(R.ROOT)}
    with (R.SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        sheets = {r['video_id']: r for r in csv.DictReader(f) if r['in_dataset'] == 'True'}
    folds, group91 = H.fold_map()
    items = []
    for vid in sorted(s13):
        with np.load(src / f'features_{vid}.npz') as d:
            X = d['X']
        gt = R.sheet_boundaries(R.SHEETS / sheets[vid]['labels_csv'])
        t = np.arange(len(X), dtype=float); b = np.asarray(gt)
        base = json.loads((src / 'candidates' / f'{vid}.json').read_text(encoding='utf-8'))
        items.append(dict(id=vid, group=samples[vid].source_group, fold=folds[group91[samples[vid].oid.removeprefix('sha256:')]],
                          times=t, counts=base['budget_counts'], X=X, Xc=LF.with_context(X), x={'F': X}, gt=gt,
                          y=np.exp(-0.5 * (t[:, None] - b[None]) ** 2).max(1).astype(np.float32),
                          ybin=(np.abs(t[:, None] - b[None]).min(1) <= 1.0).astype(int)))
    return items


def subsample(pool, n, rng):
    groups = sorted({it['group'] for it in pool})
    if n >= len(groups):
        return pool
    keep = set(rng.choice(groups, n, replace=False))
    return [it for it in pool if it['group'] in keep]


def f1_table(items, scores):
    out = {}
    for b in BUDGETS:
        for tol in TOLS:
            f = c = l = 0
            for it in items:
                cc = M.take(it['times'], M.ranked_peaks(it['times'], scores[it['id']], gap=3), it['counts'])[b]
                f += R.match_fn(it['gt'], cc, tol)['found']; c += len(cc); l += len(it['gt'])
            p, r = f / max(c, 1), f / max(l, 1)
            out[f'{b}/{tol:g}'] = 2 * p * r / (p + r) if p and r else 0.
    return out


def main(args):
    import torch
    from s1bench.evaluate import match
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    R.match_fn = match
    out = WS.HERE / 'runs' / args.run
    out.mkdir(parents=True, exist_ok=True)
    items = load()
    fold_ids = sorted({it['fold'] for it in items})
    rows = []
    for size in SIZES:
        for rep in range(REPEATS if size != 99 else 1):
            rng = np.random.default_rng(1000 * size + rep)
            sc = {m: {} for m in ['gbm', 'logreg', 'tcn']}
            ntrain = {m: [] for m in sc}
            for fold in fold_ids:
                test = [it for it in items if it['fold'] == fold]
                rest = [it for it in items if it['fold'] != fold]
                tr = subsample(rest, size, rng)
                Xtr = np.concatenate([it['Xc'] for it in tr]); ytr = np.concatenate([it['ybin'] for it in tr])
                lr = LogisticRegression(C=0.1, class_weight='balanced', max_iter=2000).fit(Xtr, ytr)
                gb = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, class_weight='balanced', random_state=0).fit(Xtr, ytr)
                for it in test:
                    sc['logreg'][it['id']] = lr.predict_proba(it['Xc'])[:, 1]
                    sc['gbm'][it['id']] = gb.predict_proba(it['Xc'])[:, 1]
                ntrain['gbm'].append(len(tr)); ntrain['logreg'].append(len(tr))
                val_fold = sorted({it['fold'] for it in rest}, key=lambda f: (f - fold) % 4)[0]
                val = [it for it in rest if it['fold'] == val_fold]
                tcn_tr = subsample([it for it in rest if it['fold'] != val_fold], size, rng)
                model, mean, std, _ = H.fit(tcn_tr, val, 'F', 104 + rep, 480)
                sc['tcn'].update(H.predict(model, test, 'F', mean, std))
                ntrain['tcn'].append(len(tcn_tr))
                del model
                torch.cuda.empty_cache()
            for m in sc:
                row = dict(model=m, size=size, repeat=rep, mean_train_videos=float(np.mean(ntrain[m])), **f1_table(items, sc[m]))
                rows.append(row)
                print(json.dumps(row), flush=True)
    with (out / 'learning_curve.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (out / 'protocol.json').write_text(json.dumps(dict(sizes_source_groups=SIZES, repeats=REPEATS, budgets=BUDGETS, tolerances=TOLS,
                                                       labels='spreadsheet', features='runs/20261022_learned_fusion_v1/features_*.npz',
                                                       code_sha256=H.sha(__file__), note='size = number of training source groups per fold; 99 = all'),
                                                  indent=1), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
