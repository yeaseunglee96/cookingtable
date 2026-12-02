"""마디 4-12 채점. 정의는 PREREG.md 4절.

채점 함수는 4-7의 score.py(master, 같은 저장소의 ../20261112_S15P31E109-701_apifree_pipeline/)를 불러 그대로 쓴다.
그 파일은 마디 1-카 holdout.py의 strip·keys_of·hit·human_seconds·tally·ratio·boot 원문을 그대로 실행한다. 고치지 않는다.
기준(4-7 27B 길)은 master의 runs/20261112_run1/b/seq/ 답을 다시 재지 않고 같은 함수로 다시 센다(0.550이 나와야 한다).
python score_712.py <WORK>   WORK: out/<길>/seq/*.json, pods.json(선택), logs_*/(선택) → score.json(이 폴더)
"""
import importlib.util, json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
S47 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
spec = importlib.util.spec_from_file_location("score47", S47 / "score.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
VARIANTS = ("g6", "g4", "s1")
EXAMPLES = S.EXAMPLES


def load_dir(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def summarize(R, man):
    N = {}; Nstep = {}
    for v in LABELS:
        r = R.get(v, {}); n = man[v]["seconds"]
        N[v] = S.per_second(r.get("readings") or [], n); Nstep[v] = S.step_names(r.get("recipe"), n)
    T = NS["tally"](N); Ts = NS["tally"](Nstep)
    calls = [c for r in R.values() for c in r.get("calls", [])]
    reads = {v: [c for c in R[v].get("calls", []) if c["stage"] == "read"] for v in R}
    times = {v: R[v]["timing"]["total_s"] for v in R}; comp = {v: bool(R[v].get("complete")) for v in R}
    x = dict(results=len(R), complete=sum(comp.values()), not_complete=[v for v in LABELS if not comp.get(v)],
             states={k: sum(1 for r in R.values() if r.get("state") == k) for k in set(r.get("state") for r in R.values())},
             model_calls=len(calls), failed_calls=sum(1 for c in calls if not c.get("ok")),
             read_finish={k: sum(1 for v in reads for c in reads[v] if (c.get("meta") or {}).get("finish") == k) for k in ("stop", "length")})
    for s, vids in SETS.items():
        hs = sum(S.human_steps(v) for v in vids); ps = sum(len(R.get(v, {}).get("recipe") or []) for v in vids)
        x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids),
                    step_text_value=NS["ratio"](Ts, vids), steps=ps, human_steps=round(hs, 2), steps_ratio=ps / hs if hs else None)
    tv = list(times.values())
    x["time_s"] = dict(median=st.median(tv) if tv else None, max=max(tv) if tv else None, min=min(tv) if tv else None,
                       over_120=[v for v, t in times.items() if t > 120])
    rin = [(c.get("meta") or {}).get("in_tokens") or 0 for v in reads for c in reads[v]]
    rout = [(c.get("meta") or {}).get("out_tokens") or 0 for v in reads for c in reads[v]]
    rs = [c["s"] for v in reads for c in reads[v]]
    x["read_call"] = dict(in_tokens_median=st.median(rin) if rin else None, in_tokens_max=max(rin) if rin else None, in_tokens_sum=sum(rin),
                          out_tokens_median=st.median(rout) if rout else None, out_tokens_sum=sum(rout), seconds_median=st.median(rs) if rs else None)
    x["tokens_all_calls"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls), output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls))
    x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                              steps=len(R.get(v, {}).get("recipe") or []), human_steps=round(S.human_steps(v), 2), time_s=times.get(v),
                              complete=comp.get(v, False), state=R.get(v, {}).get("state"), n_images=R.get(v, {}).get("n_images", R.get(v, {}).get("n_sheets")),
                              read_in_tokens=(reads.get(v) or [{}])[0].get("meta", {}).get("in_tokens") if reads.get(v) else None,
                              read_out_tokens=(reads.get(v) or [{}])[0].get("meta", {}).get("out_tokens") if reads.get(v) else None) for v in LABELS}
    return x, T


def gpu(work):
    out = {}
    for d in sorted(work.glob("logs_*")):
        g = d / "gpu_mem.log"; k = d / "kv_usage.log"; m = {}
        if g.exists():
            vals = [int(l.split(",")[1]) for l in g.read_text().splitlines() if l.count(",") >= 2 and l.split(",")[1].strip().isdigit()]
            m["nvidia_smi_used_mib_max"] = max(vals) if vals else None
        if k.exists():
            kv = [float(l.split(",")[1]) for l in k.read_text().splitlines() if "," in l]
            m["kv_cache_usage_max"] = max(kv) if kv else None
        for f in ("gpu.txt", "mem_after_load.txt", "pod_id.txt"):
            if (d / f).exists():
                m[f] = (d / f).read_text().strip()
        out[d.name] = m
    return out


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((S47 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    base, Tb = summarize(load_dir(S47 / "runs/20261112_run1/b/seq"), man)
    res = dict(definition="PREREG.md 4절", baseline_4_7_27b=base, gpu=gpu(work),
               pods=json.loads((work / "pods.json").read_text()) if (work / "pods.json").exists() else {})
    for p in VARIANTS:
        R = load_dir(work / "out" / p / "seq")
        if not R:
            res[p] = dict(measured=False); continue
        x, T = summarize(R, man); x["measured"] = True
        for s, vids in SETS.items():
            x[s]["minus_4_7_27b"] = dict(diff=x[s]["value"] - base[s]["value"], ci95=NS["boot"](T, Tb, vids))
        x["criteria"] = dict(all_complete=x["complete"] == 23, team16_ge_0_600=x["team16"]["value"] >= base["team16"]["value"] + 0.05,
                             team16_ge_0_661=x["team16"]["value"] >= 0.661)
        x["criteria"]["pass"] = x["criteria"]["all_complete"] and x["criteria"]["team16_ge_0_600"]
        res[p] = x
    res["node_pass"] = any(res[p].get("criteria", {}).get("pass") for p in VARIANTS)
    ex = {}
    for v in EXAMPLES:
        ex[v] = {}
        for p in VARIANTS:
            r = json.loads((work / "out" / p / "seq" / f"{v}.json").read_text(encoding="utf-8")) if (work / "out" / p / "seq" / f"{v}.json").exists() else {}
            ex[v][p] = dict(state=r.get("state"), recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (r.get("recipe") or []) if isinstance(s, dict)], ko=r.get("ko"))
        ex[v]["human"] = {w: [(r["start_s"], r["end_s"], r["label"]) for r in rs] for w, rs in LABELS[v]["labels"].items()}
    res["examples"] = ex
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("4-7 27B 다시 셈: 16편", round(base["team16"]["value"], 4), "7편", round(base["ek7"]["value"], 4), "완주", base["complete"])
    for p in VARIANTS:
        if res[p].get("measured"):
            x = res[p]
            print(p, "완주", x["complete"], "16편", round(x["team16"]["value"], 4), x["team16"]["minus_4_7_27b"], "7편", round(x["ek7"]["value"], 4),
                  "단계배수", round(x["team16"]["steps_ratio"], 2), "시간", x["time_s"]["median"], x["time_s"]["max"], "입력토큰", x["read_call"]["in_tokens_median"], x["criteria"])
    print("마디 통과", res["node_pass"])


if __name__ == "__main__":
    main()
