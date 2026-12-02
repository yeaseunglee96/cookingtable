"""T1 반복·T3 연속 출력 채점 (S15P31E109-494, preregistration.md). 모델 호출 없음.

  python day8_gates/score_gates.py --runs day8_gates/runs/pod
"""
import argparse, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day6_overlap"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import score_overlap as S6  # noqa: E402
import score_id as S7  # noqa: E402
import fine as F  # noqa: E402
L = F.L


def load(p):
    return [json.loads(l) for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def frame_agree(r1, r2):
    a = {(r["win"], int(x["t"]), r.get("part", 0)): F.key(x) for r in r1 for x in r["rows"]}
    b = {(r["win"], int(x["t"]), r.get("part", 0)): F.key(x) for r in r2 for x in r["rows"]}
    ks = set(a) & set(b)
    return round(sum(a[k] == b[k] for k in ks) / len(ks), 4)


def text_identical(r1, r2):
    return round(sum(x["text"] == y["text"] for x, y in zip(r1, r2)) / len(r1), 4)


def cont_bounds(recs, n, arm):
    """연속 출력 경계. 반환: (경계 목록, 이음매 경계, 판단 불가 쌍, 실패·빈 프레임 수, 프레임 수)"""
    ts = list(range(0, n, 3))
    parts = [dict(offset=r["offset"], ts=r["ts"], rows=r["rows"]) for r in recs]
    allrows = {}
    for p in parts:
        for x in p["rows"]:
            allrows.setdefault(int(x["t"]), x)
    empty = sum(not S6.good(allrows.get(t)) for t in ts)
    pred, seam, und = [], [], 0
    for i in range(len(ts) - 1):
        if arm == "A":
            x, y = allrows.get(ts[i]), allrows.get(ts[i + 1])
            if not (S6.good(x) and S6.good(y)):
                und += 1; continue
            d = F.key(x) != F.key(y); is_seam = (i + 1) % 8 == 0
        else:
            d = S6.pick_codex(parts, i) if arm == "O_codex" else S6.decide("O", parts, i)
            is_seam = False
            if d is None:
                und += 1; continue
        if d:
            b = ts[i + 1] - 0.5
            pred.append(b)
            if is_seam:
                seam.append(b)
    return pred, seam, und, empty, len(ts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    R = pathlib.Path(a.runs)
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    out = {"t1": {}, "t3": {}}
    # T1
    S = json.loads((HERE.parent / "day6_overlap/sample48.json").read_text(encoding="utf-8"))["windows"]
    for arm, arms in (("A", ["A"]), ("O", ["O", "O_codex"])):
        reps = {r: load(R / f"t1_{arm}_{r}.jsonl") for r in ("r1", "r2", "r3", "r4") if (R / f"t1_{arm}_{r}.jsonl").exists()}
        for sub in arms:
            sc = {r: S7.fin(S7.score_arm(v, S, refs, sub, lambda w: True)) for r, v in reps.items()}
            f1s = [s["f1"] for s in sc.values()]
            ps = [s["precision"] for s in sc.values()]
            out["t1"][sub] = dict(per_rep=sc, f1_min=min(f1s), f1_max=max(f1s), f1_range=round(max(f1s) - min(f1s), 4),
                                 p_range=round(max(ps) - min(ps), 4))
        if "r1" in reps:
            out["t1"][arm]["text_identical_r1_r2"] = text_identical(reps["r1"], reps["r2"]) if "r2" in reps else None
            out["t1"][arm]["frame_agree"] = {f"r1_{r}": frame_agree(reps["r1"], reps[r]) for r in ("r2", "r3", "r4") if r in reps}
    # T1 짝 차이: 반복마다 O − A
    if "A" in out["t1"] and "O" in out["t1"]:
        d = {r: round(out["t1"]["O"]["per_rep"][r]["f1"] - out["t1"]["A"]["per_rep"][r]["f1"], 4) for r in out["t1"]["A"]["per_rep"] if r in out["t1"]["O"]["per_rep"]}
        dp = {r: round(out["t1"]["A"]["per_rep"][r]["precision"] - out["t1"]["O"]["per_rep"][r]["precision"], 4) for r in d}
        out["t1"]["paired_O_minus_A_f1"] = d; out["t1"]["paired_A_minus_O_precision"] = dp
    # T3
    lock = json.loads((HERE / "t4/split_lock.json").read_text(encoding="utf-8"))
    man = json.loads((HERE / "frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
    summ = json.loads((R / "summary.json").read_text(encoding="utf-8"))["runs"] if (R / "summary.json").exists() else {}
    for arm_file, arms in (("A", ["A"]), ("O", ["O", "O_codex"])):
        f = R / f"t3_{arm_file}_cont.jsonl"
        if not f.exists():
            continue
        recs = load(f)
        by = {}
        for r in recs:
            by.setdefault(r["clip"], []).append(r)
        for arm in arms:
            tp = k = nr = und = emp = nf = 0; stp = sk = 0; per = {}
            for v in list(man):
                n = man[v]["seconds"]
                pred, seam, u, e, m = cont_bounds(by.get(v, []), n, arm)
                ref = refs[v]["by_d"]["8"]
                mt = L.match(pred, ref, 2.0); tp += mt; k += len(pred); nr += len(ref); und += u; emp += e; nf += m
                if seam:
                    stp += L.match(seam, ref, 2.0); sk += len(seam)
                per[v] = F.prf(mt, len(pred), len(ref))[2]
            P, Rc, F1 = F.prf(tp, k, nr)
            out["t3"][arm] = dict(precision=P, recall=Rc, f1=F1, pred=k, ref=nr, missed=nr - tp, over=k - tp, undecided=und,
                                 empty_or_failed=round(emp / nf, 4), seam_pred=sk, seam_precision=round(stp / sk, 4) if sk else None,
                                 per_min=round(k / (sum(man[v]["seconds"] for v in list(man)) / 60), 2), per_clip_f1=per,
                                 run=summ.get(f"t3_{arm_file}_cont"))
    (R / "score_gates.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    show = {"t1": {k: ({kk: vv for kk, vv in v.items() if kk != "per_rep"} if isinstance(v, dict) and "per_rep" in v else v) for k, v in out["t1"].items()},
            "t3": {k: {kk: vv for kk, vv in v.items() if kk != "per_clip_f1"} for k, v in out["t3"].items()}}
    print(json.dumps(show, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
