"""마디 4-9 채점. 정의는 PREREG.md 4·5절.

마디 4-7의 score.py(그 안에서 마디 1-카 holdout.py의 채점 함수를 고치지 않고 꺼내 씀)를 모듈로 불러 per_second·human_steps·tally·ratio·boot를 그대로 쓴다.
기준 (기)는 4-7의 runs/20261112_run1/c/ 답(Sonnet, effort medium)을 다시 부르지 않고 같은 코드로 다시 센다.
python score_708.py <결과 폴더(a/ b/ c/ d/)>   → 이 폴더의 score.json
"""
import importlib.util, json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
_spec = importlib.util.spec_from_file_location("score701", P701 / "score.py"); S = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S)
NS, LABELS, SETS, EXAMPLES = S.NS, S.LABELS, S.SETS, S.EXAMPLES
PATHS = ("base", "a", "b", "c", "d")
BUDGET = 300.0
# 참고 비용(판정에 쓰지 않음, results.md 2절): CLI가 호출마다 보고한 modelUsage(토큰 종류별)와 costUSD에 최소제곱으로 맞춘 백만 토큰당 달러.
# 네 길 276회 호출에서 오차 1e-16 안으로 맞는다. 순서: 입력, 캐시 쓰기(1시간), 캐시 읽기, 출력.
RATE = {"claude-haiku-5-5": (0.1, 0.2, 0.01, 0.5), "claude-sonnet-5-5": (2.0, 4.0, 0.1, 10.0)}


def ref_costs(call):
    """(같은 조건 값, 캐시 없이 부른 값). 같은 조건: 캐시 읽기 토큰도 캐시 쓰기로 셈(앞 길이 남긴 캐시를 쓴 몫을 뺌).
    캐시 없이: 모든 입력 토큰을 기본 입력 단가로 셈(앱 서버가 캐시 없이 API를 부를 때의 정가 어림). modelUsage가 없으면(4-7 기준 답) in/out 토큰으로 셈."""
    m = call.get("meta") or {}; mu = m.get("model_usage")
    if not mu:
        r = RATE["claude-sonnet-5-5"]
        return (m.get("cost_usd_list") or 0, ((m.get("in_tokens") or 0) * r[0] + (m.get("out_tokens") or 0) * r[3]) / 1e6)
    same = nocache = 0.0
    for k, u in mu.items():
        r = RATE[k]; ci, cc, cr, co = u.get("inputTokens", 0), u.get("cacheCreationInputTokens", 0), u.get("cacheReadInputTokens", 0), u.get("outputTokens", 0)
        same += (ci * r[0] + (cc + cr) * r[1] + co * r[3]) / 1e6
        nocache += ((ci + cc + cr) * r[0] + co * r[3]) / 1e6
    return same, nocache


def load(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("*.json"))} if d.exists() else {}


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    R = {"base": load(P701 / "runs/20261112_run1/c")}
    for p in PATHS[1:]:
        R[p] = load(work / p)
    res = dict(definition="PREREG.md 4절", ref_rates_usd_per_mtok=RATE, videos=len(man), baseline_source="701 runs/20261112_run1/c (Sonnet, effort medium, 4-7에서 부른 답)")
    names = {}
    for p in PATHS:
        if not R[p]:
            res[p] = dict(measured=False); continue
        N = {v: S.per_second(R[p].get(v, {}).get("readings") or [], man[v]["seconds"]) for v in LABELS}
        names[p] = N; T = NS["tally"](N)
        calls = [c for r in R[p].values() for c in r.get("calls", [])]
        comp = {v: bool(R[p][v].get("complete")) for v in R[p]}
        times = {v: R[p][v]["timing"]["total_s"] for v in R[p]}
        cost = {v: sum((c.get("meta") or {}).get("cost_usd_list") or 0 for c in R[p][v].get("calls", [])) for v in R[p]}
        tin = {v: sum((c.get("meta") or {}).get("in_tokens") or 0 for c in R[p][v].get("calls", [])) for v in R[p]}
        tout = {v: sum((c.get("meta") or {}).get("out_tokens") or 0 for c in R[p][v].get("calls", [])) for v in R[p]}
        same = {v: sum(ref_costs(c)[0] for c in R[p][v].get("calls", [])) for v in R[p]}
        noc = {v: sum(ref_costs(c)[1] for c in R[p][v].get("calls", [])) for v in R[p]}
        cache_read = sum(u.get("cacheReadInputTokens", 0) for c in calls for u in ((c.get("meta") or {}).get("model_usage") or {}).values())
        stage_cost = {}
        for c in calls:
            stage_cost[c["stage"]] = stage_cost.get(c["stage"], 0) + ((c.get("meta") or {}).get("cost_usd_list") or 0)
        models = sorted({m for c in calls for m in ((c.get("meta") or {}).get("model") or [])})
        efforts = sorted({str((c.get("meta") or {}).get("effort")) for c in calls})
        x = dict(measured=True, results=len(R[p]), complete=sum(comp.values()), not_complete=[v for v in LABELS if not comp.get(v)],
                 model_calls=len(calls), failed_calls=sum(1 for c in calls if not c.get("ok")), models_reported=models, efforts=efforts,
                 frames_total=sum(R[p][v].get("n_frames", 0) for v in R[p]))
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len(R[p].get(v, {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids), steps=ps, human_steps=round(hs, 2),
                        steps_ratio=ps / hs if hs else None)
        tv = list(times.values()); cv = list(cost.values())
        x["time_s"] = dict(median=st.median(tv), mean=st.mean(tv), max=max(tv), min=min(tv))
        x["list_price_usd_per_video"] = dict(mean=st.mean(cv), median=st.median(cv), max=max(cv), total=sum(cv), by_stage_total=stage_cost)
        x["ref_cost_per_video"] = dict(same_condition_mean=st.mean(same.values()), no_cache_mean=st.mean(noc.values()), cache_read_tokens_total=cache_read,
                                       videos_per_300usd_same=BUDGET / st.mean(same.values()), videos_per_300usd_no_cache=BUDGET / st.mean(noc.values()))
        x["videos_per_300usd"] = BUDGET / st.mean(cv) if cv and st.mean(cv) else None
        x["tokens_per_video"] = dict(input_mean=st.mean(tin.values()), output_mean=st.mean(tout.values()), input_total=sum(tin.values()), output_total=sum(tout.values()))
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                                  steps=len(R[p].get(v, {}).get("recipe") or []), human_steps=round(S.human_steps(v), 2), time_s=times.get(v),
                                  usd=cost.get(v), usd_same=same.get(v), usd_no_cache=noc.get(v), in_tokens=tin.get(v), out_tokens=tout.get(v), complete=comp.get(v, False),
                                  state=R[p].get(v, {}).get("state")) for v in LABELS}
        res[p] = x
    Tb = NS["tally"](names["base"]); base_cost = res["base"]["list_price_usd_per_video"]["mean"]
    for p in PATHS[1:]:
        if not res[p].get("measured"):
            continue
        Tp = NS["tally"](names[p])
        for s, vids in SETS.items():
            res[p][s]["minus_base"] = dict(diff=res[p][s]["value"] - res["base"][s]["value"], ci95=NS["boot"](Tp, Tb, vids))
        c = res[p]["list_price_usd_per_video"]["mean"]
        res[p]["cost_vs_base"] = dict(ratio=c / base_cost, diff=c - base_cost)
        crit = dict(c1_all_23_complete=res[p]["complete"] == 23,
                    c2_team16_not_below_0711_by_more_than_0_05=res[p]["team16"]["value"] >= 0.711 - 0.05,
                    c2_also_vs_recounted_base=res[p]["team16"]["minus_base"]["diff"] >= -0.05,
                    c3_cost_per_video_le_0_0565=c <= 0.0565)
        crit["all"] = crit["c1_all_23_complete"] and crit["c2_team16_not_below_0711_by_more_than_0_05"] and crit["c3_cost_per_video_le_0_0565"]
        res[p]["criteria"] = crit
        res[p]["ref_criteria"] = dict(c3_same_condition_le_0_0565=res[p]["ref_cost_per_video"]["same_condition_mean"] <= 0.0565,
                                      no_cache_vs_base_no_cache_ratio=res[p]["ref_cost_per_video"]["no_cache_mean"] / res["base"]["ref_cost_per_video"]["no_cache_mean"])
    ex = {}
    for v in EXAMPLES:
        ex[v] = {p: dict(state=R[p].get(v, {}).get("state"), recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (R[p].get(v, {}).get("recipe") or []) if isinstance(s, dict)],
                         ko=R[p].get(v, {}).get("ko")) for p in PATHS if R[p]}
        ex[v]["human"] = {w: [(r["start_s"], r["end_s"], r["label"]) for r in rs] for w, rs in LABELS[v]["labels"].items()}
    res["examples"] = ex
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for p in PATHS:
        if res[p].get("measured"):
            print(p, "완주", res[p]["complete"], "16편", round(res[p]["team16"]["value"], 4), "7편", round(res[p]["ek7"]["value"], 4),
                  "단계배수", round(res[p]["team16"]["steps_ratio"], 2), "시간중앙", res[p]["time_s"]["median"],
                  "편당$", round(res[p]["list_price_usd_per_video"]["mean"], 4), res[p].get("criteria", {}).get("all"))


if __name__ == "__main__":
    main()
