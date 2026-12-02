"""영상별 경계 수 규칙의 Breakfast 3인칭 이전 시험(모델 호출 없음). design: 후속시험_사전등록.md 시험 1.
python bf_density.py select   # 선택용 20편 교차 검증 → final_bf.json, runs/bf_select.json
python bf_density.py confirm  # 확인용 60편 1회 → runs/bf_confirm.json
"""
import json, pathlib, random, sys

import numpy as np
from scipy.stats import spearmanr

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import density_cv as dc  # noqa: E402
from density_cv import f, lab  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

W = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/breakfast_503")
RUNS = W / "runs503"; SEL = json.loads((W / "selection503.json").read_text(encoding="utf-8"))["videos"]
lab.WORK = W / "work"; lab.LUNA_RUNS["bf_s"] = [(str(RUNS), ("sel_b120w320_v4f",))]; lab.LUNA_RUNS["bf_c"] = [(str(RUNS), ("conf_b120w320_v4f",))]
FIX = dict(action=4, object=3); R0 = dict(action=(2, .5), object=(0, .75)); SEED = 20261107; LV = lab.LEVELS
dc.GRID["A_rate"] = [(a, b) for a in (0, .5, 1, 2, 3, 4) for b in (0, .05, .1, .2, .3, .5, .75, 1)]


def load(split, kind):
    return [dc.Vid(x["id"], dict(duration=x["duration"], refs=x["refs"], participant=x["participant"]), kind) for x in SEL if x["split"] == split]


def cnt(x, k, lv, tol=lab.TOL):
    k = max(1, min(k, len(x.p))); p = sorted(i - .5 for i in x.p[:k]); return len(match_boundaries(p, x.x["refs"][lv], tol)), len(p), len(x.x["refs"][lv])


def table(V, fn, tol=lab.TOL):
    return {lv: {x.v: cnt(x, fn(x, lv), lv, tol) for x in V} for lv in LV}


def main_of(C, S):
    return sum(f([C[lv][v] for v in S]) for lv in LV) / 2


fixk = lambda x, lv: round(FIX[lv] * x.m)
ratek = lambda Q: (lambda x, lv: round((Q[lv][0] + Q[lv][1] * x.rate[lv]) * x.m))


def select():
    V = load("select", "bf_s"); vs = [x.v for x in V]; parts = sorted({x.x["participant"] for x in V}); C = {lv: {} for lv in LV}
    for lv in LV:
        for p in parts:
            q = dc.fit([x for x in V if x.x["participant"] != p], "A_rate", lv)
            for x in V:
                if x.x["participant"] == p:
                    C[lv][x.v] = cnt(x, x.k("A_rate", q, lv), lv)
    F = table(V, fixk); Q = {lv: dc.fit(V, "A_rate", lv) for lv in LV}
    cv, base = main_of(C, vs), main_of(F, vs)
    out = dict(cv_R1=round(cv, 4), fixed=round(base, 4), cv_gain=round(cv - base, 4), R1={k: list(v) for k, v in Q.items()}, confirm_R1=bool(cv - base > 0)); print(json.dumps(out))
    (HERE / "runs" / "bf_select.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); (HERE / "final_bf.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def judge(d, lo):
    return "이전됨" if d >= .02 and lo > 0 else ("이전되지 않음" if d < .01 else "판단 불가")


def confirm():
    D = json.loads((HERE / "final_bf.json").read_text(encoding="utf-8")); V = load("confirm", "bf_c"); vs = [x.v for x in V]; F = table(V, fixk); out = dict(fixed=round(main_of(F, vs), 4))
    rng = random.Random(SEED); boots = [[rng.choice(vs) for _ in vs] for _ in range(2000)]
    arms = dict(R0=R0); arms.update({"R1": {k: tuple(v) for k, v in D["R1"].items()}} if D["confirm_R1"] else {})
    for n, Q in arms.items():
        A = table(V, ratek(Q)); x = sorted(main_of(A, b) - main_of(F, b) for b in boots); d = main_of(A, vs) - main_of(F, vs)
        r = dict(main=round(main_of(A, vs), 4), diff=round(d, 4), ci95=[round(x[50], 4), round(x[1949], 4)], verdict=judge(d, x[50]))
        r["k_error_mean"] = {lv: round(float(np.mean([abs(A[lv][v][1] - A[lv][v][2]) / max(1, A[lv][v][2]) for v in vs])), 3) for lv in LV}
        r["tol"] = {str(T): round(main_of(table(V, ratek(Q), T), vs) - main_of(table(V, fixk, T), vs), 4) for T in (3.0, 5.0)}
        sh = []
        for _ in range(1000):
            pm = {lv: rng.sample([y.rate[lv] for y in V], len(V)) for lv in LV}; C = {lv: {} for lv in LV}
            for lv in LV:
                for i, y in enumerate(V):
                    C[lv][y.v] = cnt(y, round((Q[lv][0] + Q[lv][1] * pm[lv][i]) * y.m), lv)
            sh.append(main_of(C, vs) - main_of(F, vs))
        sh.sort(); r["shuffle"] = dict(mean=round(sum(sh) / len(sh), 4), p95=round(sh[949], 4), share_at_or_above=round(sum(s >= d for s in sh) / len(sh), 4)); out[n] = r; print(n, json.dumps(r, ensure_ascii=False), flush=True)
    sp = {}
    for lv in LV:
        a = np.array([x.rate[lv] for x in V]); g = np.array([len(x.x["refs"][lv]) / x.m for x in V]); rs = []
        for _ in range(1000):
            idx = [rng.randrange(len(V)) for _ in V]; rs.append(spearmanr(a[idx], g[idx]).statistic)
        rs = sorted(np.nan_to_num(rs)); sp[lv] = dict(spearman=round(float(spearmanr(a, g).statistic), 3), ci95=[round(float(rs[25]), 3), round(float(rs[974]), 3)], luna_rate_per_min=round(float(a.mean()), 2), human_per_min=round(float(g.mean()), 2))
    out["spearman"] = sp; print(json.dumps(sp))
    (HERE / "runs" / "bf_confirm.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"select": select, "confirm": confirm}[sys.argv[1]]()
