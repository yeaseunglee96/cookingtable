"""LoRA 채점·선택·판정 (S15P31E109-494, preregistration.md). 모델 호출 없음.

1. dev: base와 바퀴별 체크포인트를 연속 A 규칙(day8 score_gates.cont_bounds)으로 채점한다.
2. 선택: dev F1이 가장 높은 체크포인트(동점이면 앞 바퀴). final은 이 선택이 끝난 뒤, 선택된 체크포인트와 base만 채점한다.
3. 판정(채택 후보, dev와 final 각각): F1 +0.05 이상, precision 하락 0.02 이내, 실패·빈 프레임 증가 없음(+0.001 이내).

  python day9_lora/score_lora.py --eval day9_lora/runs/pod/eval
"""
import argparse, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day8_gates"))
sys.path.insert(0, str(HERE.parent / "day6_overlap"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import score_gates as G  # noqa: E402
import fine as F  # noqa: E402
L = F.L


def score(path, man, refs):
    recs = G.load(path); by = {}
    for r in recs:
        by.setdefault(r["clip"], []).append(r)
    tp = k = nr = und = emp = nf = 0; per = {}; nonev = 0
    for v in man:
        pred, _, u, e, m = G.cont_bounds(by.get(v, []), man[v]["seconds"], "A")
        ref = refs[v]["by_d"]["8"]; mt = L.match(pred, ref, 2.0)
        tp += mt; k += len(pred); nr += len(ref); und += u; emp += e; nf += m; per[v] = F.prf(mt, len(pred), len(ref))[2]
    rows = [x for r in recs for x in r["rows"]]
    states = sum(bool(str(x.get("state", "")).strip()) for x in rows)
    P, R, F1 = F.prf(tp, k, nr)
    return dict(precision=P, recall=R, f1=F1, pred=k, ref=nr, missed=nr - tp, over=k - tp, undecided=und, empty_or_failed=round(emp / nf, 4),
                per_min=round(k / (sum(man[v]["seconds"] for v in man) / 60), 2), state_filled=round(states / max(len(rows), 1), 4),
                failed_calls=sum(not r["ok"] for r in recs), calls=len(recs), per_clip_f1=per)


def verdict(b, c):
    v = dict(f1_gain=round(c["f1"] - b["f1"], 4), p_drop=round(b["precision"] - c["precision"], 4), empty_up=round(c["empty_or_failed"] - b["empty_or_failed"], 4))
    v["pass"] = v["f1_gain"] >= 0.05 and v["p_drop"] <= 0.02 and v["empty_up"] <= 0.001
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", required=True)
    a = ap.parse_args()
    E = pathlib.Path(a.eval)
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    dev = json.loads((HERE.parent / "day8_gates/frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
    fin = json.loads((HERE / "frames_manifest_final.json").read_text(encoding="utf-8"))["clips"]
    out = {"dev": {}}
    for p in sorted(E.glob("dev_*.jsonl")):
        out["dev"][p.stem[4:]] = score(p, dev, refs)
    cks = sorted(k for k in out["dev"] if k != "base")
    best = max(cks, key=lambda k: (out["dev"][k]["f1"], -cks.index(k)))
    out["selected"] = best
    out["final"] = {k: score(E / f"final_{k}.jsonl", fin, refs) for k in ("base", best)}
    out["verdict"] = {"dev": verdict(out["dev"]["base"], out["dev"][best]), "final": verdict(out["final"]["base"], out["final"][best])}
    (E / "score_lora.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    strip = lambda d: {k: {kk: vv for kk, vv in v.items() if kk != "per_clip_f1"} for k, v in d.items()}
    print(json.dumps(dict(dev=strip(out["dev"]), selected=best, final=strip(out["final"]), verdict=out["verdict"]), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
