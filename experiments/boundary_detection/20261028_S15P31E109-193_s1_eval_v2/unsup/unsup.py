"""Unsupervised / fast S1 boundary baselines and repeated-action grouping (Task193, requested by the eval_v2 lane).

Boundary methods (registered into bench.METHODS, same folds / candidate seconds / outputs as every bench method):
  K1_kcpd_rbf_emb        ruptures KernelCPD (PELT, rbf, gamma = 1 / median squared distance per clip) on L2-normalised emb
  K2_kcpd_linear_emb     same, linear kernel
  K3_kcpd_rbf_emb_motion rbf on [normalised emb, standardised motion cols 0..35 scaled to the emb norm]
                         penalty: one value from a log grid chosen on the training fold only (F1 at bench.OBJ_TOL);
                         score (for budget recall) = number of grid penalties at which the second is a breakpoint
  A1_abd                 ABD (Du et al. CVPR 2022) change-point stage: moving-average smoothing of normalised emb ->
                         adjacent-second cosine similarity -> local minima kept by NMS over a window L (no threshold).
                         (smoothing w, window L) chosen on the training fold. No official code; written from the paper.
  A2_abd_refine          A1 + refinement: repeatedly merge the most similar adjacent segment pair (cosine of mean emb)
                         while its similarity >= tau, tau chosen on the training fold. The paper's refinement clusters
                         segments to a known action count K; K is unknown here, so tau replaces it.
Repetition (cook_runs.json, R4, AI labels): segment mean embeddings clustered with FINCH / TW-FINCH (own implementation
of Sarfraz et al. 2019/2021, first-neighbour rule; TW weights cosine distance by |t_i - t_j| / clip length).
  upper  segments = ground-truth cook runs
  real   segments = held-out predicted boundaries cutting the labeled spans; each run takes the majority cluster of its seconds
Metric: within-clip pairs of cook runs, same action <-> same cluster: accuracy, same-pair precision/recall/F1, each with a
random baseline that shuffles the predicted labels over the runs (same cluster sizes, 200 draws).
Usage: python unsup.py bench --labels R4|R0 ; python unsup.py eval ; python unsup.py repeat ; python unsup.py latency
"""
import sys
import time
import json
import shutil
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2))
import methods_v2  # noqa: E402,F401  imports torch before sklearn and puts bench on the path
import bench  # noqa: E402
import numpy as np  # noqa: E402
import ruptures as rpt  # noqa: E402

PENS = np.logspace(-2.5, 1.5, 33)
LABELS = {'R4': V2 / 'data/context_labels_R4.json', 'R0': methods_v2.PREV / 'data/context_labels.json'}
RUNS = HERE / 'runs'


def unit(e):
    return e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-8)


def signal(c, motion):
    x = unit(c['emb'])
    if motion:
        with np.load(bench.HERE / 'data/motion' / f"{c['id']}.npz", allow_pickle=False) as z:
            m = z['x'][:, :36].astype(np.float32)
        m = (m - m.mean(0)) / (m.std(0) + 1e-6) / np.sqrt(36)  # unit expected norm, same scale as the emb part
        x = np.column_stack([x, m])
    return x


def kcpd(x, kernel, pen):
    if len(x) < 3:
        return []
    params = None
    if kernel == 'rbf':
        d = ((x[:, None] - x[None]) ** 2).sum(-1)
        params = {'gamma': 1 / max(np.median(d[np.triu_indices(len(x), 1)]), 1e-6)}
    algo = rpt.KernelCPD(kernel=kernel, min_size=1, jump=1, params=params).fit(x)
    return [b for b in algo.predict(pen=pen) if b < len(x)]


CACHE = {}


def kcpd_path(c, kernel, motion):
    key = (c['id'], kernel, motion)
    if key not in CACHE:
        x = signal(c, motion)
        CACHE[key] = [kcpd(x, kernel, p) for p in PENS]
    return CACHE[key]


def kcpd_method(kernel, motion):
    def m(train, test, ctx):
        paths = {c['id']: kcpd_path(c, kernel, motion) for c in train + test}
        f = [bench.score_set(train, {c['id']: bench.restrict(c, paths[c['id']][j]) for c in train}, bench.OBJ_TOL)['f1']
             for j in range(len(PENS))]
        j = int(np.argmax(f))
        for c in test:
            s = np.zeros(len(c['emb']))
            for b in paths[c['id']]:
                s[b] += 1
            ctx['scores'][c['id']] = s + 1e-3 * np.r_[0, bench.cosd(c['emb'][1:], c['emb'][:-1])]  # tie-break only
        bpm = [sum(len(paths[c['id']][k]) for c in train) / sum(len(c['emb']) for c in train) * 60 for k in (0, j, -1)]
        return ({c['id']: bench.restrict(c, paths[c['id']][j]) for c in test},
                dict(pen=float(PENS[j]), train_f1=f[j], grid_bkps_per_min_lo_sel_hi=bpm))
    return m


def smooth(x, w):
    if w == 0:
        return x
    cs = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
    i = np.arange(len(x))
    lo, hi = np.maximum(0, i - w), np.minimum(len(x), i + w + 1)
    return (cs[hi] - cs[lo]) / (hi - lo)[:, None]


def abd_curve(c, w):
    """Change score at t = 1 - cos(smoothed x[t-1], smoothed x[t]); a boundary at t starts a new segment at t."""
    s = unit(smooth(unit(c['emb']), w))
    return np.r_[0.0, 1 - (s[1:] * s[:-1]).sum(1)]


def abd_points(score, L):
    """Local minima of similarity (= maxima of the change score) that are the maximum of their +-L window."""
    n = len(score)
    out = []
    for t in range(1, n):
        a, b = max(1, t - L), min(n, t + L + 1)
        if score[t] > 0 and score[t] >= score[a:b].max() and not (out and t - out[-1] <= L):
            out.append(t)
    return out


def refine(c, pts, tau):
    e = unit(c['emb'])
    cuts = [0] + list(pts) + [len(e)]
    while len(cuts) > 2:
        means = [unit(e[cuts[i]:cuts[i + 1]].mean(0, keepdims=True))[0] for i in range(len(cuts) - 1)]
        sims = [float(means[i] @ means[i + 1]) for i in range(len(means) - 1)]
        k = int(np.argmax(sims))
        if sims[k] < tau:
            break
        del cuts[k + 1]
    return cuts[1:-1]


ABD_W, ABD_L, ABD_TAU = (0, 1, 2, 4), (1, 2, 3, 4, 6, 8), (0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 1.01)


def abd_method(use_refine):
    def m(train, test, ctx):
        best = (-1, None)
        for w in ABD_W:
            cur = {c['id']: abd_curve(c, w) for c in train}
            for L in ABD_L:
                pts = {k: abd_points(v, L) for k, v in cur.items()}
                for tau in (ABD_TAU if use_refine else (None,)):
                    p = {c['id']: bench.restrict(c, refine(c, pts[c['id']], tau) if tau else pts[c['id']]) for c in train}
                    f = bench.score_set(train, p, bench.OBJ_TOL)['f1']
                    if f > best[0]:
                        best = (f, (w, L, tau))
        w, L, tau = best[1]
        out = {}
        for c in test:
            s = abd_curve(c, w)
            ctx['scores'][c['id']] = s
            pts = abd_points(s, L)
            out[c['id']] = bench.restrict(c, refine(c, pts, tau) if tau else pts)
        return out, dict(smooth_w=w, nms_L=L, tau=tau, train_f1=best[0])
    return m


NEW = {'K1_kcpd_rbf_emb': kcpd_method('rbf', False), 'K2_kcpd_linear_emb': kcpd_method('linear', False),
       'K3_kcpd_rbf_emb_motion': kcpd_method('rbf', True), 'A1_abd': abd_method(False), 'A2_abd_refine': abd_method(True)}
bench.METHODS.update(NEW)


def run_bench(track):
    tag = f'unsup_{track}'
    bench.LABELS = str(LABELS[track].resolve())
    bench.run('primary', list(NEW), tag)
    RUNS.mkdir(exist_ok=True)
    shutil.move(str(bench.HERE / 'runs' / f'{tag}.json'), str(RUNS / f'{tag}.json'))


# ---------------------------------------------------------------- frozen evaluator v2 on the new runs

def run_eval():
    import eval_v2 as ev
    tracks = {k: ev.load_track(v) for k, v in ev.TRACKS.items()}
    runs = ev.read(V2 / 'data/cook_runs.json')['clips']
    runs = {c: v for c, v in runs.items() if c in tracks['A_cook']}
    rng = np.random.default_rng(ev.SEED)
    entries = [(RUNS / 'unsup_R4.json', m, 'R4') for m in NEW] + [(RUNS / 'unsup_R0.json', m, 'R0') for m in NEW]
    out = dict(evaluator='eval_v2.py (frozen 2026-10-28, imported unchanged)', human_reviewed=False, results=[])
    for p, method, trained in entries:
        m = ev.read(p)['methods'][method]
        row = dict(run=p.name, method=method, trained_on=trained, tracks={})
        for k, t in tracks.items():
            row['tracks'][k] = ev.evaluate(k, t, m['predictions'], m.get('scores') or None, rng, runs if k == 'A_cook' else None)
        out['results'].append(row)
        a, b = row['tracks']['A_cook'], row['tracks']['B_hand']
        print(f"{method:24s} tr={trained} | A k@1 {a['tol1']['kappa']:.3f} F1@1 {a['tol1']['f1']:.3f}/{a['tol1']['random_f1']:.3f}"
              f" /min {a['per_min']:.1f} rep@3 {a['repetition']['recurrence_tol3']['recall']:.2f}/{a['repetition']['recurrence_tol3']['random_recall']:.2f}"
              f" | B k@1 {b['tol1']['kappa']:.3f} F1@1 {b['tol1']['f1']:.3f} /min {b['per_min']:.1f}", flush=True)
    (RUNS / 'eval_unsup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


# ---------------------------------------------------------------- repetition grouping

def finch(X, t=None, tw=False, req=None):
    """FINCH partitions (finest first). Each round links every item to its first neighbour (cosine distance, optionally
    time-weighted) and takes connected components; cluster means / mean times feed the next round. With req, the last
    partition with more than req clusters is merged one closest pair at a time down to req clusters (FINCH req_clust)."""
    X = unit(np.asarray(X, float))
    t = np.zeros(len(X)) if t is None else np.asarray(t, float)
    T = max(1.0, t.max() - t.min())
    labels = np.arange(len(X))
    parts = []

    def dist(Y, ty):
        D = 1 - unit(Y) @ unit(Y).T
        if tw:
            D = D * (np.abs(ty[:, None] - ty[None]) / T)
        np.fill_diagonal(D, np.inf)
        return D

    def means(lab):
        ks = np.unique(lab)
        return np.array([X[lab == k].mean(0) for k in ks]), np.array([t[lab == k].mean() for k in ks]), ks

    while True:
        Y, ty, ks = means(labels)
        if len(ks) < 2:
            break
        nn = dist(Y, ty).argmin(1)
        comp = np.arange(len(ks))  # union-find over first-neighbour edges

        def root(i):
            while comp[i] != i:
                comp[i] = comp[comp[i]]; i = comp[i]
            return i
        for i, j in enumerate(nn):
            comp[root(i)] = root(j)
        r = np.array([root(i) for i in range(len(ks))])
        _, new = np.unique(r, return_inverse=True)
        if len(np.unique(new)) == len(ks):
            break
        lab = new[np.searchsorted(ks, labels)]
        if req is not None and len(np.unique(lab)) < req <= len(ks):
            while len(np.unique(labels)) > req:  # merge closest pair from the previous partition
                Y, ty, ks = means(labels)
                D = dist(Y, ty)
                i, j = np.unravel_index(np.argmin(D), D.shape)
                labels = np.where(labels == ks[j], ks[i], labels)
            parts.append(labels.copy())
            return parts
        labels = lab
        parts.append(labels.copy())
    if req is not None:
        return parts + [np.zeros(len(X), int)] if req == 1 else parts
    return parts or [labels]


def pair_scores(pred, gold):
    i, j = np.triu_indices(len(gold), 1)
    ps, gs = pred[i] == pred[j], gold[i] == gold[j]
    tp = int((ps & gs).sum())
    return dict(n=len(i), correct=int((ps == gs).sum()), tp=tp, pred_same=int(ps.sum()), gold_same=int(gs.sum()))


def summarize(rows):
    n = sum(r['n'] for r in rows)
    tp, pp, gp = (sum(r[k] for r in rows) for k in ('tp', 'pred_same', 'gold_same'))
    p, r = tp / max(1, pp), tp / max(1, gp)
    return dict(pairs=n, accuracy=sum(r['correct'] for r in rows) / max(1, n), same_precision=p, same_recall=r,
                same_f1=2 * p * r / max(1e-9, p + r), gold_same_rate=gp / max(1, n))


def score_clips(assign, gold, rng, reps=200):
    """assign/gold: clip -> label arrays over its cook runs. Random: shuffle assign within each clip."""
    real = summarize([pair_scores(assign[c], gold[c]) for c in gold])
    rnd = [summarize([pair_scores(rng.permutation(assign[c]), gold[c]) for c in gold]) for _ in range(reps)]
    real['random'] = {k: float(np.mean([x[k] for x in rnd])) for k in ('accuracy', 'same_precision', 'same_recall', 'same_f1')}
    real['clusters_per_run'] = float(np.mean([len(np.unique(assign[c])) / len(assign[c]) for c in gold]))
    return real


def run_repeat():
    rng = np.random.default_rng(20261028)
    cr = bench.read(V2 / 'data/cook_runs.json')['clips']
    bench.LABELS = str(LABELS['R4'].resolve())
    clips = {c['id']: c for c in bench.load('primary')}
    cr = {k: v for k, v in cr.items() if k in clips and len(v) >= 2}
    gold = {k: np.unique([r['action'] for r in v], return_inverse=True)[1] for k, v in cr.items()}
    out = dict(clips=len(cr), runs=sum(len(v) for v in cr.values()), human_reviewed=False, conditions={})

    def cluster(feats, times, k_gold, variant):
        tw = variant.startswith('tw')
        if variant.endswith('oracleK'):
            return finch(feats, times, tw, req=k_gold)[-1]
        parts = finch(feats, times, tw)
        return parts[0] if variant.endswith('first') else parts[min(1, len(parts) - 1)]

    variants = ('finch_first', 'finch_second', 'finch_oracleK', 'twfinch_first', 'twfinch_oracleK')
    # upper bound: ground-truth runs as segments
    for v in variants:
        assign = {}
        for k, rr in cr.items():
            e = unit(clips[k]['emb'])
            F = [e[r['start']:r['end'] + 1].mean(0) for r in rr]  # cook_runs end is inclusive (label_audit.runs_of)
            assign[k] = cluster(F, [(r['start'] + r['end']) / 2 for r in rr], len(np.unique(gold[k])), v)
        out['conditions'][f'upper_gt_runs/{v}'] = score_clips(assign, gold, rng)
    # real: held-out predicted boundaries
    sources = {'S5_hgb_pca_motion': V2 / 'runs/R4_core.json', 'U1_step_change': V2 / 'runs/R4_core.json',
               'K1_kcpd_rbf_emb': RUNS / 'unsup_R4.json', 'A2_abd_refine': RUNS / 'unsup_R4.json'}
    labeled = {c['clip_sha256']: sorted(c['labeled_samples']) for c in bench.read(LABELS['R4'])['clips']}
    for name, p in sources.items():
        preds = bench.read(p)['methods'][name]['predictions']
        for v in ('finch_first', 'finch_second', 'twfinch_first'):
            assign = {}
            nseg = []
            for k, rr in cr.items():
                lab = labeled[k]
                cuts = set(int(x) for x in preds[k])
                segs, cur = [], [lab[0]]
                for i in lab[1:]:
                    if i != cur[-1] + 1 or i in cuts:
                        segs.append(cur); cur = [i]
                    else:
                        cur.append(i)
                segs.append(cur)
                e = unit(clips[k]['emb'])
                F = [e[s].mean(0) for s in segs]
                lab_seg = cluster(F, [np.mean(s) for s in segs], None, v) if len(segs) > 1 else np.zeros(1, int)
                sec = {i: lab_seg[j] for j, s in enumerate(segs) for i in s}
                assign[k] = np.array([np.bincount([sec[i] for i in range(r['start'], r['end'] + 1) if i in sec]).argmax() for r in rr])
                nseg.append(len(segs))
            res = score_clips(assign, gold, rng)
            res['pred_segments_per_clip'] = float(np.mean(nseg))
            out['conditions'][f'real_{name}/{v}'] = res
    for k, v in out['conditions'].items():
        print(f"{k:42s} acc {v['accuracy']:.3f} (rnd {v['random']['accuracy']:.3f}) sameF1 {v['same_f1']:.3f} "
              f"(rnd {v['random']['same_f1']:.3f}) P {v['same_precision']:.2f} R {v['same_recall']:.2f} cl/run {v['clusters_per_run']:.2f}")
    print('gold same-action pair rate', round(next(iter(out['conditions'].values()))['gold_same_rate'], 3), 'pairs',
          next(iter(out['conditions'].values()))['pairs'])
    RUNS.mkdir(exist_ok=True)
    (RUNS / 'repeat_unsup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


# ---------------------------------------------------------------- latency: boundary step only, features given

def run_latency():
    bench.LABELS = str(LABELS['R4'].resolve())
    clips = bench.load('primary')
    sel = bench.read(RUNS / 'unsup_R4.json')['methods']
    cat = {'id': None, 'emb': np.vstack([c['emb'] for c in clips])[:600]}
    mot_parts = []
    for c in clips:
        with np.load(bench.HERE / 'data/motion' / f"{c['id']}.npz", allow_pickle=False) as z:
            mot_parts.append(z['x'][:, :36].astype(np.float32))
    mot = np.vstack(mot_parts)[:600]
    assert len(cat['emb']) == 600

    def med(fp, key):
        return float(np.median([p[key] for p in fp]))

    def most(fp, key):
        v = [p[key] for p in fp]
        return max(set(v), key=v.count)
    x_e = unit(cat['emb'])
    x_m = np.column_stack([x_e, (mot - mot.mean(0)) / (mot.std(0) + 1e-6) / 6])
    jobs = {}
    for name, kern, x in (('K1_kcpd_rbf_emb', 'rbf', x_e), ('K2_kcpd_linear_emb', 'linear', x_e), ('K3_kcpd_rbf_emb_motion', 'rbf', x_m)):
        pen = med(sel[name]['fold_params'], 'pen')
        jobs[name] = (lambda x=x, kern=kern, pen=pen: kcpd(x, kern, pen))
    for name in ('A1_abd', 'A2_abd_refine'):
        fp = sel[name]['fold_params']
        w, L = most(fp, 'smooth_w'), most(fp, 'nms_L')
        tau = most(fp, 'tau')
        jobs[name] = (lambda w=w, L=L, tau=tau: (lambda p: refine(cat, p, tau) if tau else p)(abd_points(abd_curve(cat, w), L)))
    out = {}
    for name, f in jobs.items():
        f()
        ts = []
        for _ in range(5):
            t0 = time.perf_counter(); r = f(); ts.append(time.perf_counter() - t0)
        out[name] = dict(seconds_per_10min=float(np.median(ts)), min=float(min(ts)), boundaries=len(r))
        print(f'{name:24s} {np.median(ts) * 1000:8.1f} ms / 600 s  ({len(r)} boundaries)')
    import os
    import platform
    out['_env'] = dict(cpu=platform.processor(), threads=os.cpu_count(), note='features precomputed; one 600 s sequence built by '
                       'concatenating R4 clips; median of 5 after one warm-up; single process')
    (RUNS / 'latency_unsup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('step', choices=['bench', 'eval', 'repeat', 'latency'])
    ap.add_argument('--labels', choices=['R4', 'R0'])
    a = ap.parse_args()
    {'bench': lambda: run_bench(a.labels), 'eval': run_eval, 'repeat': run_repeat, 'latency': run_latency}[a.step]()
