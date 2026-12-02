"""S15P31E109-399 F 판정(모델 호출 0): S1 마진(±1·3·5초) × 안전 프레임(없음·10초·15초·중간점) 12칸을 짝 균등과 비교한다.

기준·지표는 analysis_h와 같다(12클립, 공통 마스크, 1fps·합의 기준점, 정답). 판정은 사전 등록 F:
S1 칸 − 짝 균등의 개수 맞춤 F1·정답 재현·짧은 구간 재현이 모두 +0.03 초과 "S1 이득", 모두 −0.03 미만 "S1 손해", 나머지 "구별 안 됨".
실행: python analysis_i.py → runs/analysis_i/grid_12.csv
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

OUT = HERE / "runs" / "analysis_i"
SAFE = {"none": "없음", "10": "10초", "15": "15초", "mid": "중간점"}


def cells():
    for m in (1, 3, 5):
        for sf in SAFE:
            if (m, sf) == (1, "mid"):
                yield m, sf, ("dev_B", "480p_b64_S1a"), ("dev_B", "480p_b64_C1a")
            elif (m, sf) == (3, "10"):
                yield m, sf, ("dev_B", "480p_b64_S1b"), ("dev_B", "480p_b64_C1b")
            else:
                yield m, sf, ("dev_F", f"480p_b96_G_m{m}_{sf}"), ("dev_F", f"480p_b96_GU_m{m}_{sf}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    sub = json.loads((HERE / "selections/subset_C.json").read_text())
    B = lambda run, folder, k: bounds_from_segs(segs_of(HERE / "runs" / run / k / folder / "segments.json"), clips[k])
    ref = {k: B("dev_A", "480p_b64_full", k) for k in sub}
    cons = {k: [p for p, _ in match_boundaries(ref[k], B("dev_C_reread", "480p_b64_full", k), 1)] for k in sub}
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in sub}
    secs = sum(clips[k]["n"] for k in sub)
    short = [(k, s) for k in sub for s, e, _ in clips[k]["segs"][1:] if e - s < 5 and keep(s, clips[k])]

    def metrics(run, folder):
        pred = {k: B(run, folder, k) for k in sub}
        rec = [json.loads((HERE / "runs" / run / k / folder / "receipt.json").read_text(encoding="utf-8")) for k in sub]
        hits = {k: {r for _, r in match_boundaries(pred[k], gt[k], 3)} for k in sub}
        errs = [abs(a - b) for k in sub for a, b in match_boundaries(pred[k], gt[k], 5)]
        rc = lambda R: sum(len(match_boundaries(pred[k], R[k], 3)) for k in sub) / sum(len(R[k]) for k in sub)
        return dict(frames_pct=round(100 * sum(r["frames"] for r in rec) / secs, 1),
                    tokens_per_min=round(sum(r["input_tokens"] for r in rec) / (secs / 60)),
                    recall_gt=round(rc(gt), 3), F1cm=round(tally([(pred[k], gt[k], clips[k]["n"]) for k in sub])["F1_cm"], 3),
                    short=round(sum(s in hits[k] for k, s in short) / len(short), 3), err=round(sum(errs) / len(errs), 2),
                    recall_1fps=round(rc(ref), 3), recall_cons=round(rc(cons), 3))

    rows = []
    for m, sf, s1, uni in cells():
        a, b = metrics(*s1), metrics(*uni)
        d = {k: round(a[k] - b[k], 3) for k in ("F1cm", "recall_gt", "short")}
        verdict = "S1 이득" if all(v > 0.03 for v in d.values()) else ("S1 손해" if all(v < -0.03 for v in d.values()) else "구별 안 됨")
        rows.append(dict(margin=f"±{m}초", safety=SAFE[sf], **{f"S1_{k}": v for k, v in a.items()},
                         **{f"U_{k}": v for k, v in b.items() if k not in ("frames_pct", "tokens_per_min")},
                         **{f"diff_{k}": v for k, v in d.items()}, verdict=verdict))
    ref_rows = [dict(margin="기준", safety="1fps 전부", **{f"S1_{k}": v for k, v in metrics("dev_A", "480p_b64_full").items()}),
                dict(margin="참고", safety="균등4초+S1±1(HY4)", **{f"S1_{k}": v for k, v in metrics("dev_D", "480p_b64_HY4").items()})]
    keys = list(dict.fromkeys(k for r in rows + ref_rows for k in r))
    with (OUT / "grid_12.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(ref_rows + rows)
    for r in ref_rows + rows:
        print(r)


if __name__ == "__main__":
    main()
