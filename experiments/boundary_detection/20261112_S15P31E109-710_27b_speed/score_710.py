"""마디 4-10 채점. 정의는 PREREG.md 4·5절.

채점 함수는 마디 4-7의 score.py(그 안에서 from_697/holdout.py의 함수 원문을 그대로 실행)를 고치지 않고 불러 쓴다.
기준값은 다시 재지 않고 4-7의 실행 기록(runs/20261112_run1/b/seq = 27B 길, c = Sonnet)을 같은 함수로 다시 센다.
python score_710.py <WORK>   WORK: data/manifest.json, out/{a,b,c}/{seq,conc}/, out/{a,b,c}/*_phase.json, out/c_choice.json, pods.json
→ score.json(이 폴더)
"""
import importlib.util, json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P47 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
spec = importlib.util.spec_from_file_location("score47", P47 / "score.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
NS, LABELS, SETS, AF = S.NS, S.LABELS, S.SETS, S.app_flow
RUN47 = P47 / "runs/20261112_run1"
PATHS = ("a", "b", "c")
THRESH = 0.711 - 0.05   # 장부·Jira의 0.661


def loaddir(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def names_of(R, man):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], man[v]["seconds"]) for v in LABELS}


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((work / "data/manifest.json").read_text(encoding="utf-8"))["videos"]
    pods = json.loads((work / "pods.json").read_text()) if (work / "pods.json").exists() else {}
    price = (pods.get("q27") or {}).get("cost_per_hr")
    base = {"b47": loaddir(RUN47 / "b/seq"), "c47": loaddir(RUN47 / "c")}
    Tb = {k: NS["tally"](names_of(R, man)) for k, R in base.items()}
    res = dict(definition="PREREG.md 4절", videos=len(man), pod=pods.get("q27"),
               c_choice=json.loads((work / "out/c_choice.json").read_text(encoding="utf-8")) if (work / "out/c_choice.json").exists() else None)
    for k, R in base.items():
        res[k] = {s: NS["ratio"](Tb[k], vids) for s, vids in SETS.items()}
        tv = [R[v]["timing"]["total_s"] for v in R]
        res[k]["time_s"] = dict(median=st.median(tv), max=max(tv), over_120=sum(t > 120 for t in tv))
    for p in PATHS:
        R = loaddir(work / f"out/{p}/seq")
        if not R:
            res[p] = dict(measured=False); continue
        N = names_of(R, man); T = NS["tally"](N)
        calls = [c for r in R.values() for c in r.get("calls", [])]
        times = {v: R[v]["timing"]["total_s"] for v in R}
        comp = {v: bool(R[v].get("complete")) for v in R}
        x = dict(measured=True, results=len(R), complete=sum(comp.values()), not_complete=[v for v in LABELS if not comp.get(v)],
                 states={s: sum(1 for r in R.values() if r.get("state") == s) for s in {r.get("state") for r in R.values()}},
                 external_api_calls=0, model_calls=len(calls), failed_calls=sum(1 for c in calls if not c.get("ok")),
                 failed_read_calls=sum(1 for c in calls if c["stage"].startswith("read") and not c.get("ok")),
                 length_cut_calls=sum(1 for c in calls if (c.get("meta") or {}).get("finish") == "length"),
                 cfg=next(iter(R.values())).get("cfg"))
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len((R.get(v) or {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids),
                        steps=ps, human_steps=round(hs, 2), steps_ratio=ps / hs if hs else None,
                        minus_b47=dict(diff=NS["ratio"](T, vids) - res["b47"][s], ci95=NS["boot"](T, Tb["b47"], vids)),
                        minus_c47=dict(diff=NS["ratio"](T, vids) - res["c47"][s], ci95=NS["boot"](T, Tb["c47"], vids)))
        tv = list(times.values())
        x["time_s"] = dict(median=st.median(tv), max=max(tv), min=min(tv), over_120=[v for v, t in times.items() if t > 120],
                           read_median=st.median(R[v]["timing"].get("read_s", 0) for v in R))
        x["tokens"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls),
                           output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls),
                           read_output_per_video_median=st.median(sum((c.get("meta") or {}).get("out_tokens") or 0 for c in R[v]["calls"] if c["stage"].startswith("read")) for v in R))
        ph = work / f"out/{p}/conc_phase.json"
        if ph.exists():
            c = json.loads(ph.read_text()); x["conc_wall_s"] = c["wall_s"]; x["videos_per_hour"] = 23 * 3600 / c["wall_s"]
            cc = loaddir(work / f"out/{p}/conc"); x["conc_results"] = len(cc); x["conc_complete"] = sum(1 for r in cc.values() if r.get("complete"))
        if price:
            x["usd_per_video_seq"] = dict(median=price * x["time_s"]["median"] / 3600, mean=price * st.mean(tv) / 3600)
            if "videos_per_hour" in x:
                x["usd_per_video_conc"] = price / x["videos_per_hour"]
        crit = dict(c1_all_complete_no_external=x["complete"] == 23 and x["external_api_calls"] == 0,
                    c2_all_seq_le_120s=(x["results"] == 23 and not x["time_s"]["over_120"]),
                    c3_team16_ge_0_661=x["team16"]["value"] >= THRESH - 1e-12)
        crit["all"] = all(crit.values())
        crit["verdict"] = ("27B 길을 쓸 수 있다" if crit["all"] else
                           "속도는 됨, 정확도 모자람" if crit["c1_all_complete_no_external"] and crit["c2_all_seq_le_120s"] else "못 씀")
        crit["team16_short_of_0_661"] = THRESH - x["team16"]["value"]
        x["criteria"] = crit
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                                  b47_value=(Tb["b47"][v][0] / Tb["b47"][v][1] if Tb["b47"][v][1] else None),
                                  steps=len((R.get(v) or {}).get("recipe") or []), human_steps=round(S.human_steps(v), 2),
                                  time_s=times.get(v), b47_time_s=(base["b47"].get(v) or {}).get("timing", {}).get("total_s"),
                                  complete=comp.get(v, False), state=(R.get(v) or {}).get("state")) for v in LABELS}
        res[p] = x
    ex = {}
    for v in S.EXAMPLES:
        ex[v] = {}
        for p in PATHS:
            r = loaddir(work / f"out/{p}/seq").get(v)
            if r:
                ex[v][p] = dict(state=r.get("state"), recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (r.get("recipe") or []) if isinstance(s, dict)], ko=r.get("ko"))
        r = base["b47"].get(v) or {}
        ex[v]["b47"] = dict(recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (r.get("recipe") or []) if isinstance(s, dict)], ko=r.get("ko"))
        ex[v]["human"] = {w: [(q["start_s"], q["end_s"], q["label"]) for q in rs] for w, rs in LABELS[v]["labels"].items()}
    res["examples"] = ex
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("기준 b47", res["b47"], "c47", res["c47"])
    for p in PATHS:
        if res[p].get("measured"):
            x = res[p]
            print(p, x["cfg"], "완주", x["complete"], "16편", round(x["team16"]["value"], 4), "7편", round(x["ek7"]["value"], 4),
                  "단계배수", round(x["team16"]["steps_ratio"], 2), "시간", x["time_s"]["median"], x["time_s"]["max"], len(x["time_s"]["over_120"]),
                  "시간당", round(x.get("videos_per_hour") or 0, 1), x["criteria"]["verdict"])


if __name__ == "__main__":
    main()
