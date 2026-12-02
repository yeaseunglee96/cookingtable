"""마디 4-11 채점. 정의는 PREREG.md 5절.

4-7 score.py를 모듈로 불러 그 함수(per_second, step_names, human_steps와 마디 1-카의 tally·ratio·boot)를 고치지 않고 쓴다.
python score_711.py <RUN>   RUN: pods.json, <포드>/out/<판_방식>/{seq,conc}/, <포드>/out/<판_방식>/*_phase.json, <포드>/logs/
→ RUN/score_711.json, 화면에 요약
"""
import importlib.util, json, pathlib, re, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
B47 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
spec = importlib.util.spec_from_file_location("score47", B47 / "score.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
MAN = json.loads((B47 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
BASE = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in (B47 / "runs/20261112_run1/b/seq").glob("*.json")}
BASE_TEAM16, BASE_USD = 0.550, 0.05814


def names(R):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}


def load(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def marks(logs):
    m = {}
    t = logs / "timings.tsv"
    if t.exists():
        for line in t.read_text().splitlines():
            a, b = line.split("\t", 1); m.setdefault(b, int(a))
    return m


def gpu_series(logs):
    out = []
    f = logs / "gpu_mem.csv"
    if not f.exists():
        return out
    import datetime
    for line in f.read_text().splitlines():
        p = [x.strip() for x in line.split(",")]
        try:
            ts = datetime.datetime.strptime(p[0][:19], "%Y/%m/%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp()
            out.append((ts, int(p[1].split()[0]), int(p[2].split()[0])))
        except Exception:
            pass
    return out


def vllm_lines(logs, step):
    pat = re.compile(r"(Model loading took|model weights|KV cache|Available KV|memory profiling|Maximum concurrency|torch.compile|CUDA out of memory|OutOfMemory|ValueError|Error)", re.I)
    out = []
    for f in sorted(logs.glob(f"vllm_{step}*.log")):
        out += [f"{f.name}: " + l.strip()[:300] for l in f.read_text(errors="replace").splitlines() if pat.search(l)][:25]
    return out


def mem_of(logs, step, M, G):
    tags = [k[:-len("_ready")] for k in M if k.startswith(step) and k.endswith("_ready")]
    res = dict(tags=tags)
    for tag in tags:
        f = logs / f"{tag}_after_load.txt"
        if f.exists():
            res["after_load_mib"] = int(f.read_text().split()[0])
    a, b = M.get(f"{step}_run_start"), max([v for k, v in M.items() if k.startswith(f"{step}_run_rc_")] or [0])
    if a and b and G:
        w = [x[1] for x in G if a <= x[0] <= b]
        res["during_max_mib"] = max(w) if w else None
        res["gpu_total_mib"] = G[0][2]
    return res


def main():
    run = pathlib.Path(sys.argv[1])
    pf = run / "pods_all.json" if (run / "pods_all.json").exists() else run / "pods.json"
    pods = json.loads(pf.read_text()) if pf.exists() else {}
    Tb = NS["tally"](names(BASE))
    res = dict(definition="PREREG.md 5절", baseline=dict(team16=BASE_TEAM16, usd_per_video_seq_median=BASE_USD), steps={})
    for pod_dir in sorted(p for p in run.iterdir() if p.is_dir()):
        pod = pod_dir.name; logs = pod_dir / "logs"; M = marks(logs); G = gpu_series(logs)
        info = pods.get(pod, {}); price = info.get("cost_per_hr")
        gpu_txt = (logs / "gpu.txt").read_text().strip().splitlines()[-1] if (logs / "gpu.txt").exists() else None
        for sd in sorted(p for p in (pod_dir / "out").glob("*") if p.is_dir()):
            step = sd.name; R = load(sd / "seq")
            x = dict(pod=pod, gpu=gpu_txt, usd_per_hr=price, results=len(R), memory=mem_of(logs, step, M, G), vllm_log=vllm_lines(logs, step))
            o = logs / f"{step}_opts.txt"
            x["server_opts"] = o.read_text().strip() if o.exists() else None
            if R:
                comp = {v: bool(r.get("complete")) for v, r in R.items()}
                times = {v: r["timing"]["total_s"] for v, r in R.items()}
                x.update(complete=sum(comp.values()), not_complete=[v for v in R if not comp[v]])
                tv = list(times.values())
                x["time_s"] = dict(median=st.median(tv), max=max(tv), over_120=[v for v, t in times.items() if t > 120])
                calls = [c for r in R.values() for c in r.get("calls", [])]
                x["failed_calls"] = sum(1 for c in calls if not c.get("ok"))
                x["tokens"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls), output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls))
                if len(R) == 23:
                    N = names(R); T = NS["tally"](N); Ts = NS["tally"]({v: S.step_names((R.get(v) or {}).get("recipe"), MAN[v]["seconds"]) for v in LABELS})
                    for s, vids in SETS.items():
                        hs = sum(S.human_steps(v) for v in vids); ps = sum(len(R[v].get("recipe") or []) for v in vids)
                        x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids), step_text_value=NS["ratio"](Ts, vids),
                                    steps_ratio=ps / hs, minus_47_bf16=dict(diff=NS["ratio"](T, vids) - NS["ratio"](Tb, vids), ci95=NS["boot"](T, Tb, vids)))
                    x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                                              steps=len(R[v].get("recipe") or []), time_s=times[v], complete=comp[v]) for v in LABELS}
                    if price:
                        x["usd_per_video_seq_median"] = price * x["time_s"]["median"] / 3600
                        x["criteria"] = dict(c1_all_complete=x["complete"] == 23, c2_team16_ge_0_520=x["team16"]["value"] >= BASE_TEAM16 - 0.03,
                                             c3_usd_lt_0_058=x["usd_per_video_seq_median"] < BASE_USD)
                        x["criteria"]["all"] = all(x["criteria"].values())
            ph = sd / "conc_phase.json"
            if ph.exists():
                c = json.loads(ph.read_text()); cc = load(sd / "conc")
                x["conc"] = dict(wall_s=c["wall_s"], videos=c["videos"], videos_per_hour=c["videos"] * 3600 / c["wall_s"], complete=sum(1 for r in cc.values() if r.get("complete")))
                if price:
                    x["conc"]["usd_per_video"] = price / x["conc"]["videos_per_hour"]
            res["steps"][f"{pod}/{step}"] = x
            print(pod, step, gpu_txt, "결과", len(R), "완주", x.get("complete"), "16편", round(x["team16"]["value"], 4) if "team16" in x else None,
                  "시간", x.get("time_s", {}).get("median"), "편당$", round(x["usd_per_video_seq_median"], 4) if "usd_per_video_seq_median" in x else None,
                  "메모리", x["memory"], "기준", x.get("criteria"))
    (run / "score_711.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
