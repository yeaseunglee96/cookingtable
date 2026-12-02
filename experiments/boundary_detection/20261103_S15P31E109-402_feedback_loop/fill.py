"""6판: Luna 단계의 긴 단계 안에 KTS 분당 2개 경계 더하기 (S15P31E109-402). 정의는 preregistration.md 「6판 추가 등록」.

  LUNA_WORK=... python run_luna.py --run dev20c_v4_read3 --runs-dir runs --selection selection_dev20c.json --batch 120 --width 448 --every 3 --prompt prompt_v4f_e3.txt
  python fill.py run      새 20클립(dev20c) r3·s3 레시피 묶기 → runs/dev20c_v4_dense/<r3|s3>/<클립>/steps.json
  python fill.py choose   이미 본 30클립에서 L 고르기 → runs/v6_fill/choose.json
  python fill.py score    dev20c 확인 → runs/v6_fill/results.json
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import dense as D
import hybrid as H
import loop as L
import meaningful as M
from loop import HERE, kts

D20C = json.loads((HERE / "selection_dev20c.json").read_text(encoding="utf-8"))["videos"]
OUT = HERE / "runs" / "v6_fill"
LS = (0, 45, 60, 90, 120)
GAP = 10
H.DENSE.update({v: HERE / "runs/dev20c_v4_dense" for v in D20C})


def fill(starts, k2, n, lmin):
    edges = [0] + list(starts) + [n]
    add = []
    for a, b in zip(edges, edges[1:]):
        if b - a > lmin:
            add += [x for x in k2 if a + GAP < x < b - GAP]
    return sorted(set(starts) | set(add))


def preds_of(v):
    n = int(D.ref()[v]["n"])
    feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)[:n]
    k2 = list(kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"]))
    P = {"kts_d2": k2}
    for s in ("r3", "s3"):
        st = [x["start"] for x in json.loads((H.DENSE[v] / s / v / "steps.json").read_text(encoding="utf-8"))["steps"][1:]]
        P[s] = st
        for lm in LS:
            P[f"{s}_fill_L{lm}"] = fill(st, k2, n, lm)
    return n, P


def rows_for(vids):
    R = D.ref()
    rows = {}
    for v in vids:
        n, P = preds_of(v)
        ref = [int(round(b + 0.5)) for b in R[v]["boundaries"]]
        for nm, st in P.items():
            rows.setdefault(nm, {})[v] = H.clip_row(st, ref, n, v, nm)
    return rows


def table(rows, vids):
    return {nm: H.agg([rows[nm][v] for v in vids]) for nm in rows}


def show(t):
    for nm, a in t.items():
        x = " ".join(f"±{k:g} P{a[f'tol{k:g}']['P']:.3f} R{a[f'tol{k:g}']['R']:.3f} F{a[f'tol{k:g}']['F1']:.3f}({a[f'tol{k:g}']['rand_F1']:.3f})" for k in H.TOLS)
        print(f"{nm:16s} k={a['k']:4d}/{a['nref']} 구간F {a['seg_f']:.3f}(+{a['seg_f_lift']:.3f}) | {x}")


def choose():
    vids = list(L.CLIPS) + H.D20
    t = table(rows_for(vids), vids)
    f1 = {lm: t[f"r3_fill_L{lm}"]["tol2"]["F1"] for lm in LS}
    best = max(LS, key=lambda lm: (round(f1[lm], 6), lm))  # 같으면 큰 L
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "choose.json").write_text(json.dumps(dict(clips=len(vids), f1_by_L=f1, chosen_L=best, table=t), ensure_ascii=False, indent=1),
                                     encoding="utf-8", newline="\n")
    show(t)
    print("고른 L", best, f1)


def score():
    best = json.loads((OUT / "choose.json").read_text(encoding="utf-8"))["chosen_L"]
    rows = rows_for(D20C)
    t = table(rows, D20C)
    rng = np.random.default_rng(20261104)
    ch = f"r3_fill_L{best}"
    diffs = {f"확인: {ch} − kts_d2 | ±2초 F1 | dev20c": H.boot(rows, ch, "kts_d2", D20C, "f1_2", rng),
             f"{ch} − r3 | ±2초 F1 | dev20c": H.boot(rows, ch, "r3", D20C, "f1_2", rng),
             f"{ch} − r3 | 구간F | dev20c": H.boot(rows, ch, "r3", D20C, "seg_f", rng),
             "r3 − kts_d2 | 구간F 무작위 보정 | dev20c": H.boot(rows, "r3", "kts_d2", D20C, "seg_f_lift", rng),
             "r3 − kts_d2 | ±2초 F1 | dev20c": H.boot(rows, "r3", "kts_d2", D20C, "f1_2", rng),
             f"s3_fill_L{best} − kts_d2 | ±2초 F1 | dev20c": H.boot(rows, f"s3_fill_L{best}", "kts_d2", D20C, "f1_2", rng)}
    for lm in LS:
        if lm != best:
            diffs[f"참고(고르지 않은 L): r3_fill_L{lm} − kts_d2 | ±2초 F1 | dev20c"] = H.boot(rows, f"r3_fill_L{lm}", "kts_d2", D20C, "f1_2", rng)
    (OUT / "results.json").write_text(json.dumps(dict(clips=len(D20C), chosen_L=best, table=t, diffs=diffs, per_clip=rows),
                                                 ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    show(t)
    for k, d in diffs.items():
        print(k, d)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "run":
        D.READ3, D.RUN = HERE / "runs/dev20c_v4_read3", HERE / "runs/dev20c_v4_dense"
        D.L370 = M.L370
        R = D.ref()
        jobs = [(s, v) for s in ("r3", "s3") for v in (sys.argv[2:] or D20C)]
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "5"))) as pool:
            list(pool.map(lambda sv: D.run_one(sv[0], sv[1], int(R[sv[1]]["n"])), jobs))
    elif sys.argv[1] == "choose":
        choose()
    elif sys.argv[1] == "score":
        score()
