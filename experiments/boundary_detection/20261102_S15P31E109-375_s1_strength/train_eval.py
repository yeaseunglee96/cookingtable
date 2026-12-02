"""S15P31E109-375: 학습 구간으로만 학습하고 개발 세트에 적용(개발 정답은 학습에 쓰지 않음).
실행: python train_eval.py <회차> <설정 ...>   설정: tcn_b16 | gbm_b16 | gbm_b16_kts
"""
import sys
import time

import numpy as np

import lab
import learn
import run_iter as ri
import shape_learn as sl

B16 = "ViT-B-16_laion2b_s34b_b88k"


def main():
    it, names = sys.argv[1], sys.argv[2:]
    train = {v: x for v, x in learn.train_items().items() if (lab.WORK / "emb" / B16 / f"{v}.npy").exists()}
    dev = lab.dataset("dev")
    for name in names:
        t0 = time.time()
        if name.startswith("tcn"):
            P = {}
            preds = []
            for seed in range(3):
                m = learn.fit(train, [B16], epochs=40, seed=seed)
                preds.append({v: learn.predict(m, v) for v in dev})
            P = {v: (np.mean([p[v][0] for p in preds], 0), np.mean([p[v][1] for p in preds], 0)) for v in dev}
        else:
            kw = dict(models=("b16",), kts=name.endswith("kts"))
            P = sl.train_only(lambda v: sl.channels(v, **kw), train)[1]
        for mode in ("action", "obj_first", "sum"):
            scores = {v: np.concatenate([[0], sl.strength(P[v][0], P[v][1], mode)[1:]]) for v in dev}
            summ, res = lab.curve(scores, dev)
            prev = ri.best_so_far()
            row = dict(iteration=it, hypothesis=f"학습 구간 {len(train)}개(약 {len(train) * 3}분)로 학습, 개발에 적용", config=f"{name}:{mode}",
                       **summ, curve=res, eval_s=round(time.time() - t0, 1), tokens=0, protocol="train→dev",
                       prev_best=(prev["config"], prev["main"]) if prev else None, adopted=bool(prev is None or summ["main"] > prev["main"]))
            lab.log_iteration(row)
            print(f"{name}:{mode:10s} n_train={len(train)} main {summ['main']:.4f}  A {summ['F_action']:.4f}@{summ['d_action']}  "
                  f"O {summ['F_object']:.4f}@{summ['d_object']}", flush=True)


if __name__ == "__main__":
    main()
