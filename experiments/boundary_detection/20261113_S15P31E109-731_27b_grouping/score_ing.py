"""마디 4-22 재료 채점: 마디 4-15 score716.py를 그대로 복사하고 결과 파일 이름만 score_ing.json으로 바꿈(4-15 파일을 덮지 않게). 정의는 4-15 PREREG.md 4·5절. 4-7 score.py(그 안의 1-카 채점 함수)를 불러 그대로 쓴다.

python score716.py <학습한 27B의 seq 결과 폴더(23개 json)> [<포드 기록 json>]
비교: 4-7 27B(master runs/20261112_run1/b/seq/), 지금 방식 Sonnet(runs/20261112_run1/c/). → 이 폴더 score_ing.json
"""
import json, pathlib, statistics as st, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701))
import score as S  # noqa: E402

RUN1 = P701 / "runs/20261112_run1"
MAN = json.loads((RUN1 / "input_manifest.json").read_text(encoding="utf-8"))["videos"]
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
B47_MEDIAN_S = 116.9


def ld(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json")}


def names(R):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}


def main():
    new = ld(sys.argv[1]); pod = json.loads(pathlib.Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else {}
    R = dict(new=new, b47=ld(RUN1 / "b/seq"), c=ld(RUN1 / "c"))
    T = {k: NS["tally"](names(v)) for k, v in R.items()}
    res = dict(definition="PREREG.md 4·5절", pod=pod)
    for k, Rk in R.items():
        times = {v: Rk[v]["timing"]["total_s"] for v in Rk}; tv = list(times.values())
        calls = [c for r in Rk.values() for c in r.get("calls", [])]
        x = dict(results=len(Rk), complete=sum(1 for r in Rk.values() if r.get("complete")),
                 not_complete=[v for v in LABELS if not (Rk.get(v) or {}).get("complete")],
                 failed_calls=sum(1 for c in calls if not c.get("ok")),
                 time_s=dict(median=st.median(tv) if tv else None, max=max(tv) if tv else None, over_120=sum(1 for t in tv if t > 120)),
                 out_tokens_read_median=st.median([(c.get("meta") or {}).get("out_tokens") or 0 for c in calls if c["stage"] == "read"]) if calls else None)
        for s, vids in SETS.items():
            hs = sum(S.human_steps(v) for v in vids); ps = sum(len((Rk.get(v) or {}).get("recipe") or []) for v in vids)
            x[s] = dict(hit=sum(T[k][v][0] for v in vids), den=sum(T[k][v][1] for v in vids), value=NS["ratio"](T[k], vids), steps_ratio=ps / hs)
        x["per_video"] = {v: dict(set=LABELS[v]["set"], hit=T[k][v][0], den=T[k][v][1], value=T[k][v][0] / T[k][v][1] if T[k][v][1] else None,
                                  time_s=times.get(v), complete=bool((Rk.get(v) or {}).get("complete")), steps=len((Rk.get(v) or {}).get("recipe") or []))
                          for v in LABELS}
        res[k] = x
    for ref in ("b47", "c"):
        res[f"new_minus_{ref}"] = {s: dict(diff=res["new"][s]["value"] - res[ref][s]["value"], ci95=NS["boot"](T["new"], T[ref], vids)) for s, vids in SETS.items()}
    v16 = res["new"]["team16"]["value"]
    res["criteria"] = dict(c1_all_complete=res["new"]["complete"] == 23,
                           c2_team16_ge_b47_plus_0_05=v16 - res["b47"]["team16"]["value"] >= 0.05,
                           c3_median_time_le_b47=(res["new"]["results"] == 23 and res["new"]["time_s"]["median"] <= B47_MEDIAN_S),
                           at_current_level_0_661=v16 >= 0.661)
    res["criteria"]["all"] = all(res["criteria"][k] for k in ("c1_all_complete", "c2_team16_ge_b47_plus_0_05", "c3_median_time_le_b47"))
    if pod.get("cost_per_hr") and res["new"]["time_s"]["median"]:
        res["usd_per_video_seq_median"] = pod["cost_per_hr"] * res["new"]["time_s"]["median"] / 3600
    ex = {}
    for v in S.EXAMPLES:
        ex[v] = {k: dict(state=(Rk.get(v) or {}).get("state"), recipe=[(s.get("start"), s.get("end"), s.get("step")) for s in ((Rk.get(v) or {}).get("recipe") or []) if isinstance(s, dict)],
                         ko=(Rk.get(v) or {}).get("ko"), first_rows=[(r.get("t"), r.get("verb"), r.get("object")) for r in ((Rk.get(v) or {}).get("readings") or [])[:12]])
                 for k, Rk in R.items()}
        ex[v]["human"] = {w: [(r["start_s"], r["end_s"], r["label"]) for r in rs] for w, rs in LABELS[v]["labels"].items()}
    res["examples"] = ex
    (ME / "score_ing.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k in R:
        print(k, "완주", res[k]["complete"], "16편", round(res[k]["team16"]["value"], 4), "7편", round(res[k]["ek7"]["value"], 4), "시간", res[k]["time_s"])
    print("new-b47", res["new_minus_b47"]); print("new-c", res["new_minus_c"]); print(res["criteria"])


if __name__ == "__main__":
    main()
