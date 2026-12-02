"""S15P31E109-375 20회차: 학습 구간 수(26·50·72·105)에 따른 개발 점수(임베딩+움직임 LightGBM). 잠금 세트는 쓰지 않는다.
변형: 문맥 ±3초(기본) / ±6초."""
import functools
import json
import random
import sys

import numpy as np

import lab
import learn
import motion
import run_iter as ri
import shape_learn as sl

it = sys.argv[1]
B16 = "ViT-B-16_laion2b_s34b_b88k"
items = learn.train_items()
allv = sorted(v for v in items if (lab.WORK / "emb" / B16 / f"{v}.npy").exists() and (lab.WORK / "frames_4fps_320g" / v / "00000.jpg").exists())
dev = lab.dataset("dev")
for v in allv:
    motion.features(v)
order = allv[:]
random.Random(7).shuffle(order)
out = {}
for ctx in (3, 6):
    sl.CTX = ctx
    fn = functools.lru_cache(maxsize=None)(lambda v: sl.channels(v, models=("b16",), kts=False, motion=True))
    for n in (26, 50, 72, len(order)):
        tr = {v: items[v] for v in order[:n]}
        ma, mo = sl.fit(tr, fn)
        prob = {v: np.concatenate([[0], sl.strength(ma.predict(fn(v)), mo.predict(fn(v)), "obj_first")[1:]]) for v in dev}
        summ, res = lab.curve(prob, dev)
        prev = ri.best_so_far()
        lab.log_iteration(dict(iteration=it, hypothesis="학습 구간 수·문맥 길이에 따른 움직임 학습 S1(개발만)", config=f"gbm_emb+motion|ctx{ctx}|n{n}",
                               **summ, curve=res, tokens=0, protocol="train→dev", prev_best=(prev["config"], prev["main"]), adopted=bool(summ["main"] > prev["main"])))
        out[f"ctx{ctx}_n{n}"] = summ
        print(f"ctx{ctx} n={n}: main {summ['main']:.4f} A {summ['F_action']:.4f} O {summ['F_object']:.4f}", flush=True)
(lab.HERE / "runs" / f"scale_dev_{it}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
