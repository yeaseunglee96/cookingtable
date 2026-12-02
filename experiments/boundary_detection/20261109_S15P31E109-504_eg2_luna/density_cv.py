"""영상별 경계 수 시험(모델 호출 없음). 참가자 단위 교차 검증으로 방식을 고르고, 선언 후 잠금 35편을 1회 채점한다.
python density_cv.py dev              # 개발 23편 → runs/density_dev.json
python density_cv.py locked           # final_density.json으로 잠금 → runs/density_locked.json
"""
import json, math, pathlib, random, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
import scorers as sc  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

GRID = {"fixed": [(d,) for d in lab.DENS],
        "A_rate": [(a, b) for a in (0, 2, 4, 6, 8, 10) for b in (0, .1, .2, .3, .5, .75, 1)],
        "B_thresh": [(t,) for t in np.arange(-.5, 4.01, .25).round(2).tolist()],
        "C_penalty": [(c,) for c in (.02, .05, .1, .15, .2, .3, .4, .5, .75, 1, 1.5, 2)]}
_memo = {}


def smooth_labels(rows, L):
    """라벨이 바뀐 뒤 L초 안에 원래대로 돌아오면 그 변화를 지운다."""
    out = [dict(r) for r in rows]; i = 0
    key = lambda r: (r.get("verb"), r.get("object"))
    while i < len(out):
        j = i
        while j + 1 < len(out) and key(out[j + 1]) == key(out[i]):
            j += 1
        if i > 0 and j + 1 < len(out) and j - i + 1 <= L and key(out[i - 1]) == key(out[j + 1]):
            for k in range(i, j + 1):
                out[k]["verb"], out[k]["object"] = out[i - 1].get("verb"), out[i - 1].get("object")
        i = j + 1
    return out


def kind_for(L, split):
    if not L:
        return "b120f"
    kind = f"b120fD{L}"
    lab.LUNA_RUNS[kind] = [(f"{HERE.name}/runs/post", (kind,))]
    for v in lab.dataset(split):
        d = HERE / "runs" / "post" / kind / v
        if not (d / "labels.json").exists():
            d.mkdir(parents=True, exist_ok=True)
            (d / "labels.json").write_text(json.dumps(smooth_labels(sorted(lab.luna_rows(v, "b120f"), key=lambda r: int(r["t"])), L), ensure_ascii=False), encoding="utf-8")
    return kind


def peaks(s, dur, gap=2):
    order = np.argsort(-s[1:], kind="stable") + 1; taken = np.zeros(len(s) + gap + 1, bool); out = []
    for i in order:
        t = i - .5
        if 1.0 < t < dur - 1.0 and not taken[max(0, i - gap + 1):i + gap].any():
            out.append(int(i)); taken[i] = True
    return out


class Vid:
    def __init__(s, v, x, kind):
        s.v, s.x = v, x; raw = ri.lfuse(v, (kind,)); s.z = sc.zn(raw); s.p = peaks(raw, x["duration"]); s.m = x["duration"] / 60; s.n = len(raw)
        s.rate = {lv: float(lab.luna_change(v, len(raw), lv, kind).sum()) / s.m for lv in lab.LEVELS}
        s.top = np.cumsum([s.z[i] for i in s.p]) if s.p else np.zeros(0)

    def k(s, method, q, lv):
        if method == "fixed":
            return round(q[0] * s.m)
        if method == "A_rate":
            return round((q[0] + q[1] * s.rate[lv]) * s.m)
        if method == "B_thresh":
            return sum(s.z[i] > q[0] for i in s.p)
        best, bk = None, 1
        for k in range(1, len(s.p) + 1):
            c = -s.top[k - 1] + q[0] * k * (math.log(s.n / k) + 1)
            if best is None or c < best:
                best, bk = c, k
        return bk

    def counts(s, k, lv):
        k = max(1, min(k, len(s.p))); key = (s.v, id(s), k, lv)
        if key not in _memo:
            p = sorted(i - .5 for i in s.p[:k]); _memo[key] = (len(match_boundaries(p, s.x["refs"][lv], lab.TOL)), len(p), len(s.x["refs"][lv]))
        return _memo[key]


def f(c):
    tp, k, n = [sum(x[i] for x in c) for i in range(3)]; return 2 * tp / (k + n) if k + n else 0.


def fit(vs, method, lv):
    return max(GRID[method], key=lambda q: (round(f([x.counts(x.k(method, q, lv), lv) for x in vs]), 6), -GRID[method].index(q)))


def cv(vs, method):
    parts = sorted({x.x["participant"] for x in vs}); res = {}
    for lv in lab.LEVELS:
        c = []
        for p in parts:
            q = fit([x for x in vs if x.x["participant"] != p], method, lv)
            c += [x.counts(x.k(method, q, lv), lv) for x in vs if x.x["participant"] == p]
        tp, k, n = [sum(x[i] for x in c) for i in range(3)]
        res[lv] = dict(F=round(f(c), 4), precision=round(tp / k, 4), recall=round(tp / n, 4), predicted=k, gt=n)
    res["main"] = round((res["action"]["F"] + res["object"]["F"]) / 2, 4)
    return res


def dev():
    data = lab.dataset("dev"); V0 = [Vid(v, x, "b120f") for v, x in data.items()]; out = {m: cv(V0, m) for m in GRID}
    for m in GRID:
        print(m, json.dumps(out[m]), flush=True)
    best = max(("A_rate", "B_thresh", "C_penalty"), key=lambda m: out[m]["main"]); out["selected"] = best
    for L in (2, 3, 5):
        V = [Vid(v, x, kind_for(L, "dev")) for v, x in data.items()]; out[f"{best}+D{L}"] = cv(V, best); out[f"fixed+D{L}"] = cv(V, "fixed"); print(best, L, out[f"{best}+D{L}"]["main"], out[f"fixed+D{L}"]["main"], flush=True)
    (HERE / "runs" / "density_dev.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def locked():
    D = json.loads((HERE / "final_density.json").read_text(encoding="utf-8")); dd = lab.dataset("dev"); ld = lab.dataset("locked")
    kind_d, kind_l = kind_for(D["L"], "dev"), kind_for(D["L"], "locked")
    Vd = [Vid(v, x, kind_d) for v, x in dd.items()]; Vl = [Vid(v, x, kind_l) for v, x in ld.items()]; V0 = [Vid(v, x, "b120f") for v, x in ld.items()]; vs = list(ld)
    q = {lv: fit(Vd, D["method"], lv) for lv in lab.LEVELS}; print("params", q)
    A = {lv: {x.v: x.counts(x.k(D["method"], q[lv], lv), lv) for x in Vl} for lv in lab.LEVELS}
    R = {lv: {x.v: x.counts(x.k("fixed", (dict(action=12, object=8)[lv],), lv), lv) for x in V0} for lv in lab.LEVELS}
    F = lambda C, S: (f([C["action"][v] for v in S]) + f([C["object"][v] for v in S])) / 2
    rng = random.Random(20261109); b = [[rng.choice(vs) for _ in vs] for _ in range(2000)]; x = sorted(F(A, s) - F(R, s) for s in b)
    res = dict(params={k: list(v) for k, v in q.items()}, ref=round(F(R, vs), 4), new=round(F(A, vs), 4), diff=round(F(A, vs) - F(R, vs), 4), lo95=round(x[50], 4), hi95=round(x[1949], 4))
    for lv in lab.LEVELS:
        for n, C in (("ref", R), ("new", A)):
            c = list(C[lv].values()); tp, k, g = [sum(y[i] for y in c) for i in range(3)]; res[f"{n}_{lv}"] = dict(F=round(f(c), 4), precision=round(tp / k, 4), recall=round(tp / g, 4))
    print(json.dumps(res, ensure_ascii=False, indent=1))
    (HERE / "runs" / "density_locked.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"dev": dev, "locked": locked}[sys.argv[1]]()
