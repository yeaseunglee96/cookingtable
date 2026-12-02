"""마디 4-17 채점. 정의는 PREREG.md 4절.

채점 함수는 마디 4-13의 score_701.py(마디 4-7 score.py를 바이트 그대로 복사한 것)를 import해서 그대로 쓴다(고치지 않음).
python score_724.py <RUN>
  RUN: pods*.json, <포드>/out/<단계>/*.json, <포드>/out/<단계>_phase.json, <포드>/logs/timings.tsv
  흔들림 1번째 = 마디 4-13의 9B 답(master …713_smaller_vlm/runs/20261112_run1/q9/seq)을 다시 재지 않고 읽는다.
→ RUN/score_724.json, 화면 요약
"""
import json, math, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
B13 = ME.parent / "20261112_S15P31E109-713_smaller_vlm"
sys.path.insert(0, str(B13))
import score_701 as S  # noqa: E402

LABELS, NS, SETS = S.LABELS, S.NS, S.SETS
MAN = json.loads((ME.parent / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]


def loaddir(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, math.ceil(q * len(xs)) - 1))] if xs else None


def summarize(R):
    comp = {v: bool(r.get("complete")) for v, r in R.items()}
    times = {v: (r.get("timing") or {}).get("total_s") for v, r in R.items()}
    tv = [t for t in times.values() if t is not None]
    x = dict(results=len(R), complete=sum(comp.values()), failed=[v for v in R if not comp[v]],
             time_s=dict(median=st.median(tv), p95=pct(tv, 0.95), max=max(tv), over_120=sorted(v for v, t in times.items() if t and t > 120)) if tv else None)
    if len(R) == 23:
        N = {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}
        T = NS["tally"](N)
        for s, vids in SETS.items():
            x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids))
        x["per_video"] = {v: dict(value=(T[v][0] / T[v][1] if T[v][1] else None), time_s=times.get(v), complete=comp.get(v),
                                  n_frames=R[v].get("n_frames"), out_tokens=sum(((c.get("meta") or {}).get("out_tokens") or 0) for c in R[v].get("calls", [])),
                                  read_out_tokens=sum(((c.get("meta") or {}).get("out_tokens") or 0) for c in R[v].get("calls", []) if c.get("stage") == "read"),
                                  in_tokens=sum(((c.get("meta") or {}).get("in_tokens") or 0) for c in R[v].get("calls", [])),
                                  stage_s={c.get("stage"): c.get("s") for c in R[v].get("calls", [])}) for v in LABELS}
    return x


def main():
    run = pathlib.Path(sys.argv[1])
    pods = {}
    for f in sorted(run.glob("pods*.json")):
        pods.update(json.loads(f.read_text()))
    res = dict(definition="PREREG.md 4절", seq={}, conc={}, ready={})
    res["seq"]["r1_4-13"] = summarize(loaddir(B13 / "runs/20261112_run1/q9/seq"))
    for pod_dir in sorted(p for p in run.iterdir() if p.is_dir()):
        out = pod_dir / "out"
        for ph in sorted(p for p in out.glob("*") if p.is_dir()):
            R = loaddir(ph); x = summarize(R); x["pod"] = pod_dir.name
            pf = out / f"{ph.name}_phase.json"
            if pf.exists():
                p = json.loads(pf.read_text()); x["wall_s"] = p["wall_s"]; x["videos_per_hour"] = p["videos"] * 3600 / p["wall_s"]
            (res["seq"] if ph.name.startswith("seq") else res["conc"])[ph.name] = x
        tl = pod_dir / "logs/timings.tsv"
        if tl.exists() and pod_dir.name in pods:
            ev = {}
            for line in tl.read_text().splitlines():
                t, e = line.split("\t"); ev.setdefault(e, float(t))
            c0 = pods[pod_dir.name].get("created_unix")
            fa = next((v for k, v in ev.items() if k.startswith("first_answer_rc_")), None)
            rel = lambda k: round(ev[k] - c0, 1) if (c0 and k in ev) else None
            res["ready"][pod_dir.name] = dict(created_unix=c0, model_downloaded_here="model_download_start" in ev,
                                              container_start_s=rel("start"), model_copy_done_s=rel("model_copy_done"), pip_vllm_done_s=rel("pip_vllm_done"),
                                              serve_start_s=rel("q9_serve_start"), ready_s=rel("q9_ready"), first_answer_s=round(fa - c0, 1) if (c0 and fa) else None,
                                              serve_to_ready_s=round(ev["q9_ready"] - ev["q9_serve_start"], 1) if "q9_ready" in ev and "q9_serve_start" in ev else None)
    vals = [x["team16"]["value"] for x in res["seq"].values() if "team16" in x]
    if vals:
        res["seq_summary"] = dict(runs=len(vals), team16_min=min(vals), team16_max=max(vals), team16_range=max(vals) - min(vals),
                                  team16_sd=st.pstdev(vals) if len(vals) > 1 else None, all_complete=all(x["complete"] == 23 for x in res["seq"].values()),
                                  criterion_small_wobble=(len(vals) == 4 and max(vals) - min(vals) <= 0.03 and all(x["complete"] == 23 for x in res["seq"].values())))
    c4 = res["conc"].get("conc4")
    if c4:
        res["criterion_conc4"] = c4["complete"] == 23 and c4["results"] == 23 and c4["time_s"]["max"] <= 120
    (run / "score_724.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k, x in res["seq"].items():
        print("seq", k, x.get("complete"), round(x["team16"]["value"], 4) if "team16" in x else None, x.get("time_s"))
    for k, x in res["conc"].items():
        print(k, x.get("complete"), x.get("time_s"), x.get("wall_s"), x.get("videos_per_hour"))
    print("ready", res["ready"]); print("summary", res.get("seq_summary"), "conc4", res.get("criterion_conc4"))


if __name__ == "__main__":
    main()
