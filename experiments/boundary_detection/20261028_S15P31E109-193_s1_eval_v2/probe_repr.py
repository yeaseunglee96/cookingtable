"""Which per-second representation knows whether the cook is *cooking* (R4 state) in an unseen video?

Error analysis for Track A: S11 (state stacking) and S12 (TCN) did not beat S5, and a k-NN on MobileNet embeddings
predicts cook / non-cook at the majority rate. Probe each representation with the same classifier and original-level
5-fold CV (no video in both train and test); report ROC-AUC and balanced accuracy for cook vs non-cook.
Output: runs/probe_repr.json
"""
import torch  # noqa: F401  first: torch DLLs fail to load after sklearn on this PC (methods_v2 imports it)
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))
import bench  # noqa: E402
from methods_v2 import STATE, load_state, state_of, window  # noqa: E402


def reps(c, pca):
    e = c['emb']
    en = e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-8)
    out = {'mobilenet': en, 'mobilenet_clip_centered': en - en.mean(0)}
    with np.load(PREV / 'data/convnext' / f"{c['id']}.npz", allow_pickle=False) as z:
        cx = z[z.files[0]].astype(np.float32)
    out['convnext_cached'] = cx[:len(e)]
    m = bench.motion_cols(c)
    out['motion_hsv'] = m
    out['motion_hsv_window4'] = np.column_stack([m, window(m)])
    with np.load(HERE / 'data/clip' / f"{c['id']}.npz", allow_pickle=False) as z:  # extract_clip.py
        ce, zs = z['emb'], z['zs']
    out['clip'] = ce
    out['clip_clip_centered'] = ce - ce.mean(0)
    out['clip_zeroshot13'] = zs
    out['clip_centered+motion_window4'] = np.column_stack([ce - ce.mean(0), m, window(m)])
    s5 = bench.frame_features(c, pca, motion=True)
    out['s5_features_window4'] = np.column_stack([s5, window(s5)])
    return out


def main():
    load_state(HERE / 'data/context_labels_R4.json')
    clips = bench.load('primary')
    pca = bench.PCA(16, random_state=bench.SEED).fit(np.vstack([c['emb'][c['cand']] for c in clips]))
    data = {}
    for c in clips:
        s = state_of(c)
        keep = s >= 0
        for k, v in reps(c, pca).items():
            data.setdefault(k, []).append((v[keep], s[keep], c['original']))
    origs = sorted({c['original'] for c in clips}); rng = np.random.default_rng(20261028); rng.shuffle(origs)
    fold = {o: i % 5 for i, o in enumerate(origs)}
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
    (HERE / 'runs/probe_repr.json').write_text(json.dumps(dict(target='R4 cook vs non-cook per labeled second', folds='original-level 5',
                                                              human_reviewed=False, results=res), indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
