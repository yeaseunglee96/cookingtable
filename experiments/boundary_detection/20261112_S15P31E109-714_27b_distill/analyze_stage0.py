"""0단계 분석: 선생 설정(생각 켬·사진 한 장씩 1280·12장씩)과 4-7 27B 빠른 설정의 재료 비율을 영상별로 견준다(모델 호출 없음).
python analyze_stage0.py → runs/20261112_run1/stage0_analysis.json"""
import json, pathlib, statistics as st, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pod"))
import score714 as S  # noqa: E402
B = HERE.parent / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1"
man = json.loads((B / "input_manifest.json").read_text(encoding="utf-8"))["videos"]
R = HERE / "runs/20261112_run1"
Rt, Nt = S.names_of(R / "teacher_holdout", man, "rows")
Rb, Nb = S.names_of(B / "b/seq", man, "readings")
Tt, Tb = S.NS["tally"](Nt), S.NS["tally"](Nb)
out = dict(sets={}, per_video={})
for s, vids in S.SETS.items():
    out["sets"][s] = dict(teacher=S.NS["ratio"](Tt, vids), fast_b47=S.NS["ratio"](Tb, vids),
                          diff=S.NS["ratio"](Tt, vids) - S.NS["ratio"](Tb, vids), ci95=S.NS["boot"](Tt, Tb, vids),
                          videos_up=sum(1 for v in vids if Tt[v][0] > Tb[v][0]), videos_down=sum(1 for v in vids if Tt[v][0] < Tb[v][0]))
for v in S.LABELS:
    calls = Rt[v]["calls"]
    out["per_video"][v] = dict(set=S.LABELS[v]["set"], teacher=Tt[v][0] / Tt[v][1], fast_b47=Tb[v][0] / Tb[v][1], den=Tt[v][1],
                               calls=len(calls), retries=sum(1 for c in calls if c.get("attempt") == 1), length_cut=sum(1 for c in calls if c.get("finish") == "length"),
                               out_tokens=sum(c.get("out_tokens") or 0 for c in calls), call_s_max=max(c.get("s") or 0 for c in calls))
allc = [c for v in Rt for c in Rt[v]["calls"]]
out["calls"] = dict(n=len(allc), out_tokens_per_call_median=st.median(c["out_tokens"] for c in allc if c.get("out_tokens")),
                    in_tokens_per_call_median=st.median(c["in_tokens"] for c in allc if c.get("in_tokens")),
                    call_s_median=st.median(c["s"] for c in allc if c.get("s")), length_cut=sum(1 for c in allc if c.get("finish") == "length"),
                    retries=sum(1 for c in allc if c.get("attempt") == 1))
# 선생과 빠른 설정이 고른 이름이 다른 초의 예(16편, 가장 많이 바뀐 짝)
import collections
pairs = collections.Counter()
for v in S.SETS["team16"]:
    for a, b in zip(Nt[v], Nb[v]):
        if a != b:
            pairs[(b, a)] += 1
out["top_changed_names_fast_to_teacher_team16"] = [dict(fast=b, teacher=a, seconds=n) for (b, a), n in pairs.most_common(15)]
(R / "stage0_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(dict(sets=out["sets"], calls=out["calls"]), ensure_ascii=False))
for v, x in out["per_video"].items():
    print(v, x["set"], round(x["teacher"], 2), round(x["fast_b47"], 2), x["length_cut"], x["out_tokens"])
print(out["top_changed_names_fast_to_teacher_team16"][:10])
