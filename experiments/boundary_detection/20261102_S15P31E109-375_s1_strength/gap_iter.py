"""S15P31E109-375 16회차: 굵기 비례 최소 간격(α·60/d초)을 개발 세트에서 본다."""
import sys

import lab
import run_iter as ri

it, names = sys.argv[1], sys.argv[2:]
data = lab.dataset("dev")
for name in names:
    for a in (0.0, 0.25, 0.4, 0.5):
        lab.GAP_ALPHA = a
        scores = {v: ri.CONFIGS[name](v) for v in data}
        summ, res = lab.curve(scores, data)
        prev = ri.best_so_far()
        row = dict(iteration=it, hypothesis="굵기 비례 최소 간격 gap=max(2, α·60/d)", config=f"{name}|gap{a}", **summ, curve=res, tokens=0,
                   prev_best=(prev["config"], prev["main"]) if prev else None, adopted=bool(summ["main"] > prev["main"]))
        lab.log_iteration(row)
        print(f"{name}|gap{a}: main {summ['main']:.4f} A {summ['F_action']:.4f}@{summ['d_action']} O {summ['F_object']:.4f}@{summ['d_object']} "
              f"| d2 A/O {res[2]['action']:.3f}/{res[2]['object']:.3f} d4 {res[4]['action']:.3f}/{res[4]['object']:.3f}", flush=True)
