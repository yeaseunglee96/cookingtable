"""S15P31E109-375 21회차: (가) 손 영역 광류 추가, (나) 움직임 S1 확률을 0.5fps Luna 결합에 더하기. 개발만, 학습은 final_B 목록."""
import functools
import json
import sys
import time

import numpy as np

import lab
import learn
import motion
import run_iter as ri
import scorers as sc
import shape_learn as sl

it = sys.argv[1]
decl = json.loads((lab.HERE / "final_B.json").read_text(encoding="utf-8"))
items = learn.train_items()
train = {v: items[v] for v in decl["train_clips"]}
dev = lab.dataset("dev")
for v in list(train) + list(dev):
    motion.hand_features(v)
probs = {}
for name, kw in (("emb+motion", dict(models=("b16",), kts=False, motion=True)),
                 ("emb+motion+hand", dict(models=("b16",), kts=False, motion=True, hand_motion=True)),
                 ("emb+hand", dict(models=("b16",), kts=False, hand_motion=True))):
    fn = functools.lru_cache(maxsize=None)(lambda v, kw=kw: sl.channels(v, **kw))
    ma, mo = sl.fit(train, fn)
    probs[name] = {v: np.concatenate([[0], sl.strength(ma.predict(fn(v)), mo.predict(fn(v)), "obj_first")[1:]]) for v in dev}
variants = {k: v for k, v in probs.items()}
for k in ("emb+motion", "emb+motion+hand"):
    for lam in (0.5, 1.0):
        variants[f"{k}+lfuse120e2x{lam}"] = {v: ri.lfuse(v, ("b120e2",)) + lam * sc.zn(probs[k][v]) for v in dev}
    variants[f"{k}_as_s1+luna120e2"] = {v: ri.lfuse(v, ("b120e2",), 2.0, True, 0.0) + sc.zn(probs[k][v]) for v in dev}
for cname, scores in variants.items():
    summ, res = lab.curve(scores, dev)
    prev = ri.best_so_far()
    lab.log_iteration(dict(iteration=it, hypothesis="손 영역 광류 / 움직임 S1 + 0.5fps Luna 결합(개발)", config=cname, **summ, curve=res,
                           tokens=0 if "lfuse" not in cname and "luna" not in cname else "0.5fps 라벨 재사용", protocol="train(final_B 목록)→dev",
                           prev_best=(prev["config"], prev["main"]), adopted=bool(summ["main"] > prev["main"])))
    print(f"{cname:36s} main {summ['main']:.4f} A {summ['F_action']:.4f}@{summ['d_action']} O {summ['F_object']:.4f}@{summ['d_object']}", flush=True)
