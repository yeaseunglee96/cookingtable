"""마디 4-14 채점. 701 score.py와 같은 함수(from_697/holdout.py의 tally·ratio·boot 원문)와 같은 초 단위 이름 규칙(per_second)을 쓴다.

python score714.py teacher <선생 결과 폴더> <manifest.json>                 → 0단계 값(판독 줄 rows만 채점)
python score714.py student <학생 seq 폴더> <manifest.json> [<4-7 b seq 폴더>] → 2단계 값(앱 형식 결과 readings), 4-7 27B와의 차이·95% 구간
출력은 표준 출력의 JSON 한 줄(마지막 줄).
"""
import ast, collections as CC, json, pathlib, random, re, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME))
import app_flow  # noqa: E402

F = ME / "from_697"
NS = dict(re=re, random=random, CC=CC, json=json, SEED=20261111,
          TABLE=json.loads((F / "name_table.json").read_text(encoding="utf-8")),
          LABELS=json.loads((F / "labels.json").read_text(encoding="utf-8"))["videos"])
for node in ast.parse((F / "holdout.py").read_text(encoding="utf-8")).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("strip", "keys_of", "hit", "human_seconds", "tally", "ratio", "boot"):
        exec(compile(ast.Module(body=[node], type_ignores=[]), "holdout.py", "exec"), NS)
LABELS = NS["LABELS"]
SETS = {"team16": [v for v, x in LABELS.items() if x["set"] == "team16"], "ek7": [v for v, x in LABELS.items() if x["set"] == "ek7"]}


def per_second(rows, n):   # 701 score.py per_second와 같은 식
    rd = sorted(((app_flow._as_int(r.get("t")), str(r.get("object", "") or "").strip().lower()) for r in rows), key=lambda x: x[0])
    arr = [""] * n; j = 0
    for t in range(n):
        while j + 1 < len(rd) and rd[j + 1][0] <= t:
            j += 1
        arr[t] = rd[j][1] if rd else ""
    return arr


def human_steps(v):
    L = LABELS[v]["labels"]
    return sum(len(r) for r in L.values()) / len(L)


def names_of(d, man, key):
    R = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json") if not f.stem.startswith("_")}
    return R, {v: per_second(R.get(v, {}).get(key) or [], man[v]["seconds"]) for v in LABELS}


def main():
    mode, d, mp = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
    man = json.loads(mp.read_text(encoding="utf-8"))["videos"]
    key = "rows" if mode == "teacher" else "readings"
    R, N = names_of(d, man, key)
    T = NS["tally"](N)
    res = dict(mode=mode, results=len([v for v in LABELS if v in R]))
    for s, vids in SETS.items():
        res[s] = dict(hit=sum(T[v][0] for v in vids), den=sum(T[v][1] for v in vids), value=NS["ratio"](T, vids))
    res["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[v][0], den=T[v][1], value=(T[v][0] / T[v][1] if T[v][1] else None)) for v in LABELS}
    if mode == "teacher":
        calls = [c for r in R.values() for c in r.get("calls", [])]
        res["calls"] = len(calls); res["failed_calls"] = sum(1 for c in calls if not c.get("ok"))
        res["out_tokens"] = sum(c.get("out_tokens") or 0 for c in calls); res["in_tokens"] = sum(c.get("in_tokens") or 0 for c in calls)
        res["finish_length"] = sum(1 for c in calls if c.get("finish") == "length")
        res["coverage_min"] = min((r.get("coverage", 0) for r in R.values()), default=0)
        res["stage0_pass"] = res["team16"]["value"] >= 0.550 + 0.05
    else:
        times = {v: R[v]["timing"]["total_s"] for v in R}
        comp = {v: bool(R[v].get("complete")) for v in R}
        res["complete"] = sum(comp.values()); res["not_complete"] = [v for v in LABELS if not comp.get(v)]
        calls = [c for r in R.values() for c in r.get("calls", [])]
        res["model_calls"] = len(calls); res["failed_calls"] = sum(1 for c in calls if not c.get("ok"))
        res["tokens"] = dict(input=sum((c.get("meta") or {}).get("in_tokens") or 0 for c in calls), output=sum((c.get("meta") or {}).get("out_tokens") or 0 for c in calls))
        tv = list(times.values())
        res["time_s"] = dict(median=st.median(tv) if tv else None, max=max(tv) if tv else None, over_120=[v for v, t in times.items() if t > 120])
        for s, vids in SETS.items():
            hs = sum(human_steps(v) for v in vids); ps = sum(len(R.get(v, {}).get("recipe") or []) for v in vids)
            res[s].update(steps=ps, human_steps=round(hs, 2), steps_ratio=ps / hs if hs else None)
        for v in LABELS:
            res["per_video"][v].update(time_s=times.get(v), complete=comp.get(v, False), steps=len(R.get(v, {}).get("recipe") or []))
        if len(sys.argv) > 4:
            Rb, Nb = names_of(sys.argv[4], man, "readings")
            Tb = NS["tally"](Nb)
            tb = {v: Rb[v]["timing"]["total_s"] for v in Rb}
            res["b47"] = dict(team16=NS["ratio"](Tb, SETS["team16"]), ek7=NS["ratio"](Tb, SETS["ek7"]), time_median=st.median(tb.values()))
            for s, vids in SETS.items():
                res[s]["minus_b47"] = dict(diff=res[s]["value"] - res["b47"][s], ci95=NS["boot"](T, Tb, vids))
            res["criteria"] = dict(all_complete=res["complete"] == 23, team16_ge_0_600=res["team16"]["value"] >= 0.600,
                                   time_median_not_above_b47=res["time_s"]["median"] <= res["b47"]["time_median"])
            res["criteria"]["all"] = all(res["criteria"].values())
    print(json.dumps(res, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
