"""마디 4-25: 8비트(가) − 양자화 전(나) 차이를 1초·3초 각각 센다. 759 compare.py와 같은 짜임이고 채점 함수는 그대로 부른다:
재료 score_ing.py(731 바이트 그대로), 동사 731 score_verb.py, 경계·단계 안 같음 grouping_score.py(731 바이트 그대로), 재료 빈칸은 762 eval_empty.py와 같은 세는 법.
python compare767.py [fp8_1s=<폴더>] [fp8_3s=<폴더>]   → compare767.json, 화면 표
기본 폴더: runs/20261113_run1/out_1s_merged, runs/20261113_run1/out_3s (fetch 뒤 merge_1s.py가 만듦)
"""
import collections, json, pathlib, statistics as st, sys
ME = pathlib.Path(__file__).resolve().parent
args = dict(a.split("=", 1) for a in sys.argv[1:])
sys.argv = [sys.argv[0]]
import score_ing as S, grouping_score as G  # noqa: E402
sys.path.insert(0, str(ME.parent / "20261113_S15P31E109-731_27b_grouping")); import score_verb as V  # noqa: E402
D = dict(base_1s=ME.parent / "20261113_S15P31E109-759_27b_interval_1s/runs/20261113_run1/out/out_1s/seq",
         base_3s=ME.parent / "20261113_S15P31E109-731_27b_grouping/runs/20261113_run1/out/out_b/seq",
         fp8_1s=pathlib.Path(args.get("fp8_1s", ME / "runs/20261113_run1/out_1s_merged")),
         fp8_3s=pathlib.Path(args.get("fp8_3s", ME / "runs/20261113_run1/out_3s")))
D = {k: p for k, p in D.items() if p.exists() and any(p.glob("*.json"))}
R = {k: {v: x for v, x in S.ld(p).items() if not v.endswith("_phase") and not v.startswith("_")} for k, p in D.items()}
IDLE = {"none", "idle", "wait", "", "rest", "watch"}   # 762 eval_empty.py와 같음


def empty(Rk):
    a = collections.defaultdict(collections.Counter)
    for v, x in Rk.items():
        g = "team16" if v.startswith("sha256-") else "ek7"
        for w in x.get("readings") or []:
            vb = str(w.get("verb") or "").strip().lower(); e = not str(w.get("object") or "").strip(); idle = vb in IDLE
            a[g]["rows"] += 1; a[g]["idle"] += idle; a[g]["empty_idle"] += e and idle; a[g]["empty"] += e
    return {g: dict(rows=c["rows"], empty=round(c["empty"] / c["rows"], 3), empty_among_idle=round(c["empty_idle"] / max(1, c["idle"]), 3)) for g, c in a.items()}


def speed(Rk, cost):
    per = {v: x["timing"]["total_s"] / (x["seconds"] / 60) for v, x in Rk.items()}
    tot = sum(x["timing"]["total_s"] for x in Rk.values()); mins = sum(x["seconds"] / 60 for x in Rk.values())
    rd = [c["meta"] for x in Rk.values() for c in x.get("calls", []) if c.get("stage") == "read" and c.get("meta")]
    return dict(n=len(Rk), complete=sum(1 for x in Rk.values() if x.get("complete")), failed_calls=sum(1 for x in Rk.values() for c in x.get("calls", []) if not c.get("ok")),
                cut_length=sum(1 for m in rd if m.get("finish") == "length"),
                s_per_video_min=dict(median=round(st.median(per.values()), 1), max=round(max(per.values()), 1), total=round(tot / mins, 1)),
                usd_per_video_min=None if cost is None else round(cost * (tot / 3600) / mins, 4),
                max_request_tokens=max(((m.get("in_tokens") or 0) + (m.get("out_tokens") or 0)) for m in rd) if rd else None,
                max_in_tokens=max((m.get("in_tokens") or 0) for m in rd) if rd else None)


H = {v: G.human(v) for v in G.LABELS}
n_of = lambda v: int(next(R[k][v]["seconds"] for k in R if v in R[k]))
PV = {k: G._pv({v: G.m_steps((R[k].get(v) or {}).get("recipe"), n_of(v)) for v in G.LABELS}, H, n_of) for k in R}
T = {k: S.NS["tally"](S.names(R[k])) for k in R}
TV = {k: V.tally(R[k]) for k in R}
sets = {"all23": list(G.LABELS), "team16": [v for v in G.LABELS if G.LABELS[v]["set"] == "team16"], "ek7": [v for v in G.LABELS if G.LABELS[v]["set"] == "ek7"]}
COST = json.loads(args["cost"]) if "cost" in args else {}
out = {}
for k in R:
    full = len(R[k]) == 23
    out[k] = dict(folder=str(D[k]), speed=speed(R[k], COST.get(k)), empty=empty(R[k]),
                  ingredient={s: S.NS["ratio"](T[k], vids) for s, vids in S.SETS.items()} if full else "23편 아님",
                  verb={s: V.rate(TV[k], vids, 0) for s, vids in V.SETS.items()} if full else "23편 아님",
                  grouping={s: {m: G.summary(PV[k], vids)[m]["mean"] for m in ("B", "W")} for s, vids in sets.items()} if full else "23편 아님")
for g in ("1s", "3s"):
    a, b = f"fp8_{g}", f"base_{g}"
    if a in R and b in R and len(R[a]) == 23:
        out[f"diff_{g}"] = dict(ingredient={s: dict(diff=S.NS["ratio"](T[a], vids) - S.NS["ratio"](T[b], vids), ci95=S.NS["boot"](T[a], T[b], vids)) for s, vids in S.SETS.items()},
                                verb={s: dict(diff=V.rate(TV[a], vids, 0) - V.rate(TV[b], vids, 0), ci95=V.boot(TV[a], TV[b], vids, 0)) for s, vids in V.SETS.items()},
                                grouping={m: G.boot(PV[a], PV[b], list(G.LABELS), m) for m in ("B", "W")})
        rows = []
        for v in G.LABELS:
            x, y = R[a][v], R[b][v]
            rows.append(f"| {v} | {G.LABELS[v]['set']} | {x['seconds']} | {T[b][v][0]/T[b][v][1]:.3f} → {T[a][v][0]/T[a][v][1]:.3f} | "
                        f"{PV[b][v]['B'] if PV[b][v]['B'] is None else round(PV[b][v]['B'],2)}/{PV[b][v]['W'] if PV[b][v]['W'] is None else round(PV[b][v]['W'],2)} → "
                        f"{PV[a][v]['B'] if PV[a][v]['B'] is None else round(PV[a][v]['B'],2)}/{PV[a][v]['W'] if PV[a][v]['W'] is None else round(PV[a][v]['W'],2)} | "
                        f"{len(y.get('recipe') or [])} → {len(x.get('recipe') or [])} | {y['timing']['total_s']/(y['seconds']/60):.1f} → {x['timing']['total_s']/(x['seconds']/60):.1f} |")
        out[f"per_video_md_{g}"] = rows
(ME / "compare767.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if not k.startswith("per_video")}, ensure_ascii=False, indent=1))
