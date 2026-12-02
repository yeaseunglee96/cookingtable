"""S15P31E109-375 잠금 세트 적용 B(final_B.json): 고정한 학습 구간 목록으로 LightGBM(임베딩 / 임베딩+움직임)을 학습해
잠금 세트에 한 번 적용한다. 지표·부트스트랩은 locked_eval.py와 같다. 출력: runs/locked_final_B.json
"""
import functools
import json
import random

import numpy as np

import lab
import learn
import locked_eval as le
import motion
import run_iter as ri
import shape_learn as sl


def main():
    decl = json.loads((lab.HERE / "final_B.json").read_text(encoding="utf-8"))
    items = learn.train_items()
    train = {v: items[v] for v in decl["train_clips"]}
    data = lab.dataset("locked")
    vids = list(data)
    for v in list(train) + vids:
        motion.features(v)
    scores = {"base_b16_w1": {v: ri.CONFIGS["base_b16_w1"](v) for v in vids}}
    for name, kw in (("gbm_emb:obj_first", dict(models=("b16",), kts=False)),
                     ("gbm_emb+motion:obj_first", dict(models=("b16",), kts=False, motion=True))):
        fn = functools.lru_cache(maxsize=None)(lambda v, kw=kw: sl.channels(v, **kw))
        ma, mo = sl.fit(train, fn)
        scores[name] = {v: np.concatenate([[0], sl.strength(ma.predict(fn(v)), mo.predict(fn(v)), "obj_first")[1:]]) for v in vids}
    res, C = {}, {}
    for name, m in decl["methods"].items():
        ca, co = le.counts(scores[name], data, m["d_action"], "action"), le.counts(scores[name], data, m["d_object"], "object")
        C[name] = (ca, co)
        res[name] = dict(dev_main=m["dev_main"], F_action=round(le.f1(ca, vids), 4), F_object=round(le.f1(co, vids), 4))
        res[name]["main"] = round((res[name]["F_action"] + res[name]["F_object"]) / 2, 4)
    rng = random.Random(le.SEED)
    boots = [[rng.choice(vids) for _ in vids] for _ in range(le.N_BOOT)]
    for name in res:
        for ref in ("base_b16_w1", "gbm_emb:obj_first"):
            if name == ref:
                continue
            d = sorted(((le.f1(C[name][0], s) + le.f1(C[name][1], s)) - (le.f1(C[ref][0], s) + le.f1(C[ref][1], s))) / 2 for s in boots)
            res[name][f"diff_vs_{ref}"] = dict(point=round(res[name]["main"] - res[ref]["main"], 4), lo95=round(d[int(.025 * le.N_BOOT)], 4),
                                                hi95=round(d[int(.975 * le.N_BOOT) - 1], 4))
    out = dict(declaration="final_B.json", n_train=len(train), videos=len(vids), results=res)
    (lab.HERE / "runs" / "locked_final_B.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
