"""S13: S5 features + MediaPipe hand features (extract_mphand.py), probe + bench + frozen eval_v2 metrics.

  probe   same protocol as ../probe_repr.py (R4 cook vs non-cook per labeled second, original-level 5 folds, logreg/HGB)
          on hand features alone, with the +-4 s window, and added to the S5 window features -> runs/probe_hand.json
  bench   S5_hgb_pca_motion (re-run in the same call for a paired baseline) and S13_hgb_motion_mphand on R4 and R0
          (bench.run: same folds, inner OOF threshold, held-out predictions/scores) -> runs/hand_R4.json, runs/hand_R0.json
  eval    eval_v2.evaluate (frozen file, imported, not edited) on those runs -> runs/eval_hand.json
bench.frame_features(hand=True) reads bench.hand_cols; it is rebound here to the MediaPipe features in hand/data
(the S9 skin-proxy files in the previous experiment are untouched).
Usage: python hand/run_hand.py probe|bench|eval|all
"""
import torch  # noqa: F401  first: on this Windows PC torch DLLs fail to load after sklearn/cv2
import json
import shutil
import zlib
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
PREV = V2.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))
sys.path.insert(0, str(V2))

import bench  # noqa: E402
import eval_v2  # noqa: E402
from methods_v2 import load_state, state_of, window  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import balanced_accuracy_score, roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

LABELS = {'R4': V2 / 'data/context_labels_R4.json', 'R0': PREV / 'data/context_labels.json'}
METHODS = ['S5_hgb_pca_motion', 'S13_hgb_motion_mphand']


def raw_hand(c):
    with np.load(HERE / 'data' / f"{c['id']}.npz", allow_pickle=False) as z:
        x = z['x'].astype(np.float32)
        names = list(z['names'])
    assert len(x) == len(c['emb'])
    return x, names


def hand_cols(c):
    x, names = raw_hand(c)
    n = len(x)
    spd = np.maximum(x[:, names.index('wspd_before')], x[:, names.index('wspd_after')])
    jump = x[:, names.index('cen_jump')]
    shifted = [np.array([v[i + o] if 0 <= i + o < n else 0.0 for i in range(n)]) for v in (spd, jump) for o in (-1, 1)]
    return np.column_stack([x, bench.robust_norm(spd), bench.robust_norm(jump)] + shifted)


bench.hand_cols = hand_cols
bench.METHODS['S13_hgb_motion_mphand'] = bench.supervised('hgb', True, motion=True, hand=True)


def probe():
    load_state(LABELS['R4'])
    bench.LABELS = str(LABELS['R4'])
    clips = bench.load('primary')
    pca = bench.PCA(16, random_state=bench.SEED).fit(np.vstack([c['emb'][c['cand']] for c in clips]))
    data = {}
    for c in clips:
        s = state_of(c)
        keep = s >= 0
        h = hand_cols(c)
        s5 = bench.frame_features(c, pca, motion=True)
        reps = {'mphand': h, 'mphand_window4': np.column_stack([h, window(h)]),
                's5_features_window4': np.column_stack([s5, window(s5)]),
                's5_plus_mphand_window4': np.column_stack([s5, h, window(s5), window(h)])}
        for k, v in reps.items():
            data.setdefault(k, []).append((v[keep], s[keep], c['original']))
    origs = sorted({c['original'] for c in clips}); rng = np.random.default_rng(20261028); rng.shuffle(origs)
    fold = {o: i % 5 for i, o in enumerate(origs)}  # identical to probe_repr.py
    res = {}
    for k, parts in data.items():
        X = np.vstack([p[0] for p in parts]); y = np.concatenate([p[1] for p in parts])
        f = np.concatenate([[fold[p[2]]] * len(p[1]) for p in parts])
        out = {}
        for name, mk in (('logreg', lambda: LogisticRegression(C=0.1, max_iter=3000, class_weight='balanced')),
                         ('hgb', lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, class_weight='balanced',
                                                                        random_state=0))):
            p = np.zeros(len(y))
            for j in range(5):
                sc = StandardScaler().fit(X[f != j])
                p[f == j] = mk().fit(sc.transform(X[f != j]), y[f != j]).predict_proba(sc.transform(X[f == j]))[:, 1]
            out[name] = dict(auc=float(roc_auc_score(y, p)), balanced_acc=float(balanced_accuracy_score(y, p > 0.5)))
        res[k] = dict(dim=int(X.shape[1]), n=int(len(y)), cook_share=float(y.mean()), **out)
        print(f"{k:26s} d={X.shape[1]:4d} logreg AUC {out['logreg']['auc']:.3f} bAcc {out['logreg']['balanced_acc']:.3f} | "
              f"hgb AUC {out['hgb']['auc']:.3f} bAcc {out['hgb']['balanced_acc']:.3f}", flush=True)
    det = np.mean([np.mean(raw_hand(c)[0][:, 0] > 0) for c in clips])
    (HERE / 'runs').mkdir(exist_ok=True)
    (HERE / 'runs/probe_hand.json').write_text(json.dumps(dict(
        target='R4 cook vs non-cook per labeled second', folds='original-level 5 (same as probe_repr.py)', human_reviewed=False,
        mean_1fps_hand_detection_rate=float(det), results=res), indent=1), encoding='utf-8')


def run_bench():
    load_state(LABELS['R4'])
    for tr, lab in LABELS.items():
        bench.LABELS = str(lab)
        tag = f'hand_{tr}'
        bench.run('primary', METHODS, tag)
        (HERE / 'runs').mkdir(exist_ok=True)
        shutil.move(str(PREV / 'runs' / f'{tag}.json'), str(HERE / 'runs' / f'{tag}.json'))


def run_eval(entries=None, out_name='eval_hand.json'):
    tracks = {k: eval_v2.load_track(v) for k, v in eval_v2.TRACKS.items()}
    runs = eval_v2.read(V2 / 'data/cook_runs.json')['clips']
    runs = {c: v for c, v in runs.items() if c in tracks['A_cook']}
    entries = entries or [(HERE / f'runs/hand_{tr}.json', m, tr) for tr in LABELS for m in METHODS]
    out = dict(evaluator='eval_v2.evaluate (frozen 2026-10-28, imported; random-baseline seed per run|method|track)', human_reviewed=False, results=[])
    for p, method, trained in entries:
        m = eval_v2.read(p)['methods'][method]
        row = dict(run=str(p.relative_to(V2)), method=method, trained_on=trained, tracks={})
        for k, t in tracks.items():
            rng = np.random.default_rng([eval_v2.SEED, zlib.crc32(f'{p.name}|{method}|{k}'.encode())])  # same as eval_v2.main
            row['tracks'][k] = eval_v2.evaluate(k, t, m['predictions'], m.get('scores') or None, rng, runs if k == 'A_cook' else None)
        out['results'].append(row)
        a, b = row['tracks']['A_cook'], row['tracks']['B_hand']
        print(f"{method[:26]:26s} tr={trained:3s} | A F1@1 {a['tol1']['f1']:.3f} rnd {a['tol1']['random_f1']:.3f} k {a['tol1']['kappa']:.3f}"
              f" rep@3 {a['repetition']['recurrence_tol3']['recall']:.2f}/{a['repetition']['recurrence_tol3']['random_recall']:.2f}"
              f" | B F1@1 {b['tol1']['f1']:.3f} k {b['tol1']['kappa']:.3f} seg@.5 {b['segments']['0.5']['f1']:.3f}", flush=True)
    (HERE / 'runs' / out_name).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    step = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if step in ('probe', 'all'):
        probe()
    if step in ('bench', 'all'):
        run_bench()
    if step in ('eval', 'all'):
        run_eval()
