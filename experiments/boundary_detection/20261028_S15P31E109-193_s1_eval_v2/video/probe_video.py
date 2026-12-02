"""Does a short-clip video encoder know whether a second is cooking (R4 state) in an unseen video?

Same probe as probe_repr.py: identical clips, labeled seconds, original-level 5-fold assignment (seed 20261028), logreg
(C 0.1, balanced) and HGB (balanced), ROC-AUC / balanced accuracy. Baselines motion_hsv_window4 and s5_features_window4
are recomputed here and must reproduce probe_repr.json. Video features from extract_video.py (data/<clip>.npz).
Output: runs/probe_video.json
"""
import torch  # noqa: F401  first: torch DLLs fail to load after sklearn on this PC
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
PREV = V2.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV)); sys.path.insert(0, str(V2))
import bench  # noqa: E402
from methods_v2 import load_state, state_of, window  # noqa: E402
from extract_video import COOK  # noqa: E402
from torchvision.models.video import S3D_Weights  # noqa: E402

CATS = S3D_Weights.KINETICS400_V1.meta['categories']
COOK_IDX = [CATS.index(c) for c in COOK]


def video(c):
    with np.load(HERE / 'data' / f"{c['id']}.npz", allow_pickle=False) as z:
        return {k: z[k].astype(np.float32) for k in ('s3d', 's3d_logits', 'r21d', 'r21d_logits')}


def cook_cols(logits):
    p = np.exp(logits - logits.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
    return np.column_stack([logits[:, COOK_IDX], np.log(p[:, COOK_IDX].sum(1) + 1e-9)])


def reps(c, pca):
    v = video(c)
    m = bench.motion_cols(c)
    mw = np.column_stack([m, window(m)])
    s5 = bench.frame_features(c, pca, motion=True)
    s5w = np.column_stack([s5, window(s5)])
    out = {'motion_hsv_window4': mw, 's5_features_window4': s5w}
    for k in ('s3d', 'r21d'):
        out[k] = v[k]
        out[f'{k}_clip_centered'] = v[k] - v[k].mean(0)
        out[f'{k}_k400_logits'] = v[f'{k}_logits']
        out[f'{k}_k400_cook24'] = cook_cols(v[f'{k}_logits'])
    out['s3d_centered+motion_window4'] = np.column_stack([out['s3d_clip_centered'], mw])
    out['s3d_cook24+motion_window4'] = np.column_stack([out['s3d_k400_cook24'], mw])
    out['s5_window4+s3d_centered'] = np.column_stack([s5w, out['s3d_clip_centered']])
    out['s5_window4+s3d_cook24'] = np.column_stack([s5w, out['s3d_k400_cook24']])
    out['s5_window4+r21d_cook24'] = np.column_stack([s5w, out['r21d_k400_cook24']])
    return out


def main():
    load_state(V2 / 'data/context_labels_R4.json')
    clips = bench.load('primary')
    pca = bench.PCA(16, random_state=bench.SEED).fit(np.vstack([c['emb'][c['cand']] for c in clips]))
    data = {}
    for c in clips:
        s = state_of(c)
        keep = s >= 0
        for k, v in reps(c, pca).items():
            assert len(v) == len(s), (k, len(v), len(s))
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
            per_fold = [float(roc_auc_score(y[f == j], p[f == j])) for j in range(5)]
            out[name] = dict(auc=float(roc_auc_score(y, p)), balanced_acc=float(balanced_accuracy_score(y, p > 0.5)), auc_per_fold=per_fold)
        res[k] = dict(dim=int(X.shape[1]), n=int(len(y)), cook_share=float(y.mean()), **out)
        print(f"{k:30s} d={X.shape[1]:4d} logreg AUC {out['logreg']['auc']:.3f} bAcc {out['logreg']['balanced_acc']:.3f} | "
              f"hgb AUC {out['hgb']['auc']:.3f} bAcc {out['hgb']['balanced_acc']:.3f} folds {np.round(out['hgb']['auc_per_fold'], 2)}", flush=True)
    (HERE / 'runs').mkdir(exist_ok=True)
    (HERE / 'runs/probe_video.json').write_text(json.dumps(dict(target='R4 cook vs non-cook per labeled second', folds='original-level 5 (probe_repr.py)',
                                                               cook_classes=COOK, human_reviewed=False, results=res), indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
