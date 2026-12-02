"""S15P31E109-375 움직임 경로 개발 판단: 학습 구간(4fps 있음)으로 LightGBM을 학습해 개발 세트에 적용.
비교: (임베딩 곡선) 대 (임베딩 곡선 + 4fps 움직임). 학습형 확률을 S1 대신 쓰거나 Luna 결합에 더한다."""
import functools
import json
import sys
import time

import numpy as np

import lab
import learn
import run_iter as ri
import scorers as sc
import shape_learn as sl

it = sys.argv[1]
B16 = "ViT-B-16_laion2b_s34b_b88k"
train = {v: x for v, x in learn.train_items().items()
         if (lab.WORK / "emb" / B16 / f"{v}.npy").exists() and (lab.WORK / "frames_4fps_320g" / v / "00000.jpg").exists()}
dev = lab.dataset("dev")
import motion
for v in list(train) + list(dev):
    motion.features(v)
res_all = {}
for name, kw in (("emb", dict(models=("b16",), kts=False)), ("emb+motion", dict(models=("b16",), kts=False, motion=True))):
    t0 = time.time()
    fn = functools.lru_cache(maxsize=None)(lambda v, kw=kw: sl.channels(v, **kw))
    ma, mo = sl.fit(train, fn)
    P = {v: (ma.predict(fn(v)), mo.predict(fn(v))) for v in dev}
    for mode in ("obj_first", "sum"):
        prob = {v: np.concatenate([[0], sl.strength(*P[v], mode)[1:]]) for v in dev}
        variants = {f"{name}:{mode}": prob,
                    f"{name}:{mode}+lfuse120": {v: ri.lfuse(v, ("b120f",)) + sc.zn(prob[v]) for v in dev}}
        for cname, scores in variants.items():
            summ, res = lab.curve(scores, dev)
            prev = ri.best_so_far()
            row = dict(iteration=it, hypothesis=f"움직임(4fps) 경로: 학습 구간 {len(train)}개로 학습→개발", config=cname, **summ, curve=res,
                       tokens=0 if "lfuse" not in cname else "120장 라벨 재사용", protocol="train→dev", eval_s=round(time.time() - t0, 1),
                       prev_best=(prev["config"], prev["main"]) if prev else None, adopted=bool(summ["main"] > prev["main"]))
            lab.log_iteration(row)
            res_all[cname] = summ
            print(f"{cname:32s} n_train={len(train)} main {summ['main']:.4f} A {summ['F_action']:.4f}@{summ['d_action']} O {summ['F_object']:.4f}@{summ['d_object']}", flush=True)
(lab.HERE / "runs" / f"motion_dev_{it}.json").write_text(json.dumps(res_all, indent=1), encoding="utf-8")
