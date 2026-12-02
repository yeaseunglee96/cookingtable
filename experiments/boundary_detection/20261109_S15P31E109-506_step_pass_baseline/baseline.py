"""CaptainCook4D 사람 주석으로 고정 시간표가 '다음 단계로 넘어가도 되는가'를 얼마나 틀리는지 잰다(모델 호출 없음, 영상 없음).
python baseline.py <주석 폴더> → runs/baseline.json
참가자를 하나씩 빼고 나머지로 단계별 시간표(평균, 분위수)를 만들어, 뺀 참가자의 단계에 적용한다.
조기 통과: 시간표 T가 실제 소요 시간 d보다 짧음(끝나지 않았는데 넘어감). 대기: T >= d일 때 T - d.
"""
import collections, json, pathlib, statistics as st, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent; D = pathlib.Path(sys.argv[1])
c = json.loads((D / "annotation_json/complete_step_annotations.json").read_text(encoding="utf-8")); errs = json.loads((D / "annotation_json/error_annotations.json").read_text(encoding="utf-8"))
tag = {}
for r in errs:
    for s in r.get("step_annotations", []):
        tag[(r["recording_id"], s["step_id"])] = [x.get("tag") for x in (s.get("errors") or [])]
rows = []
for rid, r in c.items():
    for s in r["steps"]:
        if s.get("start_time", -1) >= 0 and s["end_time"] > s["start_time"]:
            rows.append(dict(rid=rid, person=r["person_id"], key=(r["activity_id"], s["step_id"]), d=s["end_time"] - s["start_time"], err=bool(s.get("has_errors")), tags=tag.get((rid, s["step_id"]), [])))
by = collections.defaultdict(list)
for x in rows:
    by[x["key"]].append(x["d"])
spread = [(np.std(v) / np.mean(v), np.quantile(v, .9) / max(1e-6, np.quantile(v, .1)), max(v) / max(1e-6, min(v))) for v in by.values() if len(v) >= 10]
out = dict(recordings=len(c), steps_used=len(rows), step_types=len(by), step_types_with_10plus=len(spread), persons=len({x["person"] for x in rows}),
           spread=dict(median_cv=round(float(np.median([s[0] for s in spread])), 3), median_p90_over_p10=round(float(np.median([s[1] for s in spread])), 2), share_max_over_min_2x=round(float(np.mean([s[2] >= 2 for s in spread])), 3), share_p90_over_p10_2x=round(float(np.mean([s[1] >= 2 for s in spread])), 3)))
RULES = {"평균": None, "중앙값": .5, "75%": .75, "90%": .9, "95%": .95}
persons = sorted({x["person"] for x in rows}); pred = {n: [] for n in RULES}
for p in persons:
    tr = collections.defaultdict(list)
    for x in rows:
        if x["person"] != p:
            tr[x["key"]].append(x["d"])
    for x in rows:
        if x["person"] != p and False:
            continue
        if x["person"] == p and len(tr[x["key"]]) >= 5:
            for n, q in RULES.items():
                T = float(np.mean(tr[x["key"]])) if q is None else float(np.quantile(tr[x["key"]], q)); pred[n].append((T, x["d"], x["err"], x["tags"]))


def summ(a):
    if not a:
        return None
    early = [T < d for T, d, *_ in a]; wait = [T - d for T, d, *_ in a if T >= d]; short = [d - T for T, d, *_ in a if T < d]
    return dict(n=len(a), premature_rate=round(float(np.mean(early)), 4), median_wait_s=round(float(np.median(wait)), 1) if wait else None, median_short_by_s=round(float(np.median(short)), 1) if short else None)


out["rules"] = {}
for n, a in pred.items():
    out["rules"][n] = dict(all=summ(a), normal_steps=summ([x for x in a if not x[2]]), error_steps=summ([x for x in a if x[2]]), timing_error_steps=summ([x for x in a if "Timing Error" in x[3]]), technique_error_steps=summ([x for x in a if "Technique Error" in x[3]]))
print(json.dumps(out, ensure_ascii=False, indent=1))
(HERE / "runs").mkdir(exist_ok=True); (HERE / "runs" / "baseline.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
