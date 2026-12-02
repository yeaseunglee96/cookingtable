"""S15P31E109-408: 조건별로 판독기에 보낼 초를 고른다(모델 호출 0). 사전 등록 3·4절.

구역: test = 120초를 넘는 test 클립의 [120, n) 전부. dev 시범 = 120초를 넘는 dev 클립에서 seed 20261104로 10개, [120, 480).
조건: U1·U2·U3(구역 시작부터 k초 간격 + 마지막 초), I3a2(-376 its, k=3, alpha=2, 구역 안 S1 강도), UI3a2(I3a2와 같은 장수 균등).
S1 강도 = zn(cos_change(-400 EmbeddingGemma-2 임베딩, 3)). 클립 전체로 계산한 뒤 구역 부분만 쓴다(채우기 fill_s1도 같은 값을 쓴다).
U1′: test 37클립 중 seed 20261104로 10클립(판독 흔들림 측정, 사전 등록 7절).
실행(numpy): python select.py --emb <-400 emb 폴더>  →  selections/{test,dev}.json, selections/s1/<clip12>.json
"""
import argparse
import json
import math
import pathlib
import random

import numpy as np

from coverage_v6 import coverage, cos_change, zn

HERE = pathlib.Path(__file__).resolve().parent
SEL = HERE / "selections"
SEED = 20261104
START, DEV_END, DEV_N, REREAD_N = 120, 480, 10, 10


def its(s, n, k, alpha):  # -376 sim.its (강도 s를 인자로 받음)
    budget = math.ceil(n / k)
    s = (s - s.min()) / (s.max() - s.min() + 1e-9)
    w = (s + 1e-3) ** alpha
    cdf = np.cumsum(w) / w.sum()
    return {int(min(n - 1, np.searchsorted(cdf, (j + 0.5) / budget))) for j in range(budget)} | {0, n - 1}


def conditions(s, lo, hi):
    n = hi - lo
    rel = {f"U{k}": set(range(0, n, k)) | {n - 1} for k in (1, 2, 3)}
    rel["I3a2"] = its(s[lo:hi], n, 3, 2)
    rel["UI3a2"] = coverage.uniform(n, len(rel["I3a2"]))
    return {nm: sorted(lo + t for t in r) for nm, r in rel.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", required=True)
    emb = pathlib.Path(ap.parse_args().emb)
    long_ = [c for c in coverage.load_clips() if c["n"] > START]
    test = sorted(c["key"] for c in long_ if c["split"] == "test")
    dev = sorted(random.Random(SEED).sample(sorted(c["key"] for c in long_ if c["split"] == "dev"), DEV_N))
    reread = sorted(random.Random(SEED).sample(test, REREAD_N))
    by = {c["key"]: c for c in long_}
    (SEL / "s1").mkdir(parents=True, exist_ok=True)
    out = {}
    for split, keys in (("test", test), ("dev", dev)):
        plan = {"region": {}, "conds": {}}
        for k in keys:
            c = by[k]
            x = np.load(emb / f"ai100-{k}.npy").astype(np.float64)
            x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
            s = zn(cos_change(x, 3))
            s = np.concatenate([s, np.zeros(max(0, c["n"] - len(s)))])[:c["n"]]
            (SEL / "s1" / f"{k}.json").write_text(json.dumps([round(float(v), 5) for v in s]), encoding="utf-8")
            lo, hi = START, (c["n"] if split == "test" else min(c["n"], DEV_END))
            plan["region"][k] = [lo, hi]
            for nm, secs in conditions(s, lo, hi).items():
                plan["conds"].setdefault(nm, {})[k] = secs
        if split == "test":
            plan["reread_U1"] = reread
        out[split] = plan
        (SEL / f"{split}.json").write_text(json.dumps(plan), encoding="utf-8")
        tot = sum(hi - lo for lo, hi in plan["region"].values())
        print(split, len(keys), "clips", round(tot / 60, 1), "min",
              {nm: round(100 * sum(len(v) for v in d.values()) / tot, 1) for nm, d in plan["conds"].items()})
    print("dev", dev)
    print("reread", reread)


if __name__ == "__main__":
    main()
