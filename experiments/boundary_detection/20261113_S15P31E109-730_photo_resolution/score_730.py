"""마디 4-21 채점. 정의는 PREREG.md 4절.
마디 4-7 score.py(마디 1-카 holdout.py 채점 함수를 고치지 않고 꺼내 씀)를 모듈로 불러 per_second·tally·ratio·boot를 그대로 쓴다.
기준은 4-7 runs/20261112_run1/c/(448 칸 12장 묶음, Sonnet medium)의 판독 줄을 다시 부르지 않고 같은 코드로 센다.
python score_730.py <결과 폴더(a/ b/ c/)> <frames/manifest.json>  → 이 폴더의 score.json
"""
import importlib.util, json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
_spec = importlib.util.spec_from_file_location("score701", P701 / "score.py"); S = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S)
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
PATHS = ("base", "a", "b", "c")


def load(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("*.json"))} if d.exists() else {}


def main():
    work, fman = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))["videos"]
    R = {"base": load(P701 / "runs/20261112_run1/c")}
    for p in PATHS[1:]:
        R[p] = load(work / p)
    b_vids = [v for v in LABELS if "s1920" in fman[v]["sizes"]]
    subsets = dict(team16=SETS["team16"], ek7=SETS["ek7"], team16_1080=[v for v in SETS["team16"] if v in b_vids], ek7_1080=[v for v in SETS["ek7"] if v in b_vids])
    res = dict(definition="PREREG.md 4절", subsets=subsets, original_size={v: fman[v]["original_size"] for v in LABELS})
    T = {}
    for p in PATHS:
        if not R[p]:
            res[p] = dict(measured=False); continue
        N = {v: S.per_second(R[p].get(v, {}).get("readings") or [], fman[v]["seconds"]) for v in LABELS}
        T[p] = NS["tally"](N)
        vids = [v for v in LABELS if v in R[p]]
        cost = {v: sum((c.get("meta") or {}).get("cost_usd_list") or 0 for c in R[p][v].get("calls", []) if str(c.get("stage", "")).startswith("read")) for v in vids}
        tin = {v: sum((c.get("meta") or {}).get("in_tokens") or 0 for c in R[p][v].get("calls", []) if str(c.get("stage", "")).startswith("read")) for v in vids}
        tout = {v: sum((c.get("meta") or {}).get("out_tokens") or 0 for c in R[p][v].get("calls", []) if str(c.get("stage", "")).startswith("read")) for v in vids}
        rtime = {v: (R[p][v]["timing"]["total_s"] if p != "base" else sum(c["s"] for c in R[p][v]["calls"] if c["stage"] == "read")) for v in vids}
        calls = [c for v in vids for c in R[p][v].get("calls", []) if str(c.get("stage", "")).startswith("read")]
        x = dict(measured=True, results=len(vids), read_calls=len(calls), failed_calls=sum(1 for c in calls if not c.get("ok")),
                 states={s: sum(1 for v in vids if R[p][v].get("state") == s) for s in ("ok", "unread", "empty")},
                 rows_vs_frames=dict(rows=sum(len(R[p][v].get("readings") or []) for v in vids), frames=sum(len(fman[v]["times"]) for v in vids)),
                 models=sorted({m for c in calls for m in ((c.get("meta") or {}).get("model") or [])}))
        for s, vs in subsets.items():
            vs2 = [v for v in vs if v in R[p]]
            if vs2:
                x[s] = dict(n=len(vs2), hit=sum(T[p][v][0] for v in vs2), den=sum(T[p][v][1] for v in vs2), value=NS["ratio"](T[p], vs2))
        x["read_time_s"] = dict(median=st.median(rtime.values()), mean=st.mean(rtime.values()), max=max(rtime.values()))
        x["read_cost_usd_per_video"] = dict(mean=st.mean(cost.values()), total=sum(cost.values()))
        x["read_tokens_per_video"] = dict(input_mean=st.mean(tin.values()), output_mean=st.mean(tout.values()))
        x["videos_per_300usd_read_only"] = 300 / st.mean(cost.values())
        x["per_video"] = {v: dict(set=LABELS[v]["set"], original=fman[v]["original_size"], hit=T[p][v][0], den=T[p][v][1],
                                  value=(T[p][v][0] / T[p][v][1] if T[p][v][1] else None), rows=len(R[p][v].get("readings") or []),
                                  read_s=rtime[v], usd=cost[v], in_tokens=tin[v], out_tokens=tout[v], calls=R[p][v].get("n_calls", 1)) for v in vids}
        res[p] = x
    for p in ("a", "b", "c"):
        if not res[p].get("measured"):
            continue
        for s, vs in subsets.items():
            vs2 = [v for v in vs if v in R[p]]
            if vs2:
                res[p][s]["minus_base"] = dict(diff=NS["ratio"](T[p], vs2) - NS["ratio"](T["base"], vs2), base=NS["ratio"](T["base"], vs2), ci95=NS["boot"](T[p], T["base"], vs2))
    if res["b"].get("measured") and res["a"].get("measured"):
        for s in ("team16_1080", "ek7_1080"):
            vs = [v for v in subsets[s] if v in R["b"] and v in R["a"]]
            if vs:
                res["b"][s]["minus_a"] = dict(diff=NS["ratio"](T["b"], vs) - NS["ratio"](T["a"], vs), a=NS["ratio"](T["a"], vs), ci95=NS["boot"](T["b"], T["a"], vs))
    sizes = {n: dict(mean_kb=st.mean(fman[v]["sizes"][n]["bytes_mean"] for v in fman if n in fman[v]["sizes"]) / 1024) for n in ("s1920", "s1280", "s448")}
    res["frame_kb"] = sizes
    res["reading"] = dict(
        a_worth_regenerating=(res["a"].get("measured") and res["a"]["team16"]["minus_base"]["diff"] >= 0.03),
        stop_at_720=(res["b"].get("measured") and res["b"].get("team16_1080", {}).get("minus_a", {}).get("diff", 0) < 0.02))
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for p in PATHS:
        if res[p].get("measured"):
            print(p, {s: round(res[p][s]["value"], 4) for s in subsets if s in res[p]}, "편당$", round(res[p]["read_cost_usd_per_video"]["mean"], 4),
                  "시간", round(res[p]["read_time_s"]["median"], 1), "입력tok", round(res[p]["read_tokens_per_video"]["input_mean"]))
    print(res["reading"])


if __name__ == "__main__":
    main()
