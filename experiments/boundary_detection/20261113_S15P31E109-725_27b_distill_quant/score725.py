"""마디 4-18 채점. 정의는 PREREG.md 4·5절. 4-7 score.py(그 안의 1-카 채점 함수)를 불러 그대로 쓴다.

python score725.py <WORK>   WORK: out_fp8/fp8/{seq,conc4}/, out_w4/w4/{seq,conc4}/, pods.json({"fp8": {...}, "w4": {...}})
비교: 4-15의 학습한 27B(master …716…/runs/20261112_run1/out_b/seq/), 지금 방식 Sonnet(4-7 runs/20261112_run1/c/). → 이 폴더 score.json
"""
import json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
P716 = ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill"
sys.path.insert(0, str(P701))
import score as S  # noqa: E402

MAN = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
PATHS = {"fp8": ("fp8", "out_fp8/fp8"), "w4": ("w4", "out_w4/w4")}


def ld(d):
    d = pathlib.Path(d)
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def names(R):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}


def main():
    work = pathlib.Path(sys.argv[1]); pods = json.loads((work / "pods.json").read_text()) if (work / "pods.json").exists() else {}
    R = {"d716": ld(P716 / "runs/20261112_run1/out_b/seq"), "c": ld(P701 / "runs/20261112_run1/c")}
    for k, (_, d) in PATHS.items():
        R[k] = ld(work / d / "seq")
    T = {k: NS["tally"](names(v)) for k, v in R.items()}
    res = dict(definition="PREREG.md 4·5절")
    for k, Rk in R.items():
        if not Rk:
            res[k] = dict(measured=False); continue
        times = {v: Rk[v]["timing"]["total_s"] for v in Rk}; tv = list(times.values())
        calls = [c for r in Rk.values() for c in r.get("calls", [])]
        x = dict(measured=True, results=len(Rk), complete=sum(1 for r in Rk.values() if r.get("complete")),
                 not_complete=[v for v in LABELS if not (Rk.get(v) or {}).get("complete")], failed_calls=sum(1 for c in calls if not c.get("ok")),
                 time_s=dict(median=st.median(tv), max=max(tv), over_120=[v for v, t in times.items() if t > 120]),
                 out_tokens_read_median=st.median([(c.get("meta") or {}).get("out_tokens") or 0 for c in calls if c["stage"] == "read"]))
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len((Rk.get(v) or {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[k][v][0] for v in vids), den=sum(T[k][v][1] for v in vids), value=NS["ratio"](T[k], vids), steps_ratio=ps / hs)
        x["per_video"] = {v: dict(set=LABELS[v]["set"], value=T[k][v][0] / T[k][v][1] if T[k][v][1] else None, time_s=times.get(v),
                                  complete=bool((Rk.get(v) or {}).get("complete")), steps=len((Rk.get(v) or {}).get("recipe") or [])) for v in LABELS}
        if k in PATHS:
            pk, d = PATHS[k]; pod = pods.get(pk, {}); x["pod"] = pod
            if pod.get("cost_per_hr"):
                x["usd_per_video_seq_median"] = pod["cost_per_hr"] * x["time_s"]["median"] / 3600
            c4 = ld(work / d / "conc4"); ph = work / d / "conc4_phase.json"
            if c4:
                ct = [r["timing"]["total_s"] for r in c4.values()]
                x["conc4"] = dict(results=len(c4), complete=sum(1 for r in c4.values() if r.get("complete")), per_request_median=st.median(ct),
                                  per_request_max=max(ct), over_120=sum(1 for t in ct if t > 120))
                if ph.exists():
                    w = json.loads(ph.read_text())["wall_s"]; x["conc4"].update(wall_s=w, videos_per_hour=23 * 3600 / w)
                    if pod.get("cost_per_hr"):
                        x["conc4"]["usd_per_video"] = pod["cost_per_hr"] * w / 3600 / 23
            x["minus_d716"] = {s: dict(diff=x[s]["value"] - res["d716"][s]["value"], ci95=NS["boot"](T[k], T["d716"], vids)) for s, vids in SETS.items()}
            x["minus_c"] = {s: dict(diff=x[s]["value"] - res["c"][s]["value"], ci95=NS["boot"](T[k], T["c"], vids)) for s, vids in SETS.items()}
            crit = dict(c1_all_complete_no_external=x["complete"] == 23, c2_all_seq_le_120s=(x["results"] == 23 and not x["time_s"]["over_120"]),
                        c3_team16_ge_0_661=x["team16"]["value"] >= 0.661)
            crit["all"] = all(crit.values()); x["criteria"] = crit
        res[k] = x
    ex = {}
    for v in S.EXAMPLES:
        ex[v] = {k: dict(ko=(Rk.get(v) or {}).get("ko"), first_rows=[(r.get("t"), r.get("verb"), r.get("object")) for r in ((Rk.get(v) or {}).get("readings") or [])[:10]])
                 for k, Rk in R.items() if Rk}
    res["examples"] = ex
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k in R:
        if res[k].get("measured"):
            x = res[k]; print(k, "완주", x["complete"], "16편", round(x["team16"]["value"], 4), "7편", round(x["ek7"]["value"], 4), "시간", x["time_s"], x.get("criteria"), x.get("conc4"))


if __name__ == "__main__":
    main()
