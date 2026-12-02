"""S1 boundary benchmark on the consolidated AI100 contextual relabel (data/context_labels.json).

Original-grouped 5-fold cross-validation. Every threshold / suppression / rate / model choice is fitted on the
training originals of a fold only (inner OOF scores for supervised models) and applied once to the held-out fold.
Primary metric: micro F1 at +-3 s, one-to-one maximum matching inside each clip, only within the labeled range.
"""
import argparse
import os
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
NATIVE = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs/native_extension_union_v1/predictions.json'
TOLS = (0, 1, 3, 5)
OBJ_TOL = int(os.environ.get('S1_OBJ_TOL', 1))  # decoder objective: +-3 s saturates on this dense reference (uniform grid F1 0.74)
SEED = int(os.environ.get('S1_SEED', 20261028))  # fold-assignment seed; alternates only for robustness reruns
FOLDS = 5
LABELS = os.environ.get('S1_LABELS', 'context_labels.json')  # rule variants written by label_audit.py


def read(p):
    return json.loads(Path(p).read_text('utf-8-sig'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- data

def load(cohort):
    d = read(HERE / 'data' / LABELS)
    clips = d['clips']
    bad = {c['original_sha256'] for c in clips if not c['protocol_compliant']}
    if cohort == 'primary':
        clips = [c for c in clips if c['original_sha256'] not in bad]
    out = []
    for c in clips:
        with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
            emb = z['embedding'].astype(np.float32)
            dif = z['difference'].astype(np.float32)
            ev = z['embedding_valid'].astype(bool)
            dv = z['difference_valid'].astype(bool)
        lab = np.array(c['labeled_samples'])
        mask = np.zeros(len(emb), bool)
        mask[lab] = True
        y = np.zeros(len(emb), np.int8)
        y[c['boundary_samples']] = 1
        # a boundary at i needs i-1 labeled too; candidate positions are labeled samples whose left neighbour is labeled
        cand = mask.copy()
        cand[0] = False
        cand[1:] &= mask[:-1]
        out.append(dict(id=c['clip_sha256'], original=c['original_sha256'], source=c['source'], emb=emb, dif=dif,
                        ev=ev, dv=dv, cand=cand, y=y, refs=np.array(c['boundary_samples'], float),
                        labeled_s=float(cand.sum())))
    return out


def folds(clips):
    origs = sorted({c['original'] for c in clips})
    rng = np.random.default_rng(SEED)
    rng.shuffle(origs)
    # balance labeled seconds per fold (long resume originals dominate otherwise)
    size = {o: sum(c['labeled_s'] for c in clips if c['original'] == o) for o in origs}
    load_ = [0.0] * FOLDS
    assign = {}
    for o in sorted(origs, key=lambda o: -size[o]):
        k = int(np.argmin(load_))
        assign[o] = k
        load_[k] += size[o]
    return assign


# ---------------------------------------------------------------- metric

def match(pred, ref, tol):
    """Maximum one-to-one matching of points within tol (greedy on sorted points is optimal on a line)."""
    pred, ref = sorted(pred), sorted(ref)
    i = j = tp = 0
    while i < len(pred) and j < len(ref):
        if abs(pred[i] - ref[j]) <= tol:
            tp += 1; i += 1; j += 1
        elif pred[i] < ref[j]:
            i += 1
        else:
            j += 1
    return tp


def augment_check(pred, ref, tol):
    owner = {}

    def visit(i, seen):
        for j, r in enumerate(ref):
            if j in seen or abs(pred[i] - r) > tol:
                continue
            seen.add(j)
            if j not in owner or visit(owner[j], seen):
                owner[j] = i
                return True
        return False
    for i in range(len(pred)):
        visit(i, set())
    return len(owner)


def prf(tp, n_pred, n_ref):
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_ref if n_ref else 0.0
    return dict(tp=tp, fp=n_pred - tp, fn=n_ref - tp, precision=p, recall=r, f1=2 * p * r / (p + r) if p + r else 0.0)


def score_set(clips, preds, tol=3):
    tp = n = m = 0
    for c in clips:
        p = preds[c['id']]
        tp += match(p, c['refs'], tol); n += len(p); m += len(c['refs'])
    return prf(tp, n, m)


def restrict(c, times):
    """Keep only predictions on candidate (labeled) positions; one per sample."""
    keep = sorted({int(round(t)) for t in times if 0 <= int(round(t)) < len(c['cand']) and c['cand'][int(round(t))]})
    return [float(t) for t in keep]


# ---------------------------------------------------------------- features / scores

def cosd(a, b):
    na = np.linalg.norm(a, axis=-1) + 1e-8
    nb = np.linalg.norm(b, axis=-1) + 1e-8
    return 1 - (a * b).sum(-1) / (na * nb)


def change_curves(c):
    e = c['emb']
    n = len(e)
    cs = np.vstack([np.zeros((1, e.shape[1]), np.float32), np.cumsum(e, 0)])
    curves = {}
    for k in (1, 2, 3, 5, 8):
        left = np.zeros_like(e); right = np.zeros_like(e)
        for i in range(n):
            a, b = max(0, i - k), min(n, i + k)
            left[i] = (cs[i] - cs[a]) / max(1, i - a) if i > a else e[i]
            right[i] = (cs[b] - cs[i]) / max(1, b - i)
        curves[f'win{k}'] = cosd(left, right)
    curves['step'] = np.r_[0, cosd(e[1:], e[:-1])]
    d = c['dif']
    curves['difnorm'] = np.linalg.norm(d, axis=1)
    return curves


def robust_norm(x, w=30):
    out = np.zeros_like(x)
    for i in range(len(x)):
        seg = x[max(0, i - w):i + w + 1]
        med = np.median(seg)
        mad = np.median(np.abs(seg - med)) + 1e-6
        out[i] = (x[i] - med) / mad
    return out


def motion_cols(c):
    with np.load(HERE / 'data/motion' / f"{c['id']}.npz", allow_pickle=False) as z:
        x = z['x'].astype(np.float32)
    n = len(c['emb'])
    assert len(x) == n
    g, chi = x[:, 33], x[:, 35]  # mot_gmean, hsv_chi2
    shifted = [np.array([v[i + o] if 0 <= i + o < n else 0.0 for i in range(n)]) for v in (g, chi) for o in (-2, -1, 1, 2)]
    dg = np.r_[0, np.diff(g)]
    return np.column_stack([x[:, :36], robust_norm(g), robust_norm(chi), dg] + shifted)


def flow_cols(c):
    with np.load(HERE / 'data/flow' / f"{c['id']}.npz", allow_pickle=False) as z:
        x = z['x'].astype(np.float32)
    n = len(c['emb'])
    assert len(x) == n
    l1, cos = x[:, 16], x[:, 17]
    shifted = [np.array([v[i + o] if 0 <= i + o < n else 0.0 for i in range(n)]) for v in (l1, cos) for o in (-1, 1)]
    return np.column_stack([x, robust_norm(l1), robust_norm(cos)] + shifted)


def hand_cols(c):
    with np.load(HERE / 'data/hand' / f"{c['id']}.npz", allow_pickle=False) as z:
        x = z['x'].astype(np.float32)
    assert len(x) == len(c['emb'])
    return np.column_stack([x, robust_norm(x[:, 5]), robust_norm(x[:, 12])])


def convnext_cols(c):
    with np.load(HERE / 'data/convnext' / f"{c['id']}.npz", allow_pickle=False) as z:
        m, g = z['mean'].astype(np.float32), z['grid'].astype(np.float32)  # [n,768], [n,8,768]
    n = len(c['emb'])
    assert len(m) == n
    cols = []
    for k in (1, 2, 3):
        a = np.array([m[max(0, i - k):i].mean(0) if i > 0 else m[0] for i in range(n)])
        b = np.array([m[i:min(n, i + k)].mean(0) for i in range(n)])
        v = cosd(a, b)
        cols += [v, robust_norm(v)]
    cell = np.vstack([np.zeros((1, 8)), cosd(g[1:], g[:-1])])  # per-cell step change
    nxt = np.vstack([cosd(g[1:], g[:-1]), np.zeros((1, 8))])
    cols += [cell.max(1), cell.mean(1), robust_norm(cell.max(1)), nxt.max(1)]
    return np.column_stack(cols + [cell])


def frame_features(c, pca=None, motion=False, flow=False, hand=False, convnext=False):
    cur = c.get('_curves') or change_curves(c)
    c['_curves'] = cur
    n = len(c['emb'])
    cols = []
    names = []
    for k, v in cur.items():
        rn = robust_norm(v)
        for off in (-3, -2, -1, 0, 1, 2, 3):
            cols.append(np.roll(v, -off)); names.append(f'{k}@{off}')
        cols.append(rn); names.append(f'{k}_rn')
        lm = np.array([v[i] >= v[max(0, i - 2):i + 3].max() for i in range(n)], float)
        cols.append(lm); names.append(f'{k}_peak')
    cols.append(c['dif'][:, :]);  # raw 45 difference statistics
    X = np.column_stack(cols)
    if pca is not None:
        de = np.r_[np.zeros((1, c['emb'].shape[1]), np.float32), np.diff(c['emb'], axis=0)]
        X = np.column_stack([X, pca.transform(np.abs(de)), pca.transform(c['emb'])])
    X[~c['ev']] = 0
    if motion:
        X = np.column_stack([X, motion_cols(c)])
    if flow:
        X = np.column_stack([X, flow_cols(c)])
    if hand:
        X = np.column_stack([X, hand_cols(c)])
    if convnext:
        X = np.column_stack([X, convnext_cols(c)])
    return X


# ---------------------------------------------------------------- decoders

def peaks(score, cand, thr, dist):
    n = len(score)
    s = np.where(cand, score, -np.inf)
    order = np.argsort(-s)
    taken = np.zeros(n, bool)
    out = []
    for i in order:
        if not np.isfinite(s[i]) or s[i] < thr:
            break
        if taken[max(0, i - dist + 1):i + dist].any():
            continue
        taken[i] = True
        out.append(float(i))
    return sorted(out)


def fit_decoder(clips, scores, min_precision=None):
    """Grid over threshold quantiles x min-distance on training clips only; returns best (thr, dist).
    min_precision: instead maximise F1 at +-3 s subject to precision at +-3 s >= min_precision (precision-first S1)."""
    allv = np.concatenate([scores[c['id']][c['cand']] for c in clips])
    qs = np.unique(np.quantile(allv, np.linspace(0.02, 0.98, 49)))
    best = (-1, None)
    for dist in (1, 2, 3, 4, 5, 6):
        for thr in qs:
            preds = {c['id']: peaks(scores[c['id']], c['cand'], thr, dist) for c in clips}
            if min_precision is None:
                f = score_set(clips, preds, OBJ_TOL)['f1']
            else:
                s3 = score_set(clips, preds, 3)
                f = s3['f1'] if s3['precision'] >= min_precision else -1
            if f > best[0]:
                best = (f, (float(thr), dist))
    return best[1], best[0]


# ---------------------------------------------------------------- methods

def m_native(train, test, ctx):
    nat = ctx['native']
    return {c['id']: restrict(c, nat[c['id']]['predictions_raw']) for c in test}, {}


def m_uniform(train, test, ctx):
    best = (-1, 1)
    for k in range(1, 9):
        for phase in range(k):
            preds = {c['id']: [float(i) for i in np.flatnonzero(c['cand']) if i % k == phase] for c in train}
            f = score_set(train, preds, OBJ_TOL)['f1']
            if f > best[0]:
                best = (f, (k, phase))
    k, phase = best[1]
    return {c['id']: [float(i) for i in np.flatnonzero(c['cand']) if i % k == phase] for c in test}, dict(period=k, phase=phase, train_f1=best[0])


def unsupervised(curve):
    def m(train, test, ctx):
        sc = {c['id']: robust_norm(change_curves(c)[curve] if '_curves' not in c else c['_curves'][curve]) for c in train + test}
        (thr, dist), f = fit_decoder(train, sc)
        ctx['scores'].update({c['id']: sc[c['id']] for c in test})
        return {c['id']: peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, train_f1=f)
    return m


def make_model(kind):
    if kind == 'logreg':
        return lambda: _Pipe(LogisticRegression(C=0.05, max_iter=2000, class_weight='balanced'))
    return lambda: _Pipe(HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                                        l2_regularization=1.0, random_state=SEED), scale=False)


class _Pipe:
    def __init__(self, model, scale=True):
        self.model, self.scale = model, (StandardScaler() if scale else None)

    def fit(self, X, y):
        if self.scale:
            X = self.scale.fit_transform(X)
        self.model.fit(X, y)
        return self

    def predict(self, X):
        if self.scale:
            X = self.scale.transform(X)
        return self.model.predict_proba(X)[:, 1]


def context_cols(score):
    """Auto-context: first-stage score at neighbouring seconds and its local-peak shape."""
    n = len(score)
    cols = [np.array([score[i + o] if 0 <= i + o < n else 0.0 for i in range(n)]) for o in range(-5, 6)]
    peak = np.array([score[i] >= score[max(0, i - 1):i + 2].max() for i in range(n)], float)
    return np.column_stack(cols + [peak])


def supervised(kind, use_pca, stack=False, motion=False, flow=False, min_precision=None, hand=False, convnext=False):
    factory = make_model(kind)

    def design(clips, pca):
        return {c['id']: frame_features(c, pca, motion, flow, hand, convnext) for c in clips}

    def fit(clips, feats):
        X = np.vstack([feats[c['id']][c['cand']] for c in clips])
        y = np.concatenate([c['y'][c['cand']] for c in clips])
        return factory().fit(X, y)

    def inner_split(train, salt):
        origs = sorted({c['original'] for c in train})
        rng = np.random.default_rng(SEED + salt); rng.shuffle(origs)
        return {o: i % 4 for i, o in enumerate(origs)}

    def oof_scores(train, feats, salt):
        inner = inner_split(train, salt)
        oof = {}
        for k in range(4):
            tr = [c for c in train if inner[c['original']] != k]
            mdl = fit(tr, feats)
            for c in train:
                if inner[c['original']] == k:
                    oof[c['id']] = mdl.predict(feats[c['id']])
        return oof

    def m(train, test, ctx):
        pca = None
        if use_pca:
            E = np.vstack([c['emb'][c['cand']] for c in train])
            pca = PCA(16, random_state=SEED).fit(E)
        feats = design(train + test, pca)
        # inner OOF scores over training originals -> decoder fitted without seeing test or in-sample scores
        oof = oof_scores(train, feats, 1)
        mdl = fit(train, feats)
        sc = {c['id']: mdl.predict(feats[c['id']]) for c in test}
        if stack:
            feats2 = {c['id']: np.column_stack([feats[c['id']], context_cols(oof[c['id']])]) for c in train}
            feats2.update({c['id']: np.column_stack([feats[c['id']], context_cols(sc[c['id']])]) for c in test})
            oof = oof_scores(train, feats2, 2)
            mdl2 = fit(train, feats2)
            sc = {c['id']: mdl2.predict(feats2[c['id']]) for c in test}
        (thr, dist), f = fit_decoder(train, oof, min_precision)
        ctx.setdefault('scores', {}).update(sc)
        return {c['id']: peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, inner_oof_f1=f)
    return m


def subsampled(inner, frac, reps=3):
    """Learning curve: train on a random fraction of the fold's training originals (test fold unchanged).
    Repeats with different draws and keeps each rep's held-out predictions under its own key."""
    def m(train, test, ctx):
        origs = sorted({c['original'] for c in train})
        out = {}
        infos = []
        for r in range(reps):
            rng = np.random.default_rng(SEED + 100 + r)
            keep = set(rng.choice(origs, max(4, int(round(frac * len(origs)))), replace=False))
            p, info = inner([c for c in train if c['original'] in keep], test, ctx)
            infos.append(dict(info, originals=len(keep)))
            for k, v in p.items():
                out.setdefault(k, []).append(v)
        ctx.setdefault('reps', {}).update(out)
        return {k: v[0] for k, v in out.items()}, dict(reps=infos)
    return m


METHODS = {
    'B0_frozen_native_union': m_native,
    'B1_uniform_grid': m_uniform,
    'U1_step_change': unsupervised('step'),
    'U2_window2_change': unsupervised('win2'),
    'U3_pixel_difference': unsupervised('difnorm'),
    'S1_logreg_change': supervised('logreg', False),
    'S2_hgb_change': supervised('hgb', False),
    'S3_hgb_change_pca': supervised('hgb', True),
    'S4_hgb_pca_autocontext': supervised('hgb', True, stack=True),
    'S5_hgb_pca_motion': supervised('hgb', True, motion=True),
    'S6_logreg_motion': supervised('logreg', True, motion=True),
    'S7_hgb_pca_motion_flow': supervised('hgb', True, motion=True, flow=True),
    'S8_logreg_motion_flow': supervised('logreg', True, motion=True, flow=True),
    'S5p90_hgb_motion_precision90': supervised('hgb', True, motion=True, min_precision=0.90),
    'S9_hgb_pca_motion_hand': supervised('hgb', True, motion=True, hand=True),
    'S10_hgb_pca_motion_convnext': supervised('hgb', True, motion=True, convnext=True),
    **{f'L{int(f * 100)}_S5_train_fraction': subsampled(supervised('hgb', True, motion=True), f) for f in (0.25, 0.5, 0.75)},
    'S10p90_convnext_precision90': supervised('hgb', True, motion=True, convnext=True, min_precision=0.90),
}


def run(cohort, methods, tag):
    t0 = time.perf_counter()
    clips = load(cohort)
    assign = folds(clips)
    nat = {x['id']: x for x in read(NATIVE)}
    for x in nat.values():
        p = x['predictions']
        x['predictions_raw'] = (p if isinstance(p, dict) else eval(p))['extended_union']
    ctx = {'native': nat}
    results = {}
    for name in methods:
        tm = time.perf_counter()
        preds, params = {}, []
        ctx['scores'] = {}
        ctx['reps'] = {}
        for k in range(FOLDS):
            train = [c for c in clips if assign[c['original']] != k]
            test = [c for c in clips if assign[c['original']] == k]
            p, info = METHODS[name](train, test, ctx)
            preds.update(p); params.append(info)
        metrics = {str(t): score_set(clips, preds, t) for t in TOLS}
        per_fold = []
        for k in range(FOLDS):
            test = [c for c in clips if assign[c['original']] == k]
            per_fold.append(score_set(test, preds, 3)['f1'])
        per_fold1 = [score_set([c for c in clips if assign[c['original']] == k], preds, 1)['f1'] for k in range(FOLDS)]
        per_source = {}
        for src in ('pilot20', 'until1740', 'resume'):
            sub = [c for c in clips if c['source'].startswith(src)]
            if sub:
                per_source[src] = score_set(sub, preds, 3)
        # independent matching check on every clip at 3 s
        for c in clips:
            assert match(preds[c['id']], c['refs'], 3) == augment_check(preds[c['id']], list(c['refs']), 3)
        results[name] = dict(metrics=metrics, per_fold_f1_at3=per_fold, per_fold_f1_at1=per_fold1, per_source_at3=per_source, fold_params=params,
                             n_pred=sum(len(v) for v in preds.values()), wall_s=time.perf_counter() - tm,
                             predictions={k: v for k, v in preds.items()},
                             scores={k: np.round(v, 4).tolist() for k, v in ctx['scores'].items()},
                             rep_metrics=[{str(t): score_set(clips, {k: v[r] for k, v in ctx['reps'].items()}, t) for t in TOLS}
                                          for r in range(len(next(iter(ctx['reps'].values()))))] if ctx['reps'] else None)
        m, m1, m0 = metrics['3'], metrics['1'], metrics['0']
        print(f"{name:28s} @3 P {m['precision']:.3f} R {m['recall']:.3f} F1 {m['f1']:.3f} | @1 F1 {m1['f1']:.3f} | @0 F1 {m0['f1']:.3f} n={results[name]['n_pred']} {time.perf_counter() - tm:.1f}s", flush=True)
    labeled = sum(c['labeled_s'] for c in clips)
    out = dict(tag=tag, cohort=cohort, code_sha256=sha(__file__), labels=LABELS, labels_sha256=sha(HERE / 'data' / LABELS),
               seed=SEED, folds=FOLDS, fold_of_original=assign,
               clips=len(clips), originals=len(assign), labeled_seconds=labeled, references=int(sum(len(c['refs']) for c in clips)),
               reference_per_minute=sum(len(c['refs']) for c in clips) / (labeled / 60),
               methods=results, wall_s=time.perf_counter() - t0, human_reviewed=False, model_api_calls=0)
    (HERE / 'runs').mkdir(exist_ok=True)
    (HERE / 'runs' / f'{tag}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), 'utf8')
    print('saved', tag, f'{out["wall_s"]:.0f}s')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cohort', default='primary', choices=['primary', 'all'])
    ap.add_argument('--methods', default=','.join(METHODS))
    ap.add_argument('--tag', required=True)
    a = ap.parse_args()
    run(a.cohort, a.methods.split(','), a.tag)
