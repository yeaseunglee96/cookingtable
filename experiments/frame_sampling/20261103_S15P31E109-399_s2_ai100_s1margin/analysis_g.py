"""S15P31E109-399 D 판정(모델 호출 0): 12클립에서 모든 조건을 같은 표로 비교한다(사전 등록 D).

기준: 1fps 기준점(1회차 전부 판독), 합의 기준점(1·2회차 모두 찍은 경계, ±1초), 정답(labels.ai.csv).
공통 마스크: 정답 마스크 + 64초 ±1초(1fps 판독의 호출 경계)를 모든 조건에 같게.
실행: python analysis_g.py → runs/analysis_g/compare_12.csv
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from coverage import load_clips  # noqa: E402
from analysis_d import keep, segs_of, bounds_from_segs, tally  # noqa: E402

OUT = HERE / "runs" / "analysis_g"
CONDS = [("1fps 전부(1회차)", "dev_A/{k}/480p_b64_full"), ("1fps 전부(2회차)", "dev_C_reread/{k}/480p_b64_full"),
         ("120장 통째", "dev_C/{k}/480p_b120_full"), ("정답 생성 방식", "dev_C/{k}/replica_v5"),
         ("균등 48%", "dev_B/{k}/480p_b64_C1b"), ("S1 48%", "dev_B/{k}/480p_b64_S1b"), ("m2_n8 41%", "dev_B/{k}/480p_b64_C5"),
         ("균등4초+S1±1초 (HY4)", "dev_D/{k}/480p_b64_HY4"), ("두 번 나눠 읽기 (TP12)", "dev_D/{k}/480p_twopass_k12")]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    sub = json.loads((HERE / "selections/subset_C.json").read_text())
    B = lambda pat, k: bounds_from_segs(segs_of(HERE / "runs" / pat.format(k=k) / "segments.json"), clips[k])
    ref = {k: B(CONDS[0][1], k) for k in sub}
    cons = {k: [p for p, _ in match_boundaries(ref[k], B(CONDS[1][1], k), 1)] for k in sub}
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in sub}
    rows = []
    for name, pat in CONDS:
        pred = {k: B(pat, k) for k in sub}
        rec = [json.loads((HERE / "runs" / pat.format(k=k) / "receipt.json").read_text(encoding="utf-8")) for k in sub]
        secs = sum(clips[k]["n"] for k in sub)
        rc = lambda R: sum(len(match_boundaries(pred[k], R[k], 3)) for k in sub) / sum(len(R[k]) for k in sub)
        g = tally([(pred[k], gt[k], clips[k]["n"]) for k in sub])
        errs = [abs(a - b) for k in sub for a, b in match_boundaries(pred[k], gt[k], 5)]
        short = [s for k in sub for s, e, _ in clips[k]["segs"][1:] if e - s < 5 and keep(s, clips[k])]
        hit = sum(1 for k in sub for s, e, _ in clips[k]["segs"][1:] if e - s < 5 and keep(s, clips[k])
                  and s in {r for _, r in match_boundaries(pred[k], gt[k], 3)})
        rows.append(dict(condition=name, frames_pct=round(100 * sum(r["frames"] for r in rec) / secs, 1),
                         calls=sum(r["calls"] for r in rec), input_tokens_per_min=round(sum(r["input_tokens"] for r in rec) / (secs / 60)),
                         recall_vs_1fps=round(rc(ref), 3), recall_vs_consensus=round(rc(cons), 3),
                         recall_vs_gt=round(sum(len(match_boundaries(pred[k], gt[k], 3)) for k in sub) / sum(len(gt[k]) for k in sub), 3),
                         F1cm_vs_gt=round(g["F1_cm"], 3), mean_err_s=round(sum(errs) / len(errs), 2) if errs else None,
                         short_recall=round(hit / len(short), 3) if short else None, pred=g["pred"], gt=g["ref"]))
    with (OUT / "compare_12.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
