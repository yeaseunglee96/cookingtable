"""S15P31E109-375: shape_learn 설정을 겹 밖 예측으로 채점해 iterations.jsonl에 남긴다.
실행: python shape_iter.py <회차> <가설> <설정 ...>
"""
import functools
import sys
import time

import numpy as np

import lab
import run_iter as ri
import shape_learn as sl

FEATS = {
    "gbm_b16": dict(models=("b16",), kts=False),
    "gbm_b16_kts": dict(models=("b16",), kts=True),
    "gbm_multi": dict(models=("b16", "l14", "sig", "sig2", "dino"), kts=True),
    "gbm_b16_kts_luna18": dict(models=("b16",), kts=True, luna="b18"),
    "gbm_b16_kts_luna120": dict(models=("b16",), kts=True, luna="b120f"),
    "gbm_multi_luna18": dict(models=("b16", "l14", "sig", "sig2", "dino"), kts=True, luna="b18"),
    "gbm_multi_luna120": dict(models=("b16", "l14", "sig", "sig2", "dino"), kts=True, luna="b120f"),
}


@functools.lru_cache(maxsize=None)
def _feat(cfg, vid):
    return sl.channels(vid, **FEATS[cfg])


def main():
    it, hyp, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    for name in names:
        t0 = time.time()
        dev, P = sl.oof_dev(lambda v: _feat(name, v))
        for mode in ("action", "obj_first", "sum"):
            scores = {v: np.concatenate([[0], sl.strength(*P[v], mode)[1:]]) for v in dev}
            summ, res = lab.curve(scores, dev)
            prev = ri.best_so_far()
            row = dict(iteration=it, hypothesis=hyp, config=f"{name}:{mode}", **summ, curve=res, eval_s=round(time.time() - t0, 1),
                       tokens=0 if "luna" not in name else "Luna 라벨(기존 실행) 재사용", protocol="개발 참가자 4겹 겹 밖 예측",
                       prev_best=(prev["config"], prev["main"]) if prev else None, adopted=bool(prev is None or summ["main"] > prev["main"]))
            lab.log_iteration(row)
            print(f"{name}:{mode:10s} main {summ['main']:.4f}  A {summ['F_action']:.4f}@{summ['d_action']}  "
                  f"O {summ['F_object']:.4f}@{summ['d_object']}  {'ADOPT' if row['adopted'] else ''}", flush=True)


if __name__ == "__main__":
    main()
