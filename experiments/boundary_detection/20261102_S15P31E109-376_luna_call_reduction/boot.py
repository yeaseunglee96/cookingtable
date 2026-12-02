"""S15P31E109-376: EK100 사람 주석 주 점수 차(줄인 판독 - 전체 판독)의 영상 단위 쌍 부트스트랩 95% 구간(2000회, seed 20261102).
실행: python boot.py ek_dev 설정...
"""
import json
import random
import sys

import numpy as np

import sim


def scores_for(split, cfg):
    data = sim.clips(split)
    out = {}
    for v in data:
        s_full = sim.ri.lfuse(v, ("b120f",)); n = len(s_full)
        if cfg == "full":
            out[v] = s_full; continue
        if cfg.startswith("real:"):
            out[v] = sim.ri.lfuse(v, (cfg[5:],)); continue
        rows = sim._full_rows(v, "b120f")
        read, _ = sim.choose(cfg, v, n, rows)
        byt = {int(r["t"]): r for r in sim.ev.dense(rows, n)}
        sim.SIM[v] = sim.fill_s1(v, n, rows, read) if cfg.endswith("F") else [byt[t] for t in sorted(read) if t in byt]
        out[v] = sim.ri.lfuse(v, ("sim",))
    return data, out


def main():
    split, cfgs = sys.argv[1], sys.argv[2:]
    data, base = scores_for(split, "full")
    vids = list(data)
    res = {}
    for cfg in cfgs:
        _, sc = scores_for(split, cfg)
        point = sim.lab.curve(sc, data, with_random=False)[0]["main"] - sim.lab.curve(base, data, with_random=False)[0]["main"]
        rng = random.Random(sim.SEED); diffs = []
        for _ in range(2000):
            bs = [rng.choice(vids) for _ in vids]
            d = {f"{v}#{i}": data[v] for i, v in enumerate(bs)}
            a = {f"{v}#{i}": sc[v] for i, v in enumerate(bs)}; b = {f"{v}#{i}": base[v] for i, v in enumerate(bs)}
            diffs.append(sim.lab.curve(a, d, with_random=False)[0]["main"] - sim.lab.curve(b, d, with_random=False)[0]["main"])
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        res[cfg] = dict(diff=round(point, 4), ci=[round(float(lo), 4), round(float(hi), 4)])
        print(cfg, res[cfg], flush=True)
    (sim.HERE / "runs" / f"boot_{split}_{'_'.join(c.replace(':', '-') for c in cfgs)}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
