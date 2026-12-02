"""S15P31E109-399 E(모델 호출 0): '1fps 전부 판독 = 기준점(100%)' 틀로 비용-정확도를 정리한다.

기준 두 가지로 같은 지표를 낸다.
  - 기준점 = 같은 클립의 Luna 1fps 전부 판독(C0, 480p·64장). 덜 읽어서 잃은 것만 본다.
  - 정답 = labels.ai.csv(AI 참조).
지표: 보낸 프레임 비율, 재현율·정밀도·F1(±3초), 경계 평균 오차(±5초 안에서 짝지은 경계의 |차|, 초), 짧은 구간 재현.
공통 마스크: C0 호출 경계 64초 ±1초와 정답 마스크를 모든 조건에 같게.
현실적 천장: 12클립에서 C0를 같은 설정으로 다시 읽은 판독(dev_C_reread)의 기준점 재현.
실행: python analysis_e.py → runs/analysis_e/cost_accuracy.csv
"""
import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from coverage import load_clips  # noqa: E402
from analysis_d import keep, segs_of, bounds_from_segs  # noqa: E402

OUT = HERE / "runs" / "analysis_e"


def stats(pairs):
    tp3 = p = r = 0
    errs = []
    for pred, ref in pairs:
        tp3 += len(match_boundaries(pred, ref, 3)); p += len(pred); r += len(ref)
        errs += [abs(a - b) for a, b in match_boundaries(pred, ref, 5)]
    return dict(recall=round(tp3 / r, 3) if r else 0, precision=round(tp3 / p, 3) if p else 0,
                F1=round(2 * tp3 / (p + r), 3) if p + r else 0, mean_err_s=round(sum(errs) / len(errs), 2) if errs else None,
                pred=p, ref=r)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    sub = json.loads((HERE / "selections/subset_C.json").read_text())
    conds = [("C0 전부 1fps", "dev_A/{k}/480p_b64_full", 100.0, list(clips)),
             ("S1 27%", "dev_B/{k}/480p_b64_S1a", 27.1, list(clips)), ("균등 27%", "dev_B/{k}/480p_b64_C1a", 27.1, list(clips)),
             ("m2_n8 41%", "dev_B/{k}/480p_b64_C5", 40.6, list(clips)),
             ("S1 48%", "dev_B/{k}/480p_b64_S1b", 48.3, list(clips)), ("균등 48%", "dev_B/{k}/480p_b64_C1b", 48.3, list(clips)),
             ("[12클립] C0 다시 읽기", "dev_C_reread/{k}/480p_b64_full", 100.0, sub),
             ("[12클립] 120장 통째", "dev_C/{k}/480p_b120_full", 100.0, sub),
             ("[12클립] 정답 생성 방식", "dev_C/{k}/replica_v5", 100.0, sub)]
    rows = []
    for name, pat, pct, keys in conds:
        pred = {k: bounds_from_segs(segs_of(HERE / "runs" / pat.format(k=k) / "segments.json"), clips[k]) for k in keys}
        ref = {k: bounds_from_segs(segs_of(HERE / "runs" / f"dev_A/{k}/480p_b64_full/segments.json"), clips[k]) for k in keys}
        gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in keys}
        a = stats([(pred[k], ref[k]) for k in keys]); g = stats([(pred[k], gt[k]) for k in keys])
        rows.append(dict(condition=name, clips=len(keys), frames_pct=pct,
                         **{f"vsC0_{k}": v for k, v in a.items()}, **{f"vsGT_{k}": v for k, v in g.items()}))
    for r in csv.DictReader((HERE / "runs/analysis_d/sim.csv").open(encoding="utf-8")):
        rows.append(dict(condition=f"(흉내) {r['sim']}", clips=len(clips), frames_pct=float(r["read_pct"]),
                         vsC0_F1=float(r["F1_luna"]), vsGT_F1=float(r["F1_gt"])))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (OUT / "cost_accuracy.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    for r in rows:
        print({k: v for k, v in r.items() if k in ("condition", "frames_pct", "vsC0_recall", "vsC0_F1", "vsC0_mean_err_s", "vsGT_recall", "vsGT_F1", "vsGT_mean_err_s")})


if __name__ == "__main__":
    main()
