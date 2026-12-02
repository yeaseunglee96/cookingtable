"""Score-level fusion: InternVideo-Next change curve + colour / motion / Gemma / CLIP signals.

    python fusion.py --run 20261022_fusion_v1                    (computer_vision env)
    python run.py spreadsheet --run 20261022_fusion_v1 --reps 1000

Per-second change curves (1 fps grid of the Gemma cache, t = 0..n-1):
  ivn     window change (w 2 s) on InternVideo-Next 4 s clip vectors
  gemma   window change (w 3 s) on per-frame EmbeddingGemma vectors
  clip    window change (w 3 s) on CLIP ViT-B/32 ROI vectors (s1bench cache)
  hist    window change (w 3 s) on HSV colour histograms (8x4x4 bins, sqrt-normalised = Hellinger),
          computed on the s1bench ROI decode (VideoContext.bgr4, 4 fps, 1 fps frame t = 4t)
  motion  s1bench frame-difference onset score (methods.peak_score(diff_energy), 4 fps ROI grey),
          per second = max over 4 fps frames 4t-2 .. 4t+1
Each curve is standardised per video (median, MAD) and clipped to [-3, 10]; fused score = weighted
sum; candidates = s1bench take(ranked_peaks(score, gap=3)). Fixed combinations use equal weights
(no tuning). The 'cv' row picks extra-signal weights from {0, .25, .5, 1} (ivn fixed at 1) on the
other three -91 source-group folds by mean spreadsheet F1 (2/4/8 per min x 1/3/5 s) and applies them
to the held-out fold, so its labels never choose its own weights. All other rows read no labels.
"""
import argparse
import itertools
import json

import cv2
import numpy as np

import window_sweep as WS

M, R = WS.M, WS.R
SIGNALS = ['ivn', 'gemma', 'clip', 'hist', 'motion']
FIXED = {'ivn': {'ivn': 1}, 'gemma': {'gemma': 1}, 'clip': {'clip': 1}, 'hist': {'hist': 1}, 'motion': {'motion': 1},
         'ivn+gemma': {'ivn': 1, 'gemma': 1}, 'ivn+clip': {'ivn': 1, 'clip': 1}, 'ivn+hist': {'ivn': 1, 'hist': 1},
         'ivn+motion': {'ivn': 1, 'motion': 1}, 'ivn+hist+motion': {'ivn': 1, 'hist': 1, 'motion': 1},
         'all5': {s: 1 for s in SIGNALS}}
GRID = [0, .25, .5, 1]


def hsv_hist(bgr):
    h = cv2.calcHist([cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [8, 4, 4], [0, 180, 0, 256, 0, 256]).ravel()
    return np.sqrt(h / max(h.sum(), 1))


def standardise(s):
    med = np.median(s)
    mad = np.median(np.abs(s - med)) * 1.4826 + 1e-9
    return np.clip((s - med) / mad, -3, 10)


def curves(sample, n, ivn, gemma, clip):
    ctx = M.VideoContext(sample)
    bgr, blur = ctx.bgr4, ctx.blur4
    idx = np.minimum(np.arange(n) * 4, len(bgr) - 1)
    hist = np.stack([hsv_hist(bgr[i]) for i in idx])
    energy = np.array([0.] + [M.diff_energy(blur[i], blur[i - 1]) for i in range(1, len(blur))])
    ps = M.peak_score(energy, 4)
    motion = np.array([ps[max(0, 4 * t - 2):min(len(ps), 4 * t + 2)].max() if 4 * t - 2 < len(ps) else 0. for t in range(n)])
    out = {'ivn': WS.window_change(ivn, 2), 'gemma': WS.window_change(gemma, 3), 'clip': WS.window_change(clip, 3),
           'hist': WS.window_change(hist, 3), 'motion': motion}
    return {k: standardise(v) for k, v in out.items()}


def cands(curv, weights, times, counts):
    score = sum(w * curv[s] for s, w in weights.items() if w)
    return M.take(times, M.ranked_peaks(times, score, gap=3), counts)


def mean_f1(vids, data, weights):
    vals = []
    for b in ['2', '4', '8']:
        for tol in [1., 3., 5.]:
            f = c = l = 0
            for v in vids:
                cc = cands(data[v]['curves'], weights, data[v]['times'], data[v]['counts'])[b]
                f += R.match(data[v]['gt'], cc, tol)['found'] if hasattr(R, 'match') else 0
                c += len(cc); l += len(data[v]['gt'])
            p, r = f / max(c, 1), f / max(l, 1)
            vals.append(2 * p * r / (p + r) if p and r else 0.)
    return float(np.mean(vals))


def main(args):
    from s1bench.evaluate import match
    R.match = match
    out = WS.HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    s13 = json.loads((WS.HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in R.load_manifest(R.ROOT)}
    with (R.SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        import csv
        sheets = {r['video_id']: r for r in csv.DictReader(f) if r['in_dataset'] == 'True'}
    folds, group91 = R.H.fold_map()
    data = {}
    for vid in sorted(s13):
        base = json.loads((WS.BASE / f'{vid}.json').read_text(encoding='utf-8'))
        with np.load(R.ROOT / s13[vid]['path']) as d:
            ivn = d['clip'].astype(np.float64)
        with np.load(R.H.FEATURES / f'{vid}.{R.H.TAG}.npz') as g:
            gemma = g['frames'].astype(np.float64)
        with np.load(R.H.FEATURES / f'{vid}.clip_vitb32_roi_1fps.npz') as c:
            clip = c['frames'].astype(np.float64)
        n = len(gemma)
        assert len(ivn) == n and len(clip) == n, vid
        data[vid] = dict(curves=curves(samples[vid], n, ivn, gemma, clip), times=np.arange(n, dtype=float), counts=base['budget_counts'],
                         fold=folds[group91[samples[vid].oid.removeprefix('sha256:')]], base=base,
                         gt=R.sheet_boundaries(R.SHEETS / sheets[vid]['labels_csv']))  # gt used only for the cv row
        print('curves', vid, flush=True)
    chosen = {}
    combos = [dict(ivn=1, **dict(zip(['gemma', 'clip', 'hist', 'motion'], w))) for w in itertools.product(GRID, repeat=4)]
    for fold in sorted({d['fold'] for d in data.values()}):
        train = [v for v in data if data[v]['fold'] != fold]
        best = max(combos, key=lambda w: mean_f1(train, data, w))
        chosen[fold] = best
        print('fold', fold, 'weights', best, flush=True)
    for vid, d in data.items():
        rec = dict(video_id=vid, oid=d['base']['oid'], duration_decoded_s=d['base']['duration_decoded_s'], budget_counts=d['counts'],
                   methods={m: d['base']['methods'][m] for m in WS.REFS})
        for name, w in FIXED.items():
            rec['methods'][f'fuse_{name}'] = cands(d['curves'], w, d['times'], d['counts'])
        rec['methods']['fuse_cv_weights'] = cands(d['curves'], chosen[d['fold']], d['times'], d['counts'])
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
        np.savez_compressed(out / f'curves_{vid}.npz', **d['curves'])
    (out / 'fusion_protocol.json').write_text(json.dumps(dict(signals=SIGNALS, fixed=FIXED, grid=GRID, cv_weights_by_fold={str(k): v for k, v in chosen.items()},
                                                              folds={v: d['fold'] for v, d in data.items()}, code_sha256=R.H.sha(__file__),
                                                              note='ivn window 2 s was itself chosen on these labels (window sweep)'), indent=1), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
