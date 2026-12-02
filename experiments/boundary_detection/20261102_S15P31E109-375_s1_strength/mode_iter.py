"""S15P31E109-375 17회차: Luna 라벨 다수결 필터(3·5·7초) 뒤 바뀜 결합."""
import sys

import lab
import run_iter as ri

it, names = sys.argv[1], sys.argv[2:]
data = lab.dataset("dev")
for name in names:
    for w in (1, 3, 5, 7):
        lab.MODE_WIN = w
        scores = {v: ri.CONFIGS[name](v) for v in data}
        summ, res = lab.curve(scores, data)
        prev = ri.best_so_far()
        row = dict(iteration=it, hypothesis="Luna 라벨 다수결 필터 뒤 바뀜(깜빡임 잡음 줄이기)", config=f"{name}|mode{w}", **summ, curve=res, tokens=0,
                   prev_best=(prev["config"], prev["main"]) if prev else None, adopted=bool(summ["main"] > prev["main"]))
        lab.log_iteration(row)
        print(f"{name}|mode{w}: main {summ['main']:.4f} A {summ['F_action']:.4f}@{summ['d_action']} O {summ['F_object']:.4f}@{summ['d_object']}", flush=True)
