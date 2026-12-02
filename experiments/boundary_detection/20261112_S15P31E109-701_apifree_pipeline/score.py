"""마디 4-7 채점. 정의는 PREREG.md 4·5절.

채점 함수는 from_697/holdout.py(마디 1-카, 697 브랜치 5a874a2d23 그대로 복사)의 strip·keys_of·hit·human_seconds·tally·ratio·boot의
원문을 파일에서 꺼내 그대로 실행한다(holdout.py는 다른 실험 폴더를 불러오므로 통째로 import하지 않는다).
python score.py <WORK>   WORK: data/manifest.json, out_a/{seq,conc}/, out_a/*_phase.json, out_b/…, out_c/*.json, pods.json
→ score.json(이 폴더)
"""
import ast, collections as CC, json, pathlib, random, re, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME / "pod"))
import app_flow  # noqa: E402

F = ME / "from_697"
NS = dict(re=re, random=random, CC=CC, json=json, SEED=20261111,
          TABLE=json.loads((F / "name_table.json").read_text(encoding="utf-8")),
          LABELS=json.loads((F / "labels.json").read_text(encoding="utf-8"))["videos"])
_src = (F / "holdout.py").read_text(encoding="utf-8")
for node in ast.parse(_src).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("strip", "keys_of", "hit", "human_seconds", "tally", "ratio", "boot"):
        exec(compile(ast.Module(body=[node], type_ignores=[]), "holdout.py", "exec"), NS)
LABELS = NS["LABELS"]
SETS = {"team16": [v for v, x in LABELS.items() if x["set"] == "team16"], "ek7": [v for v, x in LABELS.items() if x["set"] == "ek7"]}
PATHS = ("a", "b", "c")
EXAMPLES = ("sha256-dccab305e722", "sha256-e278c5b57242", "sha256-ca2f567d41c9")


def per_second(rows, n, field="object"):
    rd = sorted(((app_flow._as_int(r.get("t")), str(r.get(field, "") or "").strip().lower()) for r in rows), key=lambda x: x[0])
    arr = [""] * n; j = 0
    for t in range(n):
        while j + 1 < len(rd) and rd[j + 1][0] <= t:
            j += 1
        arr[t] = rd[j][1] if rd else ""
    return arr


def step_names(steps, n):
    arr = [""] * n
    for s in steps or []:
        if not isinstance(s, dict):
            continue
        try:
            a, b = float(s.get("start")), float(s.get("end"))
        except Exception:
            continue
        for t in range(n):
            if a <= t < b:
                arr[t] = str(s.get("step") or "").lower()
    return arr


def human_steps(v):
    L = LABELS[v]["labels"]
    return sum(len(r) for r in L.values()) / len(L)


def load(work, p):
    d = work / ("out_c" if p == "c" else f"out_{p}/seq")
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


def main():
    work = pathlib.Path(sys.argv[1])
    man = json.loads((work / "data/manifest.json").read_text(encoding="utf-8"))["videos"]
    pods = json.loads((work / "pods.json").read_text()) if (work / "pods.json").exists() else {}
    R = {p: load(work, p) for p in PATHS}
    res = dict(definition="PREREG.md 4절", videos=len(man))
    names = {}
    for p in PATHS:
        if not R[p]:
            res[p] = dict(measured=False); continue
        N = {}; Nstep = {}; Ning = {}; Nact = {}
        for v in LABELS:
            r = R[p].get(v, {}); n = man[v]["seconds"]; rows = r.get("readings") or []
            N[v] = per_second(rows, n); Nstep[v] = step_names(r.get("recipe"), n)
            if p == "a":
                Ning[v] = per_second(rows, n, "ingredient"); Nact[v] = per_second(rows, n, "action_object")
        names[p] = N
        T = NS["tally"](N); Ts = NS["tally"](Nstep)
        calls = [c for r in R[p].values() for c in r.get("calls", [])]
        ext = sum(1 for c in calls if c["stage"] in ("read", "recipe", "ko")) if p == "c" else 0
        times = {v: R[p][v]["timing"]["total_s"] for v in R[p]}
        comp = {v: bool(R[p][v].get("complete")) for v in R[p]}
        x = dict(measured=True, results=len(R[p]), complete=sum(comp.values()), not_complete=[v for v in LABELS if not comp.get(v)],
                 states=dict(CC.Counter(R[p][v].get("state") for v in R[p])), external_api_calls=ext, model_calls=len(calls),
                 failed_calls=sum(1 for c in calls if not c.get("ok")))
        for s, vids in SETS.items():
            hs = sum(human_steps(v) for v in vids); ps = sum(len(R[p].get(v, {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids),
                        step_text_value=NS["ratio"](Ts, vids), steps=ps, human_steps=round(hs, 2), steps_ratio=ps / hs if hs else None,
                        steps_ratio_median=st.median([len(R[p].get(v, {}).get("recipe") or []) / human_steps(v) for v in vids]))
            if p == "a":
                x[s]["ingredient_only_value"] = NS["ratio"](NS["tally"](Ning), vids)
                x[s]["action_object_only_value"] = NS["ratio"](NS["tally"](Nact), vids)
        tv = list(times.values())
        x["time_s"] = dict(median=st.median(tv) if tv else None, max=max(tv) if tv else None, min=min(tv) if tv else None,
                           over_120=[v for v, t in times.items() if t > 120])
        if p == "c":
            cost = [sum((c.get("meta") or {}).get("cost_usd_list") or 0 for c in R[p][v].get("calls", [])) for v in R[p]]
            x["list_price_usd_per_video"] = dict(mean=st.mean(cost) if cost else None, total=sum(cost))
            x["tokens"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls), output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls))
        else:
            ph = work / f"out_{p}/conc_phase.json"
            pod = pods.get(p, {}); price = pod.get("cost_per_hr")
            x["pod"] = pod
            if ph.exists():
                c = json.loads(ph.read_text()); x["conc_wall_s"] = c["wall_s"]; x["videos_per_hour"] = 23 * 3600 / c["wall_s"]
                cc = load_conc(work, p); x["conc_complete"] = sum(1 for r in cc.values() if r.get("complete"))
            if price:
                x["usd_per_video_seq"] = dict(median=price * x["time_s"]["median"] / 3600, mean=price * st.mean(tv) / 3600)
                if "videos_per_hour" in x:
                    x["usd_per_video_conc"] = price / x["videos_per_hour"]
            x["tokens"] = dict(input=sum(((c.get("meta") or {}).get("in_tokens") or 0) for c in calls), output=sum(((c.get("meta") or {}).get("out_tokens") or 0) for c in calls))
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None),
                                  steps=len(R[p].get(v, {}).get("recipe") or []), human_steps=round(human_steps(v), 2),
                                  time_s=times.get(v), complete=comp.get(v, False), state=R[p].get(v, {}).get("state")) for v in LABELS}
        res[p] = x
    # 기준 (다)와의 차이와 통과 기준
    if res.get("c", {}).get("measured"):
        Tc = NS["tally"](names["c"])
        for p in ("a", "b"):
            if not res[p].get("measured"):
                continue
            Tp = NS["tally"](names[p])
            for s, vids in SETS.items():
                res[p][s]["minus_c"] = dict(diff=res[p][s]["value"] - res["c"][s]["value"], ci95=NS["boot"](Tp, Tc, vids))
            crit = dict(c1_all_complete_no_external=res[p]["complete"] == 23 and res[p]["external_api_calls"] == 0,
                        c2_team16_not_below_c_by_0_05=res[p]["team16"]["minus_c"]["diff"] >= -0.05,
                        c3_all_seq_le_120s=(res[p]["results"] == 23 and not res[p]["time_s"]["over_120"]))
            crit["all"] = all(crit.values()); res[p]["criteria"] = crit
    # 예시 3편
    ex = {}
    for v in EXAMPLES:
        ex[v] = {p: dict(state=R[p].get(v, {}).get("state"), recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in (R[p].get(v, {}).get("recipe") or []) if isinstance(s, dict)],
                         ko=R[p].get(v, {}).get("ko"), first_rows=[(r.get("t"), r.get("verb"), r.get("object")) for r in (R[p].get(v, {}).get("readings") or [])[:12]])
                 for p in PATHS if R[p]}
        ex[v]["human"] = {w: [(r["start_s"], r["end_s"], r["label"]) for r in rs] for w, rs in LABELS[v]["labels"].items()}
    res["examples"] = ex
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for p in PATHS:
        if res[p].get("measured"):
            print(p, "완주", res[p]["complete"], "외부", res[p]["external_api_calls"], "16편", round(res[p]["team16"]["value"], 4), "7편", round(res[p]["ek7"]["value"], 4),
                  "단계배수", round(res[p]["team16"]["steps_ratio"], 2), "시간", res[p]["time_s"], res[p].get("criteria"))


def load_conc(work, p):
    d = work / f"out_{p}/conc"
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.exists() else {}


if __name__ == "__main__":
    main()
