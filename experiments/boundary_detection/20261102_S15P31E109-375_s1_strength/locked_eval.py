"""S15P31E109-375 잠금 세트 적용(final_A.json / final_B.json). 고정한 d로 F1±2를 재고 출발점 대비 쌍 부트스트랩.
실행: python locked_eval.py final_A.json  →  runs/locked_<이름>.json
"""
import json
import random
import sys

import numpy as np

import lab
import run_iter as ri
from ek_eval import match_boundaries

N_BOOT, SEED = 2000, 20261102


def counts(scores, data, d, lv):
    out = {}
    for v, x in data.items():
        p = lab.pick(scores[v], round(d * x["duration"] / 60), dur=x["duration"])
        out[v] = (len(match_boundaries(p, x["refs"][lv], 2.0)), len(p), len(x["refs"][lv]))
    return out


def f1(c, vids):
    tp = sum(c[v][0] for v in vids); k = sum(c[v][1] for v in vids); n = sum(c[v][2] for v in vids)
    return 2 * tp / (k + n) if k + n else 0.0


def main():
    decl = json.loads((lab.HERE / sys.argv[1]).read_text(encoding="utf-8"))
    data = lab.dataset("locked")
    vids = list(data)
    res, C = {}, {}
    for name, m in decl["methods"].items():
        fn = ri.CONFIGS[name]
        scores = {v: fn(v) for v in vids}
        ca, co = counts(scores, data, m["d_action"], "action"), counts(scores, data, m["d_object"], "object")
        C[name] = (ca, co)
        res[name] = dict(role=m["role"], dev_main=m["dev_main"], F_action=round(f1(ca, vids), 4), F_object=round(f1(co, vids), 4),
                         rand_action=round(lab.random_f1(data, "action", m["d_action"]), 4),
                         rand_object=round(lab.random_f1(data, "object", m["d_object"]), 4))
        res[name]["main"] = round((res[name]["F_action"] + res[name]["F_object"]) / 2, 4)
        # 세트별(369 미관측·미관측2·371 확인)
        groups = {"369_heldout+heldout2": [v for v in vids if "_s" not in v], "371_stable_test": [v for v in vids if "_s" in v]}
        res[name]["by_group"] = {g: dict(F_action=round(f1(ca, vs), 4), F_object=round(f1(co, vs), 4)) for g, vs in groups.items()}
    rng = random.Random(SEED)
    boots = [[rng.choice(vids) for _ in vids] for _ in range(N_BOOT)]
    base = "base_b16_w1"
    for name in res:
        if name == base:
            continue
        d = sorted(((f1(C[name][0], s) + f1(C[name][1], s)) - (f1(C[base][0], s) + f1(C[base][1], s))) / 2 for s in boots)
        res[name]["diff_vs_base"] = dict(point=round(res[name]["main"] - res[base]["main"], 4), lo95=round(d[int(.025 * N_BOOT)], 4),
                                         hi95=round(d[int(.975 * N_BOOT) - 1], 4))
        res[name]["improvement_claim"] = res[name]["diff_vs_base"]["lo95"] > 0
    out = dict(declaration=sys.argv[1], videos=len(vids), minutes=round(sum(x["duration"] for x in data.values()) / 60, 1), results=res)
    (lab.HERE / "runs" / f"locked_{sys.argv[1].replace('.json', '')}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
