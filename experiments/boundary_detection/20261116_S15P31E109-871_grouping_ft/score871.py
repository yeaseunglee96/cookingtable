"""871 채점: PREREG.md의 교체 기준을 판정한다. 모델 호출 없음.

묶기 지표는 856 compare.py와 같은 방법으로 고정 커밋의 759 grouping_score.py·563 judge_steps.py 계산 함수만 꺼내 쓴다.
판독 지표는 793 score793.py와 같은 계산(4-7 score.py의 per_second·tally·ratio·boot)이다.

python score871.py <run 폴더>   (run 폴더/out/{new_fixed, prod_fixed, new_full/seq})  → <run 폴더>/score.json
"""
import ast, json, pathlib, random, re, statistics as st, subprocess, sys, types

ME = pathlib.Path(__file__).resolve().parent
REPO = ME.parents[2]
SCORE_COMMIT = "3e870a66097a320619f69ab8cf8c62aa29e7048c"   # 856과 같음
PRED_COMMIT = "c9f0fc5b173624152ef8e84060abaa73ef31ddcc"    # 793 run2 저장 출력(운영 모델 판독·묶기)
BD = "experiments/boundary_detection/"
PRED_DIR = BD + "20261116_S15P31E109-793_a100_lora/runs/20261116_run2/out/"
GROUP_PATH = BD + "20261113_S15P31E109-759_27b_interval_1s/grouping_score.py"
JUDGE_PATH = BD + "20261112_S15P31E109-563_step_judge/judge_steps.py"
LABEL_PATH = BD + "20261112_S15P31E109-701_apifree_pipeline/from_697/labels.json"
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"


def blob(commit, path):
    return subprocess.run(["git", "-C", str(REPO), "show", commit + ":" + path], capture_output=True, check=True).stdout


def pure(raw, path, functions, assignments, ns):
    tree = ast.parse(raw.decode("utf-8-sig"), filename=path)
    body = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in functions) or
            (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in assignments for tg in n.targets for t in ast.walk(tg)))]
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), ns)


def load_dir(d):
    d = pathlib.Path(d)
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")} if d.is_dir() else {}


def main():
    run = pathlib.Path(sys.argv[1]).resolve(); out = run / "out"
    labels = json.loads(blob(SCORE_COMMIT, LABEL_PATH))["videos"]
    jns = {"__builtins__": __builtins__, "re": re}
    pure(blob(SCORE_COMMIT, JUDGE_PATH), JUDGE_PATH, ["stages", "is_blank"], ["BLANK", "strip"], jns)
    g = {"__builtins__": __builtins__, "st": st, "random": random, "LABELS": labels, "J": types.SimpleNamespace(**jns)}
    pure(blob(SCORE_COMMIT, GROUP_PATH), GROUP_PATH, ["human", "h_bounds", "h_index", "m_steps", "m_bounds", "measure", "summary", "boot", "per_video_steps", "_pv"],
         ["TOL", "MIN_STAGE", "BOOT", "SEED"], g)
    vids = list(labels)
    sets = dict(all23=vids, team16=[v for v in vids if labels[v]["set"] == "team16"], ek7=[v for v in vids if labels[v]["set"] == "ek7"])
    prod_stored = {v: json.loads(blob(PRED_COMMIT, PRED_DIR + "trained_fp8/seq/" + v + ".json")) for v in vids}
    R = dict(prod_stored=prod_stored, prod_fixed=load_dir(out / "prod_fixed"), new_fixed=load_dir(out / "new_fixed"), new_full=load_dir(out / "new_full/seq"))
    n_of = lambda v: int(prod_stored[v]["seconds"])
    H = {v: g["human"](v) for v in vids}
    ok = lambda r: bool(r) and r.get("state") == "ok" and bool(r.get("recipe")) and len(r.get("ko") or []) == len(r["recipe"])
    res = dict(tol_seconds=g["TOL"], min_stage_seconds=g["MIN_STAGE"], bootstrap=g["BOOT"], seed=g["SEED"], models={})
    PV = {}
    for k, Rk in R.items():
        have = [v for v in vids if v in Rk]
        complete = [v for v in have if ok(Rk[v])]
        m = dict(results=len(have), complete=len(complete), not_complete=[v for v in vids if v not in complete])
        if len(complete) == len(vids):
            PV[k] = g["_pv"]({v: g["m_steps"](Rk[v]["recipe"], n_of(v)) for v in vids}, H, n_of)
            m["summary"] = {s: g["summary"](PV[k], vs) for s, vs in sets.items()}
            m["steps"] = {s: sum(len(Rk[v]["recipe"]) for v in vs) for s, vs in sets.items()}
            m["steps_ratio_to_human"] = {s: m["steps"][s] / sum(st.mean(len(r) for r in H[v].values()) for v in vs) for s, vs in sets.items()}
        res["models"][k] = m
    if "prod_fixed" in PV:
        base = "prod_fixed"
        # 같은 Pod 재실행이 저장 출력과 얼마나 같은지(결정성 점검)
        res["rerun_identical_videos"] = sum(1 for v in vids if [(x.get("start"), x.get("end")) for x in R["prod_fixed"][v]["recipe"]] ==
                                            [(x.get("start"), x.get("end")) for x in prod_stored[v]["recipe"]])
    else:
        base = "prod_stored"
    res["baseline"] = base

    def paired(a, b, vs, k):
        both = [v for v in vs if PV[a][v][k] is not None and PV[b][v][k] is not None]
        if not both:
            return None
        d = g["boot"](PV[a], PV[b], vs, k) or {}
        return dict(d, new=st.mean(PV[a][v][k] for v in both), base=st.mean(PV[b][v][k] for v in both), n_videos=len(both))

    cmp = {}
    for a in ["new_fixed", "new_full"]:
        if a in PV:
            b = base if a == "new_fixed" else "prod_stored"
            cmp[a + "_vs_" + b] = {s: {k: paired(a, b, vs, k) for k in ["B", "W"]} for s, vs in sets.items()}
    res["grouping_compare"] = cmp
    # 판독 회귀: 793 score793과 같은 계산(새 모델 자기 판독 23편 vs 운영 모델 저장 판독 23편)
    sys.path.insert(0, str(P701)); import score as S  # noqa: E402
    MAN = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    def blank(Rk):
        rows = [r for v in Rk.values() for r in (v.get("readings") or [])]
        return (sum(1 for r in rows if not str(r.get("object") or "").strip()) / len(rows) if rows else None), len(rows)
    rd = {}
    for k in ["new_full", "prod_stored"]:
        Rk = R[k]
        T = S.NS["tally"]({v: S.per_second((Rk.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in S.LABELS})
        br, nrows = blank(Rk)
        rd[k] = dict(T=T, team16=S.NS["ratio"](T, S.SETS["team16"]), ek7=S.NS["ratio"](T, S.SETS["ek7"]), blank_object_rate=br, reading_rows=nrows,
                     not_complete=[v for v in vids if not (Rk.get(v) or {}).get("complete")])
    res["reading"] = {k: {x: y for x, y in d.items() if x != "T"} for k, d in rd.items()} if R["new_full"] else None
    if R["new_full"]:
        res["reading_diff_ci95"] = {s: S.NS["boot"](rd["new_full"]["T"], rd["prod_stored"]["T"], S.SETS[s]) for s in ["team16", "ek7"]}
    # 교체 기준(PREREG.md 3절)
    c = {}
    nf = res["models"]["new_fixed"]
    c["G0_format_new_fixed_23_complete"] = nf["complete"] == len(vids)
    if c["G0_format_new_fixed_23_complete"] and base in PV:
        t16, a23 = cmp["new_fixed_vs_" + base]["team16"], cmp["new_fixed_vs_" + base]["all23"]
        c["G1_team16_W_gain_ge_0_05"] = t16["W"]["new"] - t16["W"]["base"] >= 0.05
        c["G2_all23_W_not_lower"] = a23["W"]["new"] >= a23["W"]["base"]
        c["G3_team16_B_drop_le_0_03"] = t16["B"]["new"] >= t16["B"]["base"] - 0.03
    else:
        c.update(G1_team16_W_gain_ge_0_05=False, G2_all23_W_not_lower=False, G3_team16_B_drop_le_0_03=False)
    if res["reading"]:
        n, p = rd["new_full"], rd["prod_stored"]
        c["R1_team16_ingredient_drop_le_0_02"] = n["team16"] >= p["team16"] - 0.02
        c["R2_ek7_ingredient_drop_le_0_02"] = n["ek7"] >= p["ek7"] - 0.02
        c["R3_blank_le_10pct"] = n["blank_object_rate"] is not None and n["blank_object_rate"] <= 0.10
        c["R4_failures_le_prod"] = len(n["not_complete"]) <= len(p["not_complete"])
    else:
        c.update(R1_team16_ingredient_drop_le_0_02=False, R2_ek7_ingredient_drop_le_0_02=False, R3_blank_le_10pct=False, R4_failures_le_prod=False)
    c["swap"] = all(c.values())
    res["criteria"] = c
    (run / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(dict(baseline=base, criteria=c, compare=cmp.get("new_fixed_vs_" + base), reading=res["reading"],
                          steps={k: m.get("steps") for k, m in res["models"].items()}), ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
