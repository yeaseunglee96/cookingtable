"""5판: Luna 단계 경계를 근처 화면 변화 지점으로 옮기기 (S15P31E109-402). 정의는 preregistration.md 「5판 추가 등록」.

  LUNA_WORK=... python run_luna.py --run dev20b_v4_read3 --runs-dir runs --selection selection_dev20b.json --batch 120 --width 448 --every 3 --prompt prompt_v4f_e3.txt
  python hybrid.py run      개발 20클립 r3·s3 레시피 묶기 → runs/dev20b_v4_dense/<r3|s3>/<클립>/steps.json (dense.py와 같은 묶기)
  python hybrid.py score    개발 10 + 20클립 채점 → runs/v5_hybrid/results.json
"""
from __future__ import annotations

import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import dense as D
import loop as L
import meaningful as M
from loop import HERE, kts

D20 = json.loads((HERE / "selection_dev20b.json").read_text(encoding="utf-8"))["videos"]
OUT = HERE / "runs" / "v5_hybrid"
DENSE = {**{v: HERE / "runs/dev10_v4_dense" for v in L.CLIPS}, **{v: HERE / "runs/dev20b_v4_dense" for v in D20}}
TOLS = (2.0, 5.0, 10.0)
WINS = (5, 10)
CTX = 10  # 임베딩 대비 창(초), meaningful.contrast와 같음


def snap_to(starts, targets, w):
    out = []
    for a in starts:
        b = min(targets, key=lambda x: abs(x - a)) if targets else a
        a2 = b if abs(b - a) <= w else a
        if not out or a2 > out[-1]:
            out.append(a2)
    return out


def contrast_curve(feats):
    n = len(feats)
    c = np.zeros(n)
    cs = np.vstack([np.zeros(feats.shape[1]), np.cumsum(feats, 0)])
    for t in range(1, n):
        a, b = max(0, t - CTX), min(n, t + CTX)
        x, y = (cs[t] - cs[a]) / (t - a), (cs[b] - cs[t]) / (b - t)
        c[t] = 1 - x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9)
    return c


def snap_emb(starts, curve, w):
    out = []
    for a in starts:
        lo, hi = max(1, a - w), min(len(curve) - 1, a + w)
        a2 = int(lo + np.argmax(curve[lo:hi + 1])) if hi >= lo else a
        if not out or a2 > out[-1]:
            out.append(a2)
    return out


def preds_of(v):
    n = int(D.ref()[v]["n"])
    feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)[:n]
    k8, k2 = D.fine_starts(v), list(kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"]))
    curve = contrast_curve(feats)
    src = {s: [x["start"] for x in json.loads((DENSE[v] / s / v / "steps.json").read_text(encoding="utf-8"))["steps"][1:]]
           for s in ("r3", "s3")}
    if v in L.CLIPS:
        src["bu_group_v2"] = list(json.loads((HERE / "runs/dev10_v2_bu" / v / "result.json").read_text(encoding="utf-8"))["coarse_noloop"])
    P = {"kts_d2": k2}
    for s, st in src.items():
        P[s] = st
        if s in ("r3", "s3"):  # 사후 가설(preregistration 「5판 사후 가설」): 3초 판독 경계 앞당기기
            for sh in (1, 2):
                P[f"{s}_sh{sh}"] = sorted({x - sh for x in st if x - sh >= 1})
        for w in WINS:
            P[f"{s}_k8_w{w}"] = snap_to(st, k8, w)
            P[f"{s}_k2_w{w}"] = snap_to(st, k2, w)
            P[f"{s}_emb_w{w}"] = snap_emb(st, curve, w)
    return n, P


def clip_row(starts, ref, n, v, nm):
    row = dict(k=len(starts), nref=len(ref), n=n)
    for tol in TOLS:
        row[f"tp{tol:g}"] = L.match([s - 0.5 for s in starts], [r - 0.5 for r in ref], tol)
        rng = random.Random(f"5|{v}|{nm}|{tol}")
        row[f"rtp{tol:g}"] = float(np.mean([L.match([s - 0.5 for s in M.rand_starts(rng, len(starts), n)], [r - 0.5 for r in ref], tol)
                                            for _ in range(100)]))
    Mx = M.overlap_stats(starts, ref, n)
    row["pur"], row["cov"], row["nmi"] = float(Mx.max(1).sum()), float(Mx.max(0).sum()), float(M.nmi(Mx))
    rng = random.Random(f"5seg|{v}|{nm}")
    rs = []
    for _ in range(30):
        Rx = M.overlap_stats(M.rand_starts(rng, len(starts), n), ref, n)
        p, c = Rx.max(1).sum() / n, Rx.max(0).sum() / n
        rs.append(2 * p * c / (p + c))
    row["rand_segf"] = float(np.mean(rs))
    return row


def agg(rows):
    k, nr, n = (sum(r[x] for r in rows) for x in ("k", "nref", "n"))
    pur, cov = sum(r["pur"] for r in rows) / n, sum(r["cov"] for r in rows) / n
    out = dict(k=k, nref=nr, seg_f=2 * pur * cov / (pur + cov),
               seg_f_lift=2 * pur * cov / (pur + cov) - float(np.average([r["rand_segf"] for r in rows], weights=[r["n"] for r in rows])),
               nmi=float(np.average([r["nmi"] for r in rows], weights=[r["n"] for r in rows])))
    for tol in TOLS:
        tp, rtp = sum(r[f"tp{tol:g}"] for r in rows), sum(r[f"rtp{tol:g}"] for r in rows)
        out[f"tol{tol:g}"] = dict(P=tp / max(1, k), R=tp / max(1, nr), F1=2 * tp / max(1, k + nr), rand_F1=2 * rtp / max(1, k + nr))
    return out


def boot(rows, a, b, vids, metric, rng, B=2000):
    f = (lambda nm, vs: agg([rows[nm][v] for v in vs])["tol2"]["F1"]) if metric == "f1_2" else \
        (lambda nm, vs: agg([rows[nm][v] for v in vs])[metric])
    bs = []
    for _ in range(B):
        s = [vids[i] for i in rng.integers(0, len(vids), len(vids))]
        bs.append(f(a, s) - f(b, s))
    return dict(v=round(f(a, vids) - f(b, vids), 4), ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])


def score():
    sys.stdout.reconfigure(encoding="utf-8")
    R = D.ref()
    vids = list(L.CLIPS) + D20
    rows = {}
    for v in vids:
        n, P = preds_of(v)
        ref = [int(round(b + 0.5)) for b in R[v]["boundaries"]]
        for nm, st in P.items():
            rows.setdefault(nm, {})[v] = clip_row(st, ref, n, v, nm)
    sets = {"all30": vids, "dev10": list(L.CLIPS), "dev20b": D20}
    table = {s: {nm: agg([rows[nm][v] for v in vs]) for nm in rows if all(v in rows[nm] for v in vs)} for s, vs in sets.items()}
    rng = np.random.default_rng(20261104)
    diffs = {"주: r3_k8_w10 − kts_d2 | ±2초 F1 | all30": boot(rows, "r3_k8_w10", "kts_d2", vids, "f1_2", rng),
             "확인: r3 − kts_d2 | 구간F 무작위 보정 | dev20b": boot(rows, "r3", "kts_d2", D20, "seg_f_lift", rng)}
    for nm in rows:
        if nm.startswith(("r3_", "s3_")) or nm in ("r3", "s3"):
            diffs[f"{nm} − kts_d2 | ±2초 F1 | all30"] = boot(rows, nm, "kts_d2", vids, "f1_2", rng)
        if nm.startswith("bu_group_v2"):
            diffs[f"{nm} − kts_d2 | ±2초 F1 | dev10"] = boot(rows, nm, "kts_d2", list(L.CLIPS), "f1_2", rng)
    for nm in ("r3_k8_w10", "r3_emb_w10", "r3_k2_w10"):
        diffs[f"{nm} − r3 | ±2초 F1 | all30"] = boot(rows, nm, "r3", vids, "f1_2", rng)
        diffs[f"{nm} − r3 | 구간F | all30"] = boot(rows, nm, "r3", vids, "seg_f", rng)
    for nm in ("r3_sh1", "r3_sh2", "s3_sh1", "s3_sh2"):
        diffs[f"사후 확인: {nm} − kts_d2 | ±2초 F1 | dev20b"] = boot(rows, nm, "kts_d2", D20, "f1_2", rng)
        diffs[f"사후 참고: {nm} − kts_d2 | ±2초 F1 | dev10(고른 자료)"] = boot(rows, nm, "kts_d2", list(L.CLIPS), "f1_2", rng)
    diffs["s3 − kts_d2 | 구간F 무작위 보정 | dev20b"] = boot(rows, "s3", "kts_d2", D20, "seg_f_lift", rng)
    diffs["r3 − kts_d2 | 구간F 무작위 보정 | all30"] = boot(rows, "r3", "kts_d2", vids, "seg_f_lift", rng)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(dict(sets={k: len(v) for k, v in sets.items()}, table=table, diffs=diffs, per_clip=rows),
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    for s in sets:
        print(f"== {s}")
        for nm, a in table[s].items():
            t = " ".join(f"±{x:g} P{a[f'tol{x:g}']['P']:.3f} R{a[f'tol{x:g}']['R']:.3f} F{a[f'tol{x:g}']['F1']:.3f}({a[f'tol{x:g}']['rand_F1']:.3f})" for x in TOLS)
            print(f"{nm:18s} k={a['k']:4d}/{a['nref']} 구간F {a['seg_f']:.3f}(+{a['seg_f_lift']:.3f}) NMI {a['nmi']:.3f} | {t}")
    for k, d in diffs.items():
        print(k, d)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        D.READ3, D.RUN = HERE / "runs/dev20b_v4_read3", HERE / "runs/dev20b_v4_dense"
        D.L370 = M.L370
        R = D.ref()
        jobs = [(s, v) for s in ("r3", "s3") for v in (sys.argv[2:] or D20)]
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "5"))) as pool:
            list(pool.map(lambda sv: D.run_one(sv[0], sv[1], int(R[sv[1]]["n"])), jobs))
    elif sys.argv[1] == "score":
        score()
