"""진단(모델 호출 없음, 개발 23편). python diag_density.py → runs/diag_density.json
A 잘못 낸 예측의 위치: ±2초 안에 사람 경계가 없는 예측 중, 사람 주석 구간이 덮지 않는 초의 비율과 Terra도 함께 낸 비율
B 영상별 최적 밀도 상한: 지금 점수 순위 그대로, 영상마다 사람 정답으로 가장 좋은 경계 수를 고른 점수
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
from ek_eval import annotations, match_boundaries  # noqa: E402

lab.LUNA_RUNS["terra"] = [(f"{HERE.name}/runs", ("terra_full", "terra_st"))]
data = lab.dataset("dev"); D = dict(action=12, object=8); DT = dict(action=12, object=10)
stable = json.loads((B / "20261101_S15P31E109-371_ek100_stable_view/selection_stable_dev.json").read_text(encoding="utf-8"))["clips"]
src = {v: (stable[v]["video_id"], stable[v]["start_s"]) if v in stable else (v, 0.0) for v in data}
ann = annotations(sorted({x[0] for x in src.values()}))
lu = {v: ri.lfuse(v, ("b120f",)) for v in data}; te = {v: ri.lfuse(v, ("terra",)) for v in data}
out = dict(A={}, B={})
for lv in lab.LEVELS:
    fp = unc = both = 0
    for v, x in data.items():
        vid, s0 = src[v]; p = lab.pick(lu[v], round(D[lv] * x["duration"] / 60), dur=x["duration"]); q = lab.pick(te[v], round(DT[lv] * x["duration"] / 60), dur=x["duration"])
        for t in p:
            if any(abs(t - g) <= lab.TOL for g in x["refs"][lv]):
                continue
            fp += 1; unc += not any(a["start"] <= t + s0 <= a["stop"] for a in ann[vid]); both += any(abs(t - u) <= lab.TOL for u in q)
    out["A"][lv] = dict(false_predictions=fp, uncovered_by_annotation=round(unc / fp, 4), terra_also=round(both / fp, 4))
    tp = k = n = tpf = kf = 0; ratio = []
    for v, x in data.items():
        g = x["refs"][lv]; best = (-1, 0, 0)
        for kv in range(1, max(2, round(30 * x["duration"] / 60)) + 1):
            p = lab.pick(lu[v], kv, dur=x["duration"]); h = len(match_boundaries(p, g, lab.TOL)); f = 2 * h / (len(p) + len(g)) if len(p) + len(g) else 0
            if f > best[0]:
                best = (f, h, len(p))
        tp += best[1]; k += best[2]; n += len(g); ratio.append(best[2] / max(1, len(g)))
        p = lab.pick(lu[v], round(D[lv] * x["duration"] / 60), dur=x["duration"]); tpf += len(match_boundaries(p, g, lab.TOL)); kf += len(p)
    out["B"][lv] = dict(fixed_f1=round(2 * tpf / (kf + n), 4), per_video_best_f1=round(2 * tp / (k + n), 4), mean_best_k_over_gt=round(sum(ratio) / len(ratio), 3))
fx = (out["B"]["action"]["fixed_f1"] + out["B"]["object"]["fixed_f1"]) / 2; bs = (out["B"]["action"]["per_video_best_f1"] + out["B"]["object"]["per_video_best_f1"]) / 2
out["B"]["main_fixed"] = round(fx, 4); out["B"]["main_per_video_best"] = round(bs, 4); out["B"]["gain"] = round(bs - fx, 4)
print(json.dumps(out, ensure_ascii=False, indent=1))
(HERE / "runs" / "diag_density.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
