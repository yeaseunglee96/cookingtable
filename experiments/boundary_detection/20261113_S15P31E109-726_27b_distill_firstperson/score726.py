"""마디 4-19 채점. 4-7 score.py(그 안의 1-카 채점 함수 tally·ratio·boot, per_second)를 불러 그대로 쓴다. 4-15 score716.py와 같은 값을 낸다.

python score726.py <학습한 27B의 seq 결과 폴더(23개 json)> [<포드 기록 json>]
비교(다시 재지 않음): 4-15 학습한 27B(716 폴더 runs/20261112_run1/out_b/seq), 4-7 27B(b/seq), 지금 방식 Sonnet(c). → 이 폴더 score.json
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


def ld(d):
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in pathlib.Path(d).glob("*.json")}


def names(R):
    return {v: S.per_second((R.get(v) or {}).get("readings") or [], MAN[v]["seconds"]) for v in LABELS}


def main():
    new = ld(sys.argv[1]); pod = json.loads(pathlib.Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else {}
    R = dict(new=new, r415=ld(P716 / "runs/20261112_run1/out_b/seq"), b47=ld(RUN1 / "b/seq"), c=ld(RUN1 / "c"))
    T = {k: NS["tally"](names(v)) for k, v in R.items()}
    res = dict(definition="PREREG.md 4·5절", pod=pod)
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
        x["per_video"] = {v: dict(set=LABELS[v]["set"], value=T[k][v][0] / T[k][v][1] if T[k][v][1] else None, time_s=times.get(v),
                                  complete=bool((Rk.get(v) or {}).get("complete")), steps=len((Rk.get(v) or {}).get("recipe") or [])) for v in LABELS}
        res[k] = x
    for ref in ("r415", "b47", "c"):
        res[f"new_minus_{ref}"] = {s: dict(diff=res["new"][s]["value"] - res[ref][s]["value"], ci95=NS["boot"](T["new"], T[ref], vids)) for s, vids in SETS.items()}
    res["criteria"] = dict(c1_all_complete=res["new"]["complete"] == 23,
                           c2_ek7_ge_0_661=res["new"]["ek7"]["value"] >= 0.661,
                           c3_team16_ge_0_721=res["new"]["team16"]["value"] >= 0.721)
    res["criteria"]["all"] = all(res["criteria"].values())
    if pod.get("cost_per_hr") and res["new"]["time_s"]["median"]:
        res["usd_per_video_seq_median"] = pod["cost_per_hr"] * res["new"]["time_s"]["median"] / 3600
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for k in R:
        print(k, "완주", res[k]["complete"], "16편", round(res[k]["team16"]["value"], 4), "7편", round(res[k]["ek7"]["value"], 4), "시간", res[k]["time_s"])
    for ref in ("r415", "c"):
        print("new-" + ref, res[f"new_minus_{ref}"])
    print(res["criteria"])


if __name__ == "__main__":
    main()
