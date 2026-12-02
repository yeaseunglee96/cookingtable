"""경계 점수 천장 진단(모델 호출 없음, 개발 23편). python ceiling.py → runs/ceiling.json
1 고정 밀도 천장: 사람 경계를 정답 삼아 분당 d개 규칙으로 고를 때의 최고 F1
2 간격: 사람 경계끼리 2초·4초 안에 붙은 비율
3 허용 폭 곡선: Luna·Terra를 ±1·2·3·5초로 채점
4 공통 오답: Luna와 Terra가 모두 못 맞힌 사람 경계 비율(±2초 안에 예측이 있는지)
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

lab.LUNA_RUNS["terra"] = [(f"{HERE.name}/runs", ("terra_full", "terra_st"))]
data = lab.dataset("dev"); D = dict(action=12, object=10); out = dict(density_per_min=D)
sc = {n: {v: ri.lfuse(v, (k,)) for v in data} for n, k in (("luna", "b120f"), ("terra", "terra"))}


def thin(ts, gap=2.0):
    r = []
    for t in sorted(ts):
        if not r or t - r[-1] >= gap:
            r.append(t)
    return r


ceil, gaps = {}, {}
for lv in lab.LEVELS:
    tp = k = n = g2 = g4 = pairs = 0
    for v, x in data.items():
        gt = x["refs"][lv]; kv = round(D[lv] * x["duration"] / 60)
        p = thin(gt)[:kv]; tp += len(match_boundaries(p, gt, lab.TOL)); k += kv; n += len(gt)
        for a, b in zip(gt, gt[1:]):
            pairs += 1; g2 += b - a < 2; g4 += b - a < 4
    ceil[lv] = dict(ceiling_f1=round(2 * tp / (k + n), 4), gt=n, predicted=k, gt_per_min=round(n / sum(x["duration"] for x in data.values()) * 60, 2))
    gaps[lv] = dict(pairs=pairs, under_2s=round(g2 / pairs, 4), under_4s=round(g4 / pairs, 4))
out["ceiling"] = ceil; out["ceiling_main"] = round((ceil["action"]["ceiling_f1"] + ceil["object"]["ceiling_f1"]) / 2, 4); out["gaps"] = gaps

picks = {n: {lv: {v: lab.pick(s[v], round(D[lv] * x["duration"] / 60), dur=x["duration"]) for v, x in data.items()} for lv in lab.LEVELS} for n, s in sc.items()}
tol = {}
for n in sc:
    tol[n] = {}
    for T in (1.0, 2.0, 3.0, 5.0):
        f = {}
        for lv in lab.LEVELS:
            tp = k = g = 0
            for v, x in data.items():
                p = picks[n][lv][v]; tp += len(match_boundaries(p, x["refs"][lv], T)); k += len(p); g += len(x["refs"][lv])
            f[lv] = round(2 * tp / (k + g), 4)
        tol[n][f"{int(T)}s"] = dict(f, main=round((f["action"] + f["object"]) / 2, 4))
out["tolerance"] = tol

miss = {}
for lv in lab.LEVELS:
    tot = lm = tm = both = 0
    for v, x in data.items():
        for t in x["refs"][lv]:
            a = not any(abs(t - p) <= lab.TOL for p in picks["luna"][lv][v]); b = not any(abs(t - p) <= lab.TOL for p in picks["terra"][lv][v])
            tot += 1; lm += a; tm += b; both += a and b
    miss[lv] = dict(gt=tot, luna_miss=round(lm / tot, 4), terra_miss=round(tm / tot, 4), both_miss=round(both / tot, 4), of_luna_miss_terra_also=round(both / max(1, lm), 4))
out["common_miss"] = miss
print(json.dumps(out, ensure_ascii=False, indent=1))
(HERE / "runs" / "ceiling.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

curve = {}
for lv in lab.LEVELS:
    curve[lv] = {}
    for d in lab.DENS:
        tp = k = n = 0
        for v, x in data.items():
            gt = x["refs"][lv]; kv = round(d * x["duration"] / 60); p = thin(gt)[:kv]; tp += len(match_boundaries(p, gt, lab.TOL)); k += kv; n += len(gt)
        curve[lv][d] = round(2 * tp / (k + n), 4)
out["ceiling_by_density"] = curve; print(json.dumps(curve))
best = {lv: max(curve[lv].values()) for lv in lab.LEVELS}; out["ceiling_best_density_main"] = round(sum(best.values()) / 2, 4); print(out["ceiling_best_density_main"])
prec = {lv: {} for lv in lab.LEVELS}
for n_ in sc:
    for lv in lab.LEVELS:
        tp = k = g = 0
        for v, x in data.items():
            p = picks[n_][lv][v]; tp += len(match_boundaries(p, x["refs"][lv], lab.TOL)); k += len(p); g += len(x["refs"][lv])
        prec[lv][n_] = dict(precision=round(tp / k, 4), recall=round(tp / g, 4), predicted=k, gt=g)
out["precision_recall_2s"] = prec; print(json.dumps(prec))
(HERE / "runs" / "ceiling.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
