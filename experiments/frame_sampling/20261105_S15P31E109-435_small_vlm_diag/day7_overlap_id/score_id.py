"""번호 규칙을 고친 겹쳐 읽기 채점 (S15P31E109-483). 경계 규칙은 day6 score_overlap.py를 그대로 가져다 쓴다. 모델 호출 없음.

  python day7_overlap_id/score_id.py --runs day7_overlap_id/runs/pod
"""
import argparse, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day6_overlap"))
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import score_overlap as S6  # noqa: E402
import fine as F  # noqa: E402
L = F.L
SAMPLES = {"new25": HERE / "sample_new.json", "repl48": HERE.parent / "day6_overlap/sample48.json"}


def score_arm(recs, S, refs, arm, keep):
    byw = {}
    for r in recs:
        byw.setdefault(r["win"], []).append(r)
    c = dict(tp=0, pred=0, ref=0, undecided=0, empty=0, nframes=0)
    for wi, w in enumerate(S):
        if not keep(w):
            continue
        s = w["start"]; parts = byw.get(wi, [])
        allrows = {}
        for p in parts:
            for r in p["rows"]:
                allrows.setdefault(int(r["t"]), r)
        fr = [allrows.get(t) for t in range(s, s + 24, 3)]
        c["nframes"] += 8; c["empty"] += sum(not S6.good(x) for x in fr)
        pred = []
        for i in range(7):
            d = S6.decide(arm, parts, i)
            if d == "skip":
                continue
            if isinstance(d, dict):
                x, y = d.get(s + 3 * i), d.get(s + 3 * (i + 1))
                if not (S6.good(x) and S6.good(y)):
                    c["undecided"] += 1; continue
                d = F.key(x) != F.key(y)
            if d is None:
                c["undecided"] += 1; continue
            if d:
                pred.append(s + 3 * (i + 1) - 0.5)
        ref = [b for b in refs[w["clip"]]["by_d"]["8"] if s < b < s + 24]
        m = L.match(pred, ref, 2.0); c["tp"] += m; c["pred"] += len(pred); c["ref"] += len(ref)
    return c


def fin(c):
    P, R, F1 = F.prf(c["tp"], c["pred"], c["ref"])
    return dict(precision=P, recall=R, f1=F1, pred=c["pred"], ref=c["ref"], missed=c["ref"] - c["tp"], over=c["pred"] - c["tp"],
                undecided=c["undecided"], empty_or_failed=round(c["empty"] / c["nframes"], 4) if c["nframes"] else None)


def verdict(A, O):
    v = dict(f1_gain=round(O["f1"] - A["f1"], 4), p_drop=round(A["precision"] - O["precision"], 4), recall_up=O["recall"] > A["recall"],
             missed_down=O["missed"] < A["missed"], empty_up=round(O["empty_or_failed"] - A["empty_or_failed"], 4))
    v["pass"] = v["f1_gain"] >= 0.03 and v["p_drop"] <= 0.02 and v["recall_up"] and v["missed_down"] and v["empty_up"] <= 0.01
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    R = pathlib.Path(a.runs)
    cnt = {}
    for sname, sp in SAMPLES.items():
        S = json.loads(sp.read_text(encoding="utf-8"))["windows"]
        sts = sorted({w["stratum"] for w in S})
        strata = sts + (["all"] if len(sts) > 1 else [])
        for arm_file, arms in (("A", ["A"]), ("C", ["C", "C_noseam"]), ("O", ["O", "O_codex"])):
            f = R / f"{sname}_{arm_file}.jsonl"
            if not f.exists():
                continue
            recs = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()]
            for arm in arms:
                for st in strata:
                    cnt[(sname, arm, st)] = score_arm(recs, S, refs, arm, lambda w, st=st: st == "all" or w["stratum"] == st)
    out = {f"{s}|{a_}|{st}": fin(c) for (s, a_, st), c in cnt.items()}
    for arm in ("A", "C", "C_noseam", "O", "O_codex"):  # 두 표본 합침(보조): 개수를 더해 다시 계산
        cs = [cnt.get(("new25", arm, "new25")), cnt.get(("repl48", arm, "all"))]
        if all(cs):
            out[f"pooled73|{arm}|all"] = fin({k: cs[0][k] + cs[1][k] for k in cs[0]})
    ver = {}
    for key in ("new25|{}|new25", "repl48|{}|all", "repl48|{}|new_short", "repl48|{}|dev10_unused", "pooled73|{}|all"):
        A, O = out.get(key.format("A")), out.get(key.format("O"))
        if A and O:
            ver[key.format("O_vs_A")] = verdict(A, O)
    out["verdict"] = ver
    (R / "score.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("| 표본 | 방식 | 묶음 | 예측·참조 | precision | recall | F1 ±2초 | 누락 | 과분할 | 판단 불가 | 실패·빈 프레임 |")
    print("|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for key, o in out.items():
        if key == "verdict":
            continue
        s, arm, st = key.split("|")
        print(f"| {s} | {arm} | {st} | {o['pred']}·{o['ref']} | {o['precision']} | {o['recall']} | {o['f1']} | {o['missed']} | {o['over']} | {o['undecided']} | {o['empty_or_failed']} |")
    print(json.dumps(ver, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
