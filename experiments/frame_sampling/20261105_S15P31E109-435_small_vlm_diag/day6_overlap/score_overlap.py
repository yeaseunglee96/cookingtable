"""겹쳐 읽기 채점 (S15P31E109-483, preregistration.md의 경계 규칙 그대로). 모델 호출 없음.

  python day6_overlap/score_overlap.py --runs day6_overlap/runs/pod
"""
import argparse, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import fine as F  # noqa: E402
L = F.L


def good(x):
    return x is not None and x.get("visibility") != "failed" and (x.get("verb") or x.get("object"))


def pair_votes(parts, i):
    """쌍 (fi, fi+1)을 담은 창들의 판정 [(다름 여부, 창 안 위치)]."""
    votes = []
    for p in parts:
        off, rows = p["offset"], {int(r["t"]): r for r in p["rows"]}
        ts = p["ts"]
        if off <= i and i + 1 <= off + len(ts) - 1:
            a, b = rows.get(ts[i - off]), rows.get(ts[i + 1 - off])
            if good(a) and good(b):
                votes.append((F.key(a) != F.key(b), i - off))
    return votes


def pick_codex(parts, i):
    """O_codex: 쌍을 담은 창 중 가장자리까지 최소 거리가 가장 큰 창(동점이면 앞 창) 하나의 판정."""
    best = None
    for p in sorted(parts, key=lambda p: p["offset"]):
        off, ts = p["offset"], p["ts"]
        if off <= i and i + 1 <= off + len(ts) - 1:
            pos = i - off
            dist = min(pos, len(ts) - 1 - (pos + 1))
            if best is None or dist > best[0]:
                best = (dist, p)
    if best is None:
        return None
    p = best[1]; rows = {int(r["t"]): r for r in p["rows"]}
    a, b = rows.get(p["ts"][i - p["offset"]]), rows.get(p["ts"][i + 1 - p["offset"]])
    if not (good(a) and good(b)):
        return None
    return F.key(a) != F.key(b)


def decide(arm, parts, i):
    if arm == "O_codex":
        return pick_codex(parts, i)
    if arm in ("A", "C", "C_noseam"):
        if arm == "C_noseam" and i == 3:
            return "skip"
        # 한 창 또는 서로 다른 창의 라벨을 그대로 비교(C의 이음매 포함)
        rows = {}
        for p in parts:
            for r in p["rows"]:
                rows[int(r["t"])] = r
        return rows
    votes = pair_votes(parts, i)
    if not votes:
        return None
    yes = sum(v for v, _ in votes); no = len(votes) - yes
    if yes != no:
        return yes > no
    central = [v for v, pos in votes if pos == 1]
    return central[0] if central else False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    S = json.loads((HERE / "sample48.json").read_text(encoding="utf-8"))["windows"]
    R = pathlib.Path(a.runs)
    raw = {arm: [json.loads(l) for l in (R / f"{arm}.jsonl").read_text(encoding="utf-8").splitlines()] for arm in ("A", "C", "O") if (R / f"{arm}.jsonl").exists()}
    if "C" in raw:
        raw["C_noseam"] = raw["C"]
    if "O" in raw:
        raw["O_codex"] = raw["O"]
    out = {}
    for arm, recs in raw.items():
        byw = {}
        for r in recs:
            byw.setdefault(r["win"], []).append(r)
        for stratum in ("new_short", "dev10_unused", "all"):
            tp = k = nr = und = 0; empty = nframes = 0; fixed = {True: [0, 0], False: [0, 0]}; per = {}
            for wi, w in enumerate(S):
                if stratum != "all" and w["stratum"] != stratum:
                    continue
                s = w["start"]; parts = byw.get(wi, [])
                allrows = {}
                for p in parts:
                    for r in p["rows"]:
                        allrows.setdefault(int(r["t"]), r)
                fr = [allrows.get(t) for t in range(s, s + 24, 3)]
                nframes += 8; empty += sum(not good(x) for x in fr)
                pred = []
                for i in range(7):
                    d = decide(arm, parts, i)
                    if d == "skip":
                        continue
                    if isinstance(d, dict):
                        x, y = d.get(s + 3 * i), d.get(s + 3 * (i + 1))
                        if not (good(x) and good(y)):
                            und += 1; continue
                        d = F.key(x) != F.key(y)
                    if d is None:
                        und += 1; continue
                    if d:
                        pred.append(s + 3 * (i + 1) - 0.5)
                ref = [b for b in refs[w["clip"]]["by_d"]["8"] if s < b < s + 24]
                m = L.match(pred, ref, 2.0); tp += m; k += len(pred); nr += len(ref)
                keys = {F.key(x) for x in fr if good(x)}
                fx = fixed[w["ref_change"]]; fx[1] += 1; fx[0] += (len(keys) == 1)
                pc = per.setdefault(w["clip"], [0, 0, 0]); pc[0] += m; pc[1] += len(pred); pc[2] += len(ref)
            P, Rc, F1 = F.prf(tp, k, nr)
            out[f"{arm}|{stratum}"] = dict(precision=P, recall=Rc, f1=F1, pred=k, ref=nr, missed=nr - tp, over=k - tp, undecided=und,
                                           empty_or_failed=round(empty / nframes, 4) if nframes else None,
                                           fixed_change=round(fixed[True][0] / fixed[True][1], 3) if fixed[True][1] else None,
                                           fixed_nochange=round(fixed[False][0] / fixed[False][1], 3) if fixed[False][1] else None,
                                           per_clip_f1={c: F.prf(*v)[2] for c, v in per.items()})
    conflicts = 0
    if "O" in raw:
        byw = {}
        for r in raw["O"]:
            byw.setdefault(r["win"], []).append(r)
        for wi in range(len(S)):
            for i in range(7):
                vs = {v for v, _ in pair_votes(byw.get(wi, []), i)}
                conflicts += len(vs) > 1
    out["O_conflict_pairs"] = conflicts
    verdict = {}
    for st in ("new_short", "dev10_unused", "all"):
        A, O = out.get(f"A|{st}"), out.get(f"O|{st}")
        if A and O:
            verdict[st] = dict(f1_gain=round(O["f1"] - A["f1"], 4), p_drop=round(A["precision"] - O["precision"], 4),
                               recall_up=O["recall"] > A["recall"], missed_down=O["missed"] < A["missed"],
                               empty_up=round(O["empty_or_failed"] - A["empty_or_failed"], 4))
            v = verdict[st]
            v["pass"] = v["f1_gain"] >= 0.03 and v["p_drop"] <= 0.02 and v["recall_up"] and v["missed_down"] and v["empty_up"] <= 0.01
    out["verdict_O_vs_A"] = verdict
    (R / "score.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("| 방식 | 묶음 | 예측·참조 | precision | recall | F1 ±2초 | 누락 | 과분할 | 판단 불가 | 실패·빈 프레임 | 고정률(변화 있음/없음) |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for key, o in out.items():
        if key.startswith("verdict") or key == "O_conflict_pairs":
            continue
        arm, st = key.split("|")
        print(f"| {arm} | {st} | {o['pred']}·{o['ref']} | {o['precision']} | {o['recall']} | {o['f1']} | {o['missed']} | {o['over']} | {o['undecided']} | {o['empty_or_failed']} | {o['fixed_change']}/{o['fixed_nochange']} |")
    print("O 충돌 쌍:", conflicts)
    print("판정(O 대 A):", json.dumps(verdict, ensure_ascii=False))


if __name__ == "__main__":
    main()
