"""마디 4-13 채점. 정의는 PREREG.md 4·5절(마디 4-7 PREREG 4절과 같다).

채점 함수는 score_701.py(마디 4-7 score.py를 바이트 그대로 복사)를 import해서 쓴다. score_701.py는 다시
from_697/holdout.py(마디 1-카)의 strip·keys_of·hit·human_seconds·tally·ratio·boot 원문을 실행한다. 어느 것도 고치지 않았다.
python score_small.py <WORK>
  WORK: out/<후보>/{seq,conc}/, out/<후보>/*_phase.json, logs_<a|b>/{timings.tsv,gpu_mem.log,gpu.txt}, pods.json
  견줄 답: 마디 4-7의 27B 답(runs/20261112_run1/b/seq)과 Sonnet 답(…/c)을 다시 재지 않고 그대로 읽는다.
→ score.json(이 폴더)
"""
import collections as CC, json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME))
import score_701 as S  # noqa: E402

RUN701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline" / "runs" / "20261112_run1"
CANDS = {"q9": ("Qwen/Qwen3.5-9B", "a"), "g26": ("google/gemma-4-26B-A4B-it", "b"), "qvl8": ("Qwen/Qwen3-VL-8B-Instruct", "a")}
LABELS, NS, SETS = S.LABELS, S.NS, S.SETS


def loaddir(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def gpu_mem(work, tag, k):
    """그 후보의 서버가 뜬 때부터 끝난 때까지 nvidia-smi 메모리 최댓값(MiB)."""
    T = work / f"logs_{tag}" / "timings.tsv"; G = work / f"logs_{tag}" / "gpu_mem.log"
    if not (T.exists() and G.exists()):
        return None
    ev = {}
    for line in T.read_text().splitlines():
        t, e = line.split("\t"); ev.setdefault(e, int(t))
    t0 = ev.get(f"{k}_serve_start"); t1 = ev.get(f"{k}_done") or ev.get(f"{k}_run_rc_0")
    if not t0:
        return None
    mx = 0
    for line in G.read_text().splitlines():
        try:
            ts, rest = line.split(",", 1); ts = int(ts)
            if ts >= t0 and (t1 is None or ts <= t1):
                mx = max(mx, int(rest.split("MiB")[0].strip()))
        except Exception:
            pass
    return mx


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((RUN701 / "input_manifest.json").read_text(encoding="utf-8"))["videos"]
    pods = json.loads((work / "pods.json").read_text()) if (work / "pods.json").exists() else {}
    ref = {"b27": loaddir(RUN701 / "b" / "seq"), "c_sonnet": loaddir(RUN701 / "c")}
    refN = {p: {v: S.per_second(R.get(v, {}).get("readings") or [], man[v]["seconds"]) for v in LABELS} for p, R in ref.items()}
    res = dict(definition="PREREG.md 4·5절", videos=len(man), compared_to="마디 4-7 run1의 27B 답(b)과 Sonnet 답(c), 다시 재지 않음")
    for p in ref:
        T = NS["tally"](refN[p]); res[p] = {s: NS["ratio"](T, vids) for s, vids in SETS.items()}
    for k, (repo, tag) in CANDS.items():
        R = loaddir(work / "out" / k / "seq")
        if not R:
            res[k] = dict(repo=repo, measured=False); continue
        N = {}; Nstep = {}
        for v in LABELS:
            r = R.get(v, {}); n = man[v]["seconds"]
            N[v] = S.per_second(r.get("readings") or [], n); Nstep[v] = S.step_names(r.get("recipe"), n)
        T = NS["tally"](N); Ts = NS["tally"](Nstep)
        calls = [c for r in R.values() for c in r.get("calls", [])]
        times = {v: R[v]["timing"]["total_s"] for v in R}
        comp = {v: bool(R[v].get("complete")) for v in R}
        x = dict(repo=repo, measured=True, results=len(R), complete=sum(comp.values()), not_complete=[v for v in LABELS if not comp.get(v)],
                 states=dict(CC.Counter(R[v].get("state") for v in R)), external_api_calls=0, model_calls=len(calls),
                 failed_calls=sum(1 for c in calls if not c.get("ok")),
                 failed_by_stage=dict(CC.Counter(c["stage"] for c in calls if not c.get("ok"))),
                 finish_reasons=dict(CC.Counter(f"{c['stage']}:{(c.get('meta') or {}).get('finish')}" for c in calls)),
                 served_model=sorted({(c.get("meta") or {}).get("model") for c in calls if c.get("meta")} - {None}))
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len(R.get(v, {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids),
                        step_text_value=NS["ratio"](Ts, vids), steps=ps, human_steps=round(hs, 2), steps_ratio=ps / hs if hs else None,
                        steps_ratio_median=st.median([len(R.get(v, {}).get("recipe") or []) / S.human_steps(v) for v in vids]))
            for p in ref:
                x[s][f"minus_{p}"] = dict(diff=x[s]["value"] - res[p][s], ci95=NS["boot"](T, NS["tally"](refN[p]), vids))
        tv = list(times.values())
        x["time_s"] = dict(median=st.median(tv), max=max(tv), min=min(tv), over_120=[v for v, t in times.items() if t > 120])
        x["read_call_s_median"] = st.median([c["s"] for c in calls if c["stage"] == "read"])
        x["tokens"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls), output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls),
                           read_out_median=st.median([(c.get("meta") or {}).get("out_tokens") or 0 for c in calls if c["stage"] == "read"]))
        pod = pods.get(tag, {}); price = pod.get("cost_per_hr"); x["pod"] = pod
        x["gpu_mem_max_mib"] = gpu_mem(work, tag, k)
        ph = work / "out" / k / "conc_phase.json"
        if ph.exists():
            c = json.loads(ph.read_text()); x["conc_wall_s"] = c["wall_s"]; x["videos_per_hour"] = 23 * 3600 / c["wall_s"]
            x["conc_complete"] = sum(1 for r in loaddir(work / "out" / k / "conc").values() if r.get("complete"))
        if price:
            x["usd_per_video_seq"] = dict(median=price * x["time_s"]["median"] / 3600, mean=price * st.mean(tv) / 3600)
            if "videos_per_hour" in x:
                x["usd_per_video_conc"] = price / x["videos_per_hour"]
        crit = dict(c1_all_complete_no_external=x["complete"] == 23 and x["external_api_calls"] == 0,
                    c2_all_seq_le_120s=(x["results"] == 23 and not x["time_s"]["over_120"]),
                    c3_team16_ge_0_550=x["team16"]["value"] >= 0.550)
        crit["all"] = all(crit.values()); crit["sonnet_level_team16_ge_0_661"] = x["team16"]["value"] >= 0.661
        x["criteria"] = crit
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                                  steps=len(R.get(v, {}).get("recipe") or []), human_steps=round(S.human_steps(v), 2),
                                  time_s=times.get(v), complete=comp.get(v, False), state=R.get(v, {}).get("state"),
                                  n_rows=len(R.get(v, {}).get("readings") or []), n_frames=R.get(v, {}).get("n_frames")) for v in LABELS}
        x["examples"] = {v: dict(state=R.get(v, {}).get("state"), ko=R.get(v, {}).get("ko"),
                                 recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (R.get(v, {}).get("recipe") or []) if isinstance(s, dict)])
                         for v in S.EXAMPLES}
        res[k] = x
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k in CANDS:
        x = res[k]
        if x.get("measured"):
            print(k, "완주", x["complete"], "16편", round(x["team16"]["value"], 4), "7편", round(x["ek7"]["value"], 4), "단계배수", round(x["team16"]["steps_ratio"], 2),
                  "시간", x["time_s"]["median"], x["time_s"]["max"], len(x["time_s"]["over_120"]), "메모리", x["gpu_mem_max_mib"], x["criteria"])
        else:
            print(k, "못 잼")


if __name__ == "__main__":
    main()
