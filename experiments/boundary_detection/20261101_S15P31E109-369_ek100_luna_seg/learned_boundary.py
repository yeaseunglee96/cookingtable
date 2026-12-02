"""S15P31E109-369: S1 변화 점수와 Luna 라벨 변화를 입력으로 경계를 맞히는 작은 분류기(사후 시험, 모델 API 호출 없음).

학습 자료와 평가 자료를 영상 단위로 완전히 나눈다(EK: 개발→확인, 로보터블: 요리 A↔B).
입력(경계 후보 i = 초 i-0.5마다):
- S1: ViT-B-16 CLIP 코사인 거리(창 1·2·4초)와 영상 안 백분위
- Luna(--run): 수준별(action·verb·family·object·core) 변화 여부와 ±1초 안 변화 여부, 앞·뒤 동사 묶음 원-핫
정답 y = ±1초 안에 사람 정답 경계가 있으면 1.
문턱: 학습 영상만으로 4겹 교차 예측을 만들어 ±2초 F1이 가장 큰 문턱을 고른 뒤, 학습 전체로 다시 맞춘 모델에 그 문턱을 쓴다.
실행: python learned_boundary.py --train selection_robotable_A.json --test selection_robotable_B.json --run-train rt_g4x4c240b128 --run-test rt_g4x4c240b128
"""
import argparse
import json
import pathlib
import random

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from compare import load
from ek_eval import match_boundaries
from evaluate_runs import FAMILY, dense, keys
from s1_signals import MODEL, PRETRAINED, WORK, scores

HERE = pathlib.Path(__file__).resolve().parent
FAMS = sorted(set(FAMILY.values()))
LEVELS = ("action", "verb", "family", "object", "core")


def feats(v, run, dur):
    e = np.load(WORK / "emb" / f"{MODEL}_{PRETRAINED}" / f"{v}.npy")
    n = len(e)
    cols = []
    for w in (1, 2, 4):
        s = scores(e, w)
        cols += [s, np.argsort(np.argsort(s)) / max(1, n - 1)]
    if run:
        rows = dense(json.loads((HERE / "runs" / run / v / "labels.json").read_text(encoding="utf-8")), int(dur))
        rows = (rows + [rows[-1]] * n)[:n]
        for lv in LEVELS:
            k = keys(rows, lv)
            ch = np.array([0.0] + [float(k[i] != k[i - 1]) for i in range(1, n)])
            cols += [ch, np.maximum(np.roll(ch, 1), np.roll(ch, -1))]
        fam = [FAMILY.get(r.get("verb"), "misc") for r in rows]
        for f in FAMS:
            cols += [np.array([0.0] + [float(fam[i - 1] == f) for i in range(1, n)]), np.array([float(x == f) for x in fam])]
    return np.stack(cols, 1)


def labels(n, ref):
    y = np.zeros(n)
    for i in range(1, n):
        if any(abs(b - (i - 0.5)) <= 1.0 for b in ref):
            y[i] = 1
    return y


def decode(p, dur, tau, gap=2):
    order = np.argsort(-p)
    chosen = []
    for i in order:
        if p[i] < tau:
            break
        if i >= 1 and 1 < i - 0.5 < dur - 1 and all(abs(i - j) >= gap for j in chosen):
            chosen.append(int(i))
    return sorted(i - 0.5 for i in chosen)


def f1(preds, ref, vids, tol):
    tp = sum(len(match_boundaries(preds[v], ref[v], tol)) for v in vids)
    n = sum(len(preds[v]) for v in vids); m = sum(len(ref[v]) for v in vids)
    return 2 * tp / (n + m) if n + m else 0.0


def model():
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, random_state=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--run-train")
    ap.add_argument("--run-test")
    a = ap.parse_args()
    sets = {}
    for name, sel_f, run in (("train", a.train, a.run_train), ("test", a.test, a.run_test)):
        sel = json.loads((HERE / sel_f).read_text(encoding="utf-8"))
        dur, ref = load(sel)
        vids = [v for v in sel["videos"] if not run or (HERE / "runs" / run / v / "summary.json").exists()]
        X = {v: feats(v, run, dur[v]) for v in vids}
        sets[name] = (vids, dur, ref, X)
    vids, dur, ref, X = sets["train"]
    rng = random.Random(0)
    order = vids[:]; rng.shuffle(order)
    folds = [order[k::4] for k in range(4)]
    oof = {}
    for fo in folds:
        tr = [v for v in vids if v not in fo]
        m = model().fit(np.concatenate([X[v] for v in tr]), np.concatenate([labels(len(X[v]), ref[v]) for v in tr]))
        for v in fo:
            oof[v] = m.predict_proba(X[v])[:, 1]
    taus = np.linspace(0.05, 0.9, 35)
    tau = max(taus, key=lambda t: f1({v: decode(oof[v], dur[v], t) for v in vids}, ref, vids, 2.0))
    m = model().fit(np.concatenate([X[v] for v in vids]), np.concatenate([labels(len(X[v]), ref[v]) for v in vids]))
    tv, tdur, tref, tX = sets["test"]
    preds = {v: decode(m.predict_proba(tX[v])[:, 1], tdur[v], tau) for v in tv}
    rr = random.Random(20261101)
    rnd = []
    for _ in range(200):
        rp = {v: sorted(rr.uniform(1, tdur[v] - 1) for _ in preds[v]) for v in tv}
        rnd.append(f1(rp, tref, tv, 2.0))
    res = {"train": a.train, "test": a.test, "run_train": a.run_train, "run_test": a.run_test, "tau": round(float(tau), 3),
           "train_oof_f1_2": round(f1({v: decode(oof[v], dur[v], tau) for v in vids}, ref, vids, 2.0), 4),
           "test_videos": len(tv), "pred_per_min": round(sum(len(p) for p in preds.values()) / sum(tdur[v] for v in tv) * 60, 2),
           **{f"test_f1_{t:g}": round(f1(preds, tref, tv, t), 4) for t in (1.0, 2.0, 3.0)}, "test_random_f1_2": round(sum(rnd) / len(rnd), 4)}
    name = f"learned_{pathlib.Path(a.train).stem}_to_{pathlib.Path(a.test).stem}_{a.run_test or 's1only'}.json"
    (HERE / "runs" / name).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
