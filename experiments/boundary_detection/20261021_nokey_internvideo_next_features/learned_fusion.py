"""Option A: learned fusion of change curves, trained on spreadsheet labels (13 videos).

    python learned_fusion.py --run 20261022_learned_fusion_v1        (computer_vision env)
    python run.py spreadsheet --run 20261022_learned_fusion_v1 --reps 2000

Inputs per second (all label-free, standardised per video with fusion.standardise):
  window change at w in {1,2,3,4,6} s on InternVideo-Next 4 s clip vectors, EmbeddingGemma, CLIP ROI
  and HSV histograms (20 curves) + the s1bench motion onset curve = 21 curves.
Models, each trained out-of-fold over the -91 source-group folds (test fold k never trains):
  logreg   L2 logistic regression on the 21 curves at t, t+-1, t+-2, t+-4 (147 features),
           target |t - b| <= 1 s for a spreadsheet boundary b, balanced class weights, C = 0.1
  gbm      sklearn HistGradientBoosting on the same features (depth 3, 200 iterations, lr 0.05)
  tcn      the B/C/D TCN head recipe (learned-head run.py, unchanged) on the 21 curves; soft
           targets (sigma 1 s) from spreadsheet boundaries; validation fold (k+1)%4 for checkpoints
Scores become candidates with the s1bench rule take(ranked_peaks(score, gap=3)). Hyper-parameters were
fixed before running and not tuned. Reference rows are copied from the fusion run.
"""
import argparse
import json

import numpy as np

import fusion as FU

WS, M, R = FU.WS, FU.M, FU.R
H = R.H
WINDOWS = [1, 2, 3, 4, 6]
VECS = ['ivn', 'gemma', 'clip', 'hist']
SHIFTS = [0, -1, 1, -2, 2, -4, 4]


def features(vid, sample, s13):
    with np.load(R.ROOT / s13[vid]['path']) as d:
        ivn = d['clip'].astype(np.float64)
    with np.load(H.FEATURES / f'{vid}.{H.TAG}.npz') as g:
        gemma = g['frames'].astype(np.float64)
    with np.load(H.FEATURES / f'{vid}.clip_vitb32_roi_1fps.npz') as c:
        clip = c['frames'].astype(np.float64)
    n = len(gemma)
    ctx = M.VideoContext(sample)
    bgr, blur = ctx.bgr4, ctx.blur4
    hist = np.stack([FU.hsv_hist(bgr[i]) for i in np.minimum(np.arange(n) * 4, len(bgr) - 1)])
    energy = np.array([0.] + [M.diff_energy(blur[i], blur[i - 1]) for i in range(1, len(blur))])
    ps = M.peak_score(energy, 4)
    motion = np.array([ps[max(0, 4 * t - 2):min(len(ps), 4 * t + 2)].max() if 4 * t - 2 < len(ps) else 0. for t in range(n)])
    vecs = dict(ivn=ivn, gemma=gemma, clip=clip, hist=hist)
    names, cols = [], []
    for v in VECS:
        for w in WINDOWS:
            names.append(f'{v}_w{w}'); cols.append(FU.standardise(WS.window_change(vecs[v], w)))
    names.append('motion'); cols.append(FU.standardise(motion))
    return np.stack(cols, 1).astype(np.float32), names


def with_context(X):
    n = len(X)
    return np.concatenate([X[np.clip(np.arange(n) + s, 0, n - 1)] for s in SHIFTS], 1)


def main(args):
    import torch
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    out = WS.HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    s13 = json.loads((WS.HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in R.load_manifest(R.ROOT)}
    import csv
    with (R.SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        sheets = {r['video_id']: r for r in csv.DictReader(f) if r['in_dataset'] == 'True'}
    folds, group91 = H.fold_map()
    fusion_base = WS.HERE / 'runs/20261022_fusion_v1/candidates'
    items = []
    for vid in sorted(s13):
        cache = out / f'features_{vid}.npz'
        if cache.exists():
            with np.load(cache) as d:
                X, names = d['X'], list(d['names'])
        else:
            X, names = features(vid, samples[vid], s13)
            np.savez_compressed(cache, X=X, names=np.array(names))
        gt = R.sheet_boundaries(R.SHEETS / sheets[vid]['labels_csv'])
        t = np.arange(len(X), dtype=float)
        b = np.asarray(gt)
        y_soft = (np.exp(-0.5 * (t[:, None] - b[None]) ** 2).max(1) if len(b) else np.zeros(len(t))).astype(np.float32)
        y_bin = (np.abs(t[:, None] - b[None]).min(1) <= 1.0).astype(int) if len(b) else np.zeros(len(t), int)
        base = json.loads((fusion_base / f'{vid}.json').read_text(encoding='utf-8'))
        items.append(dict(id=vid, sample=samples[vid], group=samples[vid].source_group, fold=folds[group91[samples[vid].oid.removeprefix('sha256:')]],
                          times=t, counts=base['budget_counts'], X=X, Xc=with_context(X), y=y_soft, ybin=y_bin, gt=gt, base=base,
                          x={'F': X}))
        print('features', vid, X.shape, flush=True)
    scores = {m: {} for m in ['logreg', 'gbm', 'tcn']}
    receipts = []
    for fold in sorted({it['fold'] for it in items}):
        test = [it for it in items if it['fold'] == fold]
        rest = [it for it in items if it['fold'] != fold]
        Xtr = np.concatenate([it['Xc'] for it in rest]); ytr = np.concatenate([it['ybin'] for it in rest])
        lr = LogisticRegression(C=0.1, class_weight='balanced', max_iter=2000).fit(Xtr, ytr)
        gb = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, class_weight='balanced', random_state=0).fit(Xtr, ytr)
        for it in test:
            scores['logreg'][it['id']] = lr.predict_proba(it['Xc'])[:, 1]
            scores['gbm'][it['id']] = gb.predict_proba(it['Xc'])[:, 1]
        receipts.append(dict(fold=fold, model='logreg', train_ids=[i['id'] for i in rest], test_ids=[i['id'] for i in test],
                             top_coefficients=sorted(zip(map(float, lr.coef_[0][:len(names)]), names), reverse=True)[:8]))
        # TCN: validation fold for checkpoint selection, as in the learned-head recipe
        val_fold = sorted({it['fold'] for it in rest}, key=lambda f: (f - fold) % 4)[0]
        val = [it for it in rest if it['fold'] == val_fold]
        tr = [it for it in rest if it['fold'] != val_fold]
        ens = {it['id']: [] for it in test}
        for seed in [104, 205]:
            model, mean, std, r = H.fit(tr, val, 'F', seed, 480)
            for vid, s in H.predict(model, test, 'F', mean, std).items():
                ens[vid].append(s)
            r.update(fold=fold, model='tcn', seed=seed, train_ids=[i['id'] for i in tr], validation_ids=[i['id'] for i in val],
                     test_ids=[i['id'] for i in test])
            receipts.append({k: v for k, v in r.items() if k != 'history'})
            del model
            torch.cuda.empty_cache()
        for vid, s in ens.items():
            scores['tcn'][vid] = np.mean(s, 0)
        print('fold', fold, 'done', flush=True)
    for it in items:
        rec = dict(video_id=it['id'], oid=it['base']['oid'], duration_decoded_s=it['base']['duration_decoded_s'], budget_counts=it['counts'],
                   methods={m: it['base']['methods'][m] for m in ['ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'uniform', 'fuse_ivn', 'fuse_cv_weights', 'fuse_ivn+gemma']})
        for m, s in scores.items():
            rec['methods'][f'learn_{m}'] = M.take(it['times'], M.ranked_peaks(it['times'], s[it['id']], gap=3), it['counts'])
        (out / 'candidates' / f"{it['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'learned_protocol.json').write_text(json.dumps(dict(features=names, shifts=SHIFTS, folds={it['id']: it['fold'] for it in items},
                                                               training_labels='spreadsheet (row starts after the first)', receipts=receipts,
                                                               code_sha256=H.sha(__file__), hyperparameters_fixed_before_run=True), indent=1, default=str),
                                               encoding='utf-8')
    print('done', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
