"""마디 4-20 채점 (ㄱ) 사람 라벨 23편. 정의는 PREREG.md 4·5절. 4-15 score716.py와 같은 계산(4-7 score.py, from_697 holdout.py 함수)을 쓰고
비교 대상에 4-15 모델의 답을 더한다. (ㄴ)은 agree.py가 낸 json을 읽어 기준 ③과 "더 모을 값어치"를 계산한다.
python score727.py <full seq 폴더> <half seq 폴더> <agree.json> [<pods.json>]
→ 이 폴더 score.json
"""
import json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
P716 = ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill"
sys.path.insert(0, str(P701))
import score as S  # noqa: E402

RUN1 = P701 / "runs/20261112_run1"
MAN = json.loads((RUN1 / "input_manifest.json").read_text(encoding="utf-8"))["videos"]
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
SETS = dict(SETS, team15_no_kimchi2=[v for v in SETS["team16"] if v != "sha256-a4662d08597e"])


def ld(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json")} if d and pathlib.Path(d).exists() else {}


def names(R):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}


def main():
    full, half, agp = sys.argv[1], sys.argv[2], sys.argv[3]
    pods = json.loads(pathlib.Path(sys.argv[4]).read_text(encoding="utf-8")) if len(sys.argv) > 4 else {}
    R = dict(full=ld(full), half=ld(half), m415=ld(P716 / "runs/20261112_run1/out_b/seq"), b47=ld(RUN1 / "b/seq"), c=ld(RUN1 / "c"))
    T = {k: NS["tally"](names(v)) for k, v in R.items()}
    res = dict(definition="PREREG.md 4·5절", pods=pods)
    for k, Rk in R.items():
        times = {v: Rk[v]["timing"]["total_s"] for v in Rk}; tv = list(times.values())
        calls = [c for r in Rk.values() for c in r.get("calls", [])]
        x = dict(results=len(Rk), complete=sum(1 for r in Rk.values() if r.get("complete")),
                 not_complete=[v for v in LABELS if not (Rk.get(v) or {}).get("complete")], failed_calls=sum(1 for c in calls if not c.get("ok")),
                 time_s=dict(median=st.median(tv) if tv else None, max=max(tv) if tv else None, over_120=sum(1 for t in tv if t > 120)),
                 out_tokens_read_median=st.median([(c.get("meta") or {}).get("out_tokens") or 0 for c in calls if c["stage"] == "read"]) if calls else None)
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len((Rk.get(v) or {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[k][v][0] for v in vids), den=sum(T[k][v][1] for v in vids), value=NS["ratio"](T[k], vids), steps_ratio=ps / hs)
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[k][v][0], den=T[k][v][1], value=T[k][v][0] / T[k][v][1] if T[k][v][1] else None,
                                  time_s=times.get(v), complete=bool((Rk.get(v) or {}).get("complete"))) for v in LABELS}
        res[k] = x
    for a in ("full", "half"):
        for ref in ("m415", "b47", "c"):
            res[f"{a}_minus_{ref}"] = {s: dict(diff=res[a][s]["value"] - res[ref][s]["value"], ci95=NS["boot"](T[a], T[ref], vids)) for s, vids in SETS.items()}
    ag = json.loads(pathlib.Path(agp).read_text(encoding="utf-8"))
    mv = {k: v["value"] for k, v in ag["models"].items()}
    res["locked"] = dict(values=mv, diffs=ag["diffs"], clips=ag["clips"])
    c3 = (mv.get("full") is not None and mv.get("m415") is not None and mv["full"] - mv["m415"] >= 0.03)
    res["criteria"] = dict(c1_all_complete=res["full"]["complete"] == 23, c2_team16_ge_0_741=res["full"]["team16"]["value"] >= 0.741,
                           c3_locked_full_minus_415_ge_0_03=c3)
    res["criteria"]["all"] = all(res["criteria"].values())
    if mv.get("full") is not None and mv.get("half") is not None:
        g = mv["full"] - mv["half"]
        res["more_data"] = dict(full_minus_half=g, ci95=ag["diffs"].get("full_minus_half", {}).get("ci95"),
                                verdict="아직 더 모을 값어치가 있다" if g >= 0.02 else "이 종류의 영상은 이만하면 됐다")
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k in R:
        print(k, "완주", res[k]["complete"], "16편", round(res[k]["team16"]["value"], 4), "15편", round(res[k]["team15_no_kimchi2"]["value"], 4),
              "7편", round(res[k]["ek7"]["value"], 4), "시간", res[k]["time_s"])
    print("locked", mv); print(res["criteria"]); print(res.get("more_data"))


if __name__ == "__main__":
    main()
