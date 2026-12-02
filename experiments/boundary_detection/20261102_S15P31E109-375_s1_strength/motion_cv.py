"""S15P31E109-375 움직임 가설 확인: 학습 구간 안 참가자 단위 겹 밖 예측으로 (임베딩 곡선) 대 (+4fps 움직임) 비교.
개발·잠금 세트는 4fps 프레임이 없어 이 비교는 학습 구간 안에서만 한다(개발 점수와 직접 비교하지 않음)."""
import json
import random
import sys

import numpy as np

import lab
import learn
import shape_learn as sl


def run(train, feat_fn, folds=4, seed=0):
    parts = sorted({x["participant"] for x in train.values()})
    random.Random(seed).shuffle(parts)
    P = {}
    for f in range(folds):
        hold = set(parts[f::folds])
        tr = {v: x for v, x in train.items() if x["participant"] not in hold}
        ma, mo = sl.fit(tr, feat_fn)
        for v, x in train.items():
            if x["participant"] in hold:
                X = feat_fn(v)
                P[v] = (ma.predict(X), mo.predict(X))
    return P


if __name__ == "__main__":
    train = learn.train_items()
    train = {v: x for v, x in train.items() if (lab.WORK / "emb/ViT-B-16_laion2b_s34b_b88k" / f"{v}.npy").exists()}
    import motion
    for v in train:
        motion.features(v)
    out = {}
    for name, kw in (("emb", dict(models=("b16",), kts=False)), ("emb+motion", dict(models=("b16",), kts=False, motion=True)),
                     ("motion_only", None)):
        if kw is None:
            def fn(v):
                mf = motion.features(v)
                n = len(lab.emb("ViT-B-16_laion2b_s34b_b88k", v))
                mf = np.vstack([mf, np.repeat(mf[-1:], max(0, n - len(mf)), 0)])[:n]
                dm = np.vstack([np.zeros((1, mf.shape[1])), np.abs(np.diff(mf, axis=0))])
                X = np.concatenate([mf, dm], 1)
                return np.concatenate([X] + [np.roll(X, k, 0) for k in range(-3, 4) if k], 1).astype(np.float32)
        else:
            fn = (lambda k: lambda v: sl.channels(v, **k))(kw)
        P = run(train, fn)
        for mode in ("action", "obj_first"):
            sc_ = {v: np.concatenate([[0], sl.strength(*P[v], mode)[1:]]) for v in train}
            summ, _ = lab.curve(sc_, train)
            out[f"{name}:{mode}"] = summ
            print(name, mode, summ, flush=True)
    s1 = {v: __import__("scorers").cos_change(lab.emb("ViT-B-16_laion2b_s34b_b88k", v), 3) for v in train}
    out["s1_b16w3"] = lab.curve(s1, train)[0]
    print("s1_b16w3", out["s1_b16w3"])
    (lab.HERE / "runs" / f"motion_cv_{len(train)}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
