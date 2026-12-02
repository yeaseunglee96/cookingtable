"""7판: Luna 단계 경계 주변만 1초 간격으로 다시 읽어 경계 시각 다듬기 (S15P31E109-402). 정의는 preregistration.md 「7판 추가 등록」.

  python refine.py run [클립 ...]   50클립 r3 경계마다 [s-9, s+5] 1초 프레임으로 다시 읽기 → runs/v7_refine/<클립>/result.json
  python refine.py score            회사 지표(재현율·평균 오차·판독 프레임 수)와 F1 → runs/v7_refine/results.json
"""
from __future__ import annotations

import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import dense as D
import fill as F
import hybrid as H
import loop as L
from loop import HERE, kts

OUT = HERE / "runs" / "v7_refine"
PROMPT = (HERE / "prompt_refine.txt").read_text(encoding="utf-8")
BEFORE, AFTER = 9, 5  # 창 [s-9, s+5], 15장
PER_CALL = 8  # 한 호출에 경계 8개(최대 120장)
VIDS = list(L.CLIPS) + H.D20 + F.D20C
TOLS = (2.0, 5.0, 10.0)
CAP = 30  # 가장 가까운 예측까지 거리의 상한(초)


def steps_of(v, src="r3"):
    return json.loads((H.DENSE[v] / src / v / "steps.json").read_text(encoding="utf-8"))["steps"]


def run_clip(v):
    out = OUT / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    n = int(D.ref()[v]["n"])
    st = steps_of(v)
    ch = [dict(id=i + 1, s=st[i]["start"], before=st[i - 1]["step"], after=st[i]["step"]) for i in range(1, len(st))]
    for c in ch:
        c["ts"] = list(range(max(0, c["s"] - BEFORE), min(n - 1, c["s"] + AFTER) + 1))
    refined, recs = {}, []
    for g in range(0, len(ch), PER_CALL):
        part = ch[g:g + PER_CALL]
        imgs, lay, k = [], [], 1
        for c in part:
            lay.append(f'Change {c["id"]} (before: "{c["before"]}" -> after: "{c["after"]}"): images {k}-{k + len(c["ts"]) - 1} = seconds {c["ts"][0]}-{c["ts"][-1]}')
            imgs += [L.frame448(v, t) for t in c["ts"]]
            k += len(c["ts"])
        prompt = PROMPT.replace("{LAYOUT}", "\n".join(lay))
        value = None
        for attempt in range(2):
            value, rec = L.ask(out / f"call{g // PER_CALL:02d}_try{attempt}", prompt, imgs)
            recs.append(rec)
            if isinstance(value, dict) and isinstance(value.get("changes"), list):
                break
        for r in (value or {}).get("changes", []) if isinstance(value, dict) else []:
            if isinstance(r, dict) and isinstance(r.get("id"), (int, float)) and isinstance(r.get("start"), (int, float)):
                refined[int(r["id"])] = int(round(r["start"]))
    starts, used = [], 0
    for c in ch:
        a = refined.get(c["id"])
        ok = a is not None and c["ts"][0] <= a <= c["ts"][-1]
        b = a if ok else c["s"]
        used += ok
        if not starts or b > starts[-1]:
            starts.append(b)
    frames = sorted(set(t for c in ch for t in c["ts"]))
    res = dict(clip=v, n=n, orig=[c["s"] for c in ch], refined_raw=refined, starts=starts, refined_used=used, changes=len(ch),
               refine_frames=len(frames), calls=recs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(v, f"경계 {len(ch)} 다듬음 {used} 프레임 {len(frames)} 호출 {len(recs)}", flush=True)
    return res


def company(pred, ref, n):
    """재현율(일대일, 허용 폭별), 맞힌 쌍 평균 오차(±10초), 정답마다 가장 가까운 예측까지 거리 평균(상한 30초)."""
    out = {}
    for tol in TOLS:
        out[f"tp{tol:g}"] = L.match([p - 0.5 for p in pred], [r - 0.5 for r in ref], tol)
    errs = []
    p, r = sorted(pred), sorted(ref)
    i = j = 0
    while i < len(p) and j < len(r):  # loop.match와 같은 일대일 탐욕 매칭, ±10초
        if p[i] < r[j] - 10:
            i += 1
        elif r[j] < p[i] - 10:
            j += 1
        else:
            errs.append(abs(p[i] - r[j])); i += 1; j += 1
    out["match_err"] = errs
    out["near"] = [min(CAP, min((abs(x - y) for x in pred), default=CAP)) for y in ref]
    return out


def score():
    sys.stdout.reconfigure(encoding="utf-8")
    R = D.ref()
    rows, comp, frames = {}, {}, {}
    for v in VIDS:
        n = int(R[v]["n"])
        feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)[:n]
        rr = json.loads((OUT / v / "result.json").read_text(encoding="utf-8"))
        r3 = [s["start"] for s in steps_of(v)[1:]]
        P = {"kts_d2": list(kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"])),
             "r3": r3, "r3_sh1": sorted({x - 1 for x in r3 if x - 1 >= 1}), "r3_refine": rr["starts"],
             "s3": [s["start"] for s in steps_of(v, "s3")[1:]]}
        Fr = {"kts_d2": 0, "r3": len(range(0, n, 3)), "r3_sh1": len(range(0, n, 3)),
              "r3_refine": len(set(range(0, n, 3)) | {t for c in rr["orig"] for t in range(max(0, c - BEFORE), min(n - 1, c + AFTER) + 1)}),
              "s3": n}  # s3는 370 1초 판독(n장)에서 3초마다 솎음
        ref = [int(round(b + 0.5)) for b in R[v]["boundaries"]]
        for nm, st in P.items():
            rows.setdefault(nm, {})[v] = H.clip_row(st, ref, n, v, nm)
            comp.setdefault(nm, {})[v] = company(st, ref, n)
            frames.setdefault(nm, {})[v] = Fr[nm]

    def agg_c(nm, vs):
        a = H.agg([rows[nm][v] for v in vs])
        me = sum((comp[nm][v]["match_err"] for v in vs), [])
        near = sum((comp[nm][v]["near"] for v in vs), [])
        mins = sum(int(R[v]["n"]) for v in vs) / 60
        a.update(match_err_mean=float(np.mean(me)) if me else None, match_n=len(me), near_mean=float(np.mean(near)) if near else None,
                 frames=sum(frames[nm][v] for v in vs), frames_per_min=sum(frames[nm][v] for v in vs) / mins)
        return a

    sets = {"all50": VIDS, "dev10": list(L.CLIPS), "dev40(새 클립)": H.D20 + F.D20C}
    table = {s: {nm: agg_c(nm, vs) for nm in rows} for s, vs in sets.items()}
    rng = np.random.default_rng(20261104)

    def boot(a, b, vs, fn, B=2000):
        bs = []
        for _ in range(B):
            s = [vs[i] for i in rng.integers(0, len(vs), len(vs))]
            bs.append(fn(a, s) - fn(b, s))
        return dict(v=round(fn(a, vs) - fn(b, vs), 4), ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])

    f1_2 = lambda nm, vs: H.agg([rows[nm][v] for v in vs])["tol2"]["F1"]
    rec5 = lambda nm, vs: H.agg([rows[nm][v] for v in vs])["tol5"]["R"]
    near = lambda nm, vs: float(np.mean(sum((comp[nm][v]["near"] for v in vs), [])))
    diffs = {"주: r3_refine − kts_d2 | ±2초 F1 | all50": boot("r3_refine", "kts_d2", VIDS, f1_2),
             "r3_refine − r3 | ±2초 F1 | all50": boot("r3_refine", "r3", VIDS, f1_2),
             "r3_refine − r3_sh1 | ±2초 F1 | all50": boot("r3_refine", "r3_sh1", VIDS, f1_2),
             "r3_refine − kts_d2 | ±5초 재현율 | all50": boot("r3_refine", "kts_d2", VIDS, rec5),
             "r3_refine − kts_d2 | 가장 가까운 예측 거리(초, 낮을수록 좋음) | all50": boot("r3_refine", "kts_d2", VIDS, near),
             "r3_refine − r3 | 가장 가까운 예측 거리 | all50": boot("r3_refine", "r3", VIDS, near),
             "r3_refine − kts_d2 | ±2초 F1 | dev40": boot("r3_refine", "kts_d2", H.D20 + F.D20C, f1_2),
             "r3_refine − r3 | ±2초 F1 | dev40": boot("r3_refine", "r3", H.D20 + F.D20C, f1_2)}
    cost = {}
    for v in VIDS:
        rr = json.loads((OUT / v / "result.json").read_text(encoding="utf-8"))
        cs = rr["calls"]
        cost[v] = dict(calls=len(cs), wait_s=round(sum(c["elapsed_s"] for c in cs), 1),
                       inp=sum(((c.get("usage") or {}).get("input_tokens") or 0) for c in cs),
                       out=sum(((c.get("usage") or {}).get("output_tokens") or 0) for c in cs),
                       changes=rr["changes"], used=rr["refined_used"])
    tot = {k: sum(c[k] for c in cost.values()) for k in ("calls", "wait_s", "inp", "out", "changes", "used")}
    tot["sec_per_10min"] = round(tot["wait_s"] / sum(int(R[v]["n"]) for v in VIDS) * 600, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(dict(sets={k: len(v) for k, v in sets.items()}, table=table, diffs=diffs, cost=tot,
                                                      per_clip_cost=cost), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for s in sets:
        print("==", s)
        for nm, a in table[s].items():
            me = f"{a['match_err_mean']:.2f}" if a["match_err_mean"] is not None else "-"
            print(f"{nm:10s} k={a['k']:4d}/{a['nref']} 판독/분 {a['frames_per_min']:5.1f} | " +
                  " ".join(f"±{t:g} P{a[f'tol{t:g}']['P']:.3f} R{a[f'tol{t:g}']['R']:.3f} F{a[f'tol{t:g}']['F1']:.3f}" for t in TOLS) +
                  f" | 맞힌 쌍 오차 {me}초(n={a['match_n']}) 가장가까운 {a['near_mean']:.2f}초 | 구간F {a['seg_f']:.3f}")
    for k, d in diffs.items():
        print(k, d)
    print("비용", tot)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "run":
        vids = sys.argv[2:] or VIDS
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "6"))) as pool:
            list(pool.map(run_clip, vids))
    elif sys.argv[1] == "score":
        score()
