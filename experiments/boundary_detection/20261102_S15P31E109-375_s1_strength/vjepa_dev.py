"""S15P31E109-375 22회차: V-JEPA 2 비디오 특징. (가) 비지도 변화 점수, (나) 학습(final_B 목록)→개발 LightGBM에 채널 추가."""
import functools
import json
import sys

import numpy as np

import lab
import learn
import run_iter as ri
import scorers as sc
import shape_learn as sl

it = sys.argv[1]
VJ = "vjepa2_vitl"
dev = lab.dataset("dev")
rows = {}
for w in (2, 4, 6):
    rows[f"vj_w{w}"] = {v: sc.cos_change(lab.emb(VJ, v), w) for v in dev}
    rows[f"b16w3+vj_w{w}"] = {v: sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3)) + sc.zn(sc.cos_change(lab.emb(VJ, v), w)) for v in dev}
decl = json.loads((lab.HERE / "final_B.json").read_text(encoding="utf-8"))
items = learn.train_items()
train = {v: items[v] for v in decl["train_clips"] if (lab.WORK / "emb" / VJ / f"{v}.npy").exists()}
for name, kw in (("gbm_b16+vj", dict(models=("b16", "vj"), kts=False)),
                 ("gbm_b16+vj+motion", dict(models=("b16", "vj"), kts=False, motion=True))):
    fn = functools.lru_cache(maxsize=None)(lambda v, kw=kw: sl.channels(v, **kw))
    ma, mo = sl.fit(train, fn)
    rows[name] = {v: np.concatenate([[0], sl.strength(ma.predict(fn(v)), mo.predict(fn(v)), "obj_first")[1:]]) for v in dev}
for cname, scores in rows.items():
    summ, res = lab.curve(scores, dev)
    prev = ri.best_so_far()
    lab.log_iteration(dict(iteration=it, hypothesis="비디오 모델 V-JEPA 2 특징(2초 해상도)", config=cname, **summ, curve=res, tokens=0,
                           protocol="dev(비지도) / train(final_B 목록)→dev", n_train=len(train),
                           prev_best=(prev["config"], prev["main"]), adopted=bool(summ["main"] > prev["main"])))
    print(f"{cname:22s} main {summ['main']:.4f} A {summ['F_action']:.4f}@{summ['d_action']} O {summ['F_object']:.4f}@{summ['d_object']}", flush=True)
