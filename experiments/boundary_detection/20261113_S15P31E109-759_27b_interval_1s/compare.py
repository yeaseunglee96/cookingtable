"""마디 4-24: 1초(가) − 3초(나) 차이와 영상별 표. 채점 함수는 score_ing.py(= 731 복사본)·grouping_score.py·731 score_verb.py를 그대로 부른다.
python compare.py → compare.json, 화면 표(마크다운)"""
import json, pathlib, sys
ME = pathlib.Path(__file__).resolve().parent
sys.argv = [sys.argv[0]]
import score_ing as S, grouping_score as G
sys.path.insert(0, str(ME.parent / "20261113_S15P31E109-731_27b_grouping")); import score_verb as V
D = dict(s1=ME / "runs/20261113_run1/out/out_1s/seq", s3=ME.parent / "20261113_S15P31E109-731_27b_grouping/runs/20261113_run1/out/out_b/seq")
R = {k: S.ld(p) for k, p in D.items()}
T = {k: S.NS["tally"](S.names(r)) for k, r in R.items()}
H = {v: G.human(v) for v in G.LABELS}; n_of = lambda v: int(R["s1"][v]["seconds"])
PV = {k: G._pv({v: G.m_steps(R[k][v].get("recipe"), n_of(v)) for v in G.LABELS}, H, n_of) for k in R}
TV = {k: V.tally(R[k]) for k in R}
out = dict(ingredient={s: dict(s1=S.NS["ratio"](T["s1"], vids), s3=S.NS["ratio"](T["s3"], vids), ci95=S.NS["boot"](T["s1"], T["s3"], vids)) for s, vids in S.SETS.items()},
           verb={s: dict(s1=V.rate(TV["s1"], vids, 0), s3=V.rate(TV["s3"], vids, 0), ci95=V.boot(TV["s1"], TV["s3"], vids, 0)) for s, vids in V.SETS.items()},
           grouping={k: G.boot(PV["s1"], PV["s3"], list(G.LABELS), k) for k in ("B", "W")})
rows = []
for v in G.LABELS:
    a, b = R["s1"][v], R["s3"][v]
    rd = [c for c in a["calls"] if c["stage"] == "read"][0]["meta"]
    f = lambda x: "—" if x is None else f"{x:.2f}"
    rows.append(f"| {v} | {G.LABELS[v]['set']} | {a['seconds']} | {T['s3'][v][0]/T['s3'][v][1]:.3f} → {T['s1'][v][0]/T['s1'][v][1]:.3f} | {f(PV['s3'][v]['B'])}/{f(PV['s3'][v]['W'])} → {f(PV['s1'][v]['B'])}/{f(PV['s1'][v]['W'])} | {len(b['recipe'])} → {len(a['recipe'])} | {len(a['readings'])} | {rd['out_tokens']} | {b['timing']['total_s']:.0f} → {a['timing']['total_s']:.0f} | {b['timing']['total_s']/(b['seconds']/60):.1f} → {a['timing']['total_s']/(a['seconds']/60):.1f} |")
out["per_video_md"] = rows
(ME / "compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "per_video_md"}, ensure_ascii=False)); print("\n".join(rows))
