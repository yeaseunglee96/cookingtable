"""판독 방식 시험 채점 (S15P31E109-483). 모델 호출 없음. 판독을 보기 전에 정한 규칙:

- 표본 24초 [s, s+24) 안의 3초 프레임 8장만 쓴다(D·E도 긴 창 중 이 8장만).
- 예측 경계: 이웃한 두 프레임의 (verb, object) 원형이 다르면 뒤 프레임 초 − 0.5(fine.py 규칙).
  두 프레임 중 하나라도 형식 실패·빈 라벨이면 그 쌍은 "판단 불가"로 세고 경계를 만들지도, 앞 라벨로 덮지도 않는다(Codex 지적 반영).
- 참조: F5 Luna 1초 by_d 8 경계 중 s < b < s+24. ±2초 일대일 매칭(구간마다).
- C의 두 조각 이음매(s+12)에서 생긴 경계는 따로 센다(인공 경계 의심).
- 지표: precision·recall·F1, 누락(참조 − 맞춤), 과분할(예측 − 맞춤), 판단 불가 쌍, 창 고정률(8장 모두 같은 라벨)을 참조 변화 있음/없음으로 나눠, 클립별 F1 차이(대 A).

  python day5_prompt/score.py --runs day5_prompt/runs/pod
"""
import argparse, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
import fine as F  # noqa: E402
L = F.L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    S = json.loads((HERE / "sample48.json").read_text(encoding="utf-8"))["windows"]
    R = pathlib.Path(a.runs)
    out = {}
    for arm in ("A", "B", "C", "D", "E"):
        f = R / f"{arm}.jsonl"
        if not f.exists():
            continue
        rows_by_win = {}
        fails = 0
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            fails += not r["ok"]
            for x in r["rows"]:
                rows_by_win.setdefault(r["win"], {})[int(x["t"])] = x
        tp = k = nr = undecided = seam = 0
        fixed = {True: [0, 0], False: [0, 0]}
        per_clip = {}
        empty = nframes = 0
        for wi, w in enumerate(S):
            s = w["start"]
            fr = [rows_by_win.get(wi, {}).get(t) for t in range(s, s + 24, 3)]
            ok = [x is not None and x.get("visibility") != "failed" and (x.get("verb") or x.get("object")) for x in fr]
            nframes += 8; empty += sum(not o for o in ok)
            pred = []
            for i in range(1, 8):
                if not (ok[i - 1] and ok[i]):
                    undecided += 1; continue
                if F.key(fr[i - 1]) != F.key(fr[i]):
                    pred.append(s + 3 * i - 0.5)
                    seam += (arm == "C" and i == 4)
            ref = [b for b in refs[w["clip"]]["by_d"]["8"] if s < b < s + 24]
            m = L.match(pred, ref, 2.0)
            tp += m; k += len(pred); nr += len(ref)
            keys = {F.key(x) for x, o in zip(fr, ok) if o}
            fx = fixed[w["ref_change"]]; fx[1] += 1; fx[0] += (len(keys) == 1)
            pc = per_clip.setdefault(w["clip"], [0, 0, 0]); pc[0] += m; pc[1] += len(pred); pc[2] += len(ref)
        P, Rc, F1 = F.prf(tp, k, nr)
        out[arm] = dict(precision=P, recall=Rc, f1=F1, pred=k, ref=nr, tp=tp, missed=nr - tp, over=k - tp, undecided_pairs=undecided,
                        seam_boundaries=seam, failed_calls_final=fails, empty_or_failed_frames=round(empty / nframes, 4),
                        fixed_when_ref_change=round(fixed[True][0] / fixed[True][1], 3), fixed_when_no_change=round(fixed[False][0] / fixed[False][1], 3),
                        per_clip_f1={c: F.prf(*v)[2] for c, v in per_clip.items()})
    if "A" in out:
        for arm, o in out.items():
            o["delta_f1_vs_A"] = round(o["f1"] - out["A"]["f1"], 4)
            o["delta_p_vs_A"] = round(o["precision"] - out["A"]["precision"], 4)
            o["per_clip_delta_vs_A"] = {c: round(o["per_clip_f1"][c] - out["A"]["per_clip_f1"][c], 3) for c in o["per_clip_f1"]}
    (R / "score.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("| 방식 | 예측·참조 경계 | precision | recall | F1 ±2초 | 대 A | 누락 | 과분할 | 판단 불가 쌍 | 고정률(변화 있음/없음) | 실패·빈 프레임 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|")
    for arm, o in out.items():
        print(f"| {arm} | {o['pred']}·{o['ref']} | {o['precision']} | {o['recall']} | {o['f1']} | {o.get('delta_f1_vs_A', '')} | {o['missed']} | {o['over']} | {o['undecided_pairs']} | {o['fixed_when_ref_change']}/{o['fixed_when_no_change']} | {o['empty_or_failed_frames']} |")
        if arm == "C":
            print(f"|   C 이음매 경계 | {o['seam_boundaries']} | | | | | | | | | |")


if __name__ == "__main__":
    main()
