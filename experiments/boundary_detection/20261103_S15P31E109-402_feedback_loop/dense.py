"""4판: 단계 묶기 입력을 촘촘하게 (S15P31E109-402). 정의는 preregistration.md 「4판 추가 등록」.

  python run_luna.py --run dev10_v4_read3 --runs-dir runs --selection selection_dev10.json --batch 120 --width 448 --every 3 --prompt prompt_v4f_e3.txt
  python dense.py run [클립 ...]   3초 판독(r3)·370 1초 라벨 3초 솎기(s3)를 레시피 단계로 묶기 → runs/dev10_v4_dense/<r3|s3>/<클립>/steps.json
  python dense.py score            404 레시피 단계 정답으로 채점 → runs/dev10_v4_dense/results.json

묶기 지시문과 정리 규칙은 404 make_ref.py와 같다(prompt_recipe.txt 바이트 동일).
"""
from __future__ import annotations

import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import loop as L
from loop import HERE, WS, kts

RUN = HERE / "runs" / "dev10_v4_dense"
READ3 = HERE / "runs" / "dev10_v4_read3"
L370 = WS / "ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
R404 = WS / "S15P31E109-404-recipe/experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref"
PROMPT = (HERE / "prompt_recipe.txt").read_text(encoding="utf-8")
STEP = 3
SNAP_TOL = 2
TOLS = (2.0, 5.0)


def rows_of(src: str, v: str) -> list[dict]:
    if src == "r3":
        return json.loads((READ3 / v / "labels.json").read_text(encoding="utf-8"))
    return [r for r in json.loads((L370 / v / "labels.json").read_text(encoding="utf-8")) if int(r["t"]) % STEP == 0]


def log_text(rows: list[dict], n: int) -> str:
    """404 make_ref.log_text와 같은 줄 모양. 라벨 한 줄이 t부터 STEP초를 덮는다."""
    lines, cur = [], None
    for r in rows:
        key = (r.get("verb") or "", str(r.get("object") or "").lower().strip())
        t = int(r["t"])
        if cur and cur["key"] == key and t == cur["e"]:
            cur["e"] = min(n, t + STEP)
        else:
            if cur:
                lines.append(cur)
            cur = dict(key=key, s=t, e=min(n, t + STEP), desc=str(r.get("desc") or ""))
    if cur:
        lines.append(cur)
    return "\n".join(f"{x['s']}-{x['e']} | {x['key'][0]} {x['key'][1]} | {x['desc']}" for x in lines)


def clean(steps, n) -> list[dict]:
    """404 make_ref.clean과 같다: 시작점만 믿고 0..n을 빈틈없이 덮는다."""
    rows = sorted([s for s in steps if isinstance(s, dict) and "start" in s], key=lambda s: float(s["start"]))
    out = []
    for s in rows:
        a = int(round(float(s["start"])))
        if a < 0 or a >= n or (out and a <= out[-1]["start"]):
            continue
        out.append(dict(start=a, step=str(s.get("step", ""))))
    if not out or out[0]["start"] != 0:
        out.insert(0, dict(start=0, step=out[0]["step"] if out else ""))
    for i, s in enumerate(out):
        s["end"] = out[i + 1]["start"] if i + 1 < len(out) else n
    return out


def run_one(src: str, v: str, n: int) -> dict:
    out = RUN / src / v
    if (out / "steps.json").exists():
        return json.loads((out / "steps.json").read_text(encoding="utf-8"))
    text = log_text(rows_of(src, v), n)
    prompt = PROMPT.replace("{LOG}", text).replace("{N}", str(n))
    recs, value = [], None
    for attempt in range(2):
        value, rec = L.ask(out / f"try{attempt}", prompt, [])
        recs.append(rec)
        if isinstance(value, dict) and value.get("steps"):
            break
    steps = clean((value or {}).get("steps", []) if isinstance(value, dict) else [], n)
    res = dict(clip=v, src=src, n=n, log_lines=text.count("\n") + 1, steps=steps, ok=bool(value), calls=recs)
    (out / "steps.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(src, v, f"n={n} 줄 {res['log_lines']} 단계 {len(steps)}", flush=True)
    return res


def ref() -> dict:
    return json.loads((R404 / "recipe_steps_ref.json").read_text(encoding="utf-8"))["clips"]


def fine_starts(v: str) -> list[int]:
    feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
    return kts(feats, max(1, round(8 * len(feats) / 60)), L.CFG["min_len"])


def snap(starts: list[int], fine: list[int]) -> list[int]:
    out = []
    for a in starts:
        b = min(fine, key=lambda x: abs(x - a)) if fine else a
        a2 = b if abs(b - a) <= SNAP_TOL else a
        if not out or a2 > out[-1]:
            out.append(a2)
    return out


def score():
    R = ref()
    vids = list(L.CLIPS)
    B = {v: json.loads((R404 / "runs/B" / v / "steps.json").read_text(encoding="utf-8")) for v in vids}
    preds, cost = {}, {}
    for v in vids:
        feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
        fine = fine_starts(v)
        bu = json.loads((HERE / "runs/dev10_v2_bu" / v / "result.json").read_text(encoding="utf-8"))
        st = {s: [x["start"] for x in json.loads((RUN / s / v / "steps.json").read_text(encoding="utf-8"))["steps"][1:]] for s in ("r3", "s3")}
        h = lambda xs: [x - 0.5 for x in xs]
        preds[v] = {"r3": h(st["r3"]), "r3_snap": h(snap(st["r3"], fine)), "s3": h(st["s3"]), "s3_snap": h(snap(st["s3"], fine)),
                    "kts_d2": h(kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"])),
                    "bu_group_v2": h(bu["coarse_noloop"]), "reread_B": [s["start"] - 0.5 for s in B[v]["steps"][1:]]}
        rd = json.loads((READ3 / v / "summary.json").read_text(encoding="utf-8"))
        gr = json.loads((RUN / "r3" / v / "steps.json").read_text(encoding="utf-8"))["calls"]
        lab = [c for c in bu["calls"] if c["kind"].startswith("label_base")]
        u = lambda cs, k: sum(((c.get("usage") or {}).get(k) or 0) for c in cs)
        cost[v] = dict(n=R[v]["n"], read_calls=rd["calls"], read_in=rd["input_tokens"], read_out=rd["output_tokens"], read_wait_s=rd["model_wait_s"],
                       group_calls=len(gr), group_in=u(gr, "input_tokens"), group_out=u(gr, "output_tokens"),
                       group_wait_s=round(sum(c["elapsed_s"] for c in gr), 1),
                       bu_label_calls=len(lab), bu_label_in=u(lab, "input_tokens"), bu_label_out=u(lab, "output_tokens"),
                       bu_label_wait_s=round(sum(c["elapsed_s"] for c in lab), 1))
        c = cost[v]
        c["r3_sec_per_10min"] = round((c["read_wait_s"] + c["group_wait_s"]) / c["n"] * 600, 1)  # 한 영상 안 호출은 차례대로
    names = list(preds[vids[0]])
    rows, table = {}, {}
    for nm in names:
        for tol in TOLS:
            per, tp, k, r, rnd = {}, 0, 0, 0, 0.0
            for v in vids:
                p, Rf, n = preds[v][nm], R[v]["boundaries"], R[v]["n"]
                t = L.match(p, Rf, tol)
                rng = random.Random(f"20261104|{v}|{tol}|{len(p)}")
                rd = float(np.mean([L.match(sorted(rng.uniform(1, n - 1) for _ in p), Rf, tol) for _ in range(200)]))
                per[v] = (t, len(p), len(Rf), rd)
                tp += t; k += len(p); r += len(Rf); rnd += rd
            rows[(nm, tol)] = per
            table.setdefault(nm, {})[f"tol{tol:g}"] = dict(f1=round(2 * tp / (k + r), 4), rand_f1=round(2 * rnd / (k + r), 4), k=k, nref=r)
    f1 = lambda per, vs: 2 * sum(per[v][0] for v in vs) / max(1, sum(per[v][1] + per[v][2] for v in vs))
    rng = np.random.default_rng(20261104)
    diffs = {}
    for a, b in (("r3", "kts_d2"), ("r3", "bu_group_v2"), ("r3", "s3"), ("r3_snap", "r3"), ("r3_snap", "kts_d2"), ("s3", "kts_d2"), ("s3_snap", "s3")):
        for tol in TOLS:
            bs = []
            for _ in range(2000):
                s = [vids[i] for i in rng.integers(0, len(vids), len(vids))]
                bs.append(f1(rows[(a, tol)], s) - f1(rows[(b, tol)], s))
            diffs[f"{a} - {b} | tol{tol:g}"] = dict(v=round(f1(rows[(a, tol)], vids) - f1(rows[(b, tol)], vids), 4),
                                                   ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])
    tot = lambda k: sum(c[k] for c in cost.values())
    minutes = sum(c["n"] for c in cost.values()) / 60
    summary = dict(minutes=round(minutes, 1),
                   r3=dict(calls=tot("read_calls") + tot("group_calls"), input_tokens=tot("read_in") + tot("group_in"),
                           output_tokens=tot("read_out") + tot("group_out"),
                           sec_per_10min_mean=round(float(np.mean([c["r3_sec_per_10min"] for c in cost.values()])), 1),
                           sec_per_10min_max=round(float(np.max([c["r3_sec_per_10min"] for c in cost.values()])), 1)),
                   bu_label_v2=dict(calls=tot("bu_label_calls"), input_tokens=tot("bu_label_in"), output_tokens=tot("bu_label_out")))
    out = dict(clips=len(vids), table=table, diffs=diffs, cost=summary, per_clip_cost=cost,
               per_clip={v: {f"{nm}|tol{tol:g}": list(rows[(nm, tol)][v]) for nm in names for tol in TOLS} for v in vids})
    (RUN / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(table=table, diffs=diffs, cost=summary), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        R = ref()
        vids = sys.argv[2:] or L.CLIPS
        jobs = [(s, v) for s in ("r3", "s3") for v in vids]
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "5"))) as pool:
            list(pool.map(lambda sv: run_one(sv[0], sv[1], R[sv[1]]["n"]), jobs))
    elif sys.argv[1] == "score":
        score()
