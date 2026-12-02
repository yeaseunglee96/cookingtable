"""S15P31E109-399 E 통합표(모델 호출 0): 12클립에서 경계(S2) 지표와 라벨(S3) 임베딩 지표를 한 표로.

경계: analysis_g와 같음(1fps·합의 기준점·정답 재현, 개수 맞춤 F1, 평균 오차, 짧은 구간).
라벨: 각 run의 scores.csv(score.py --embed)에서 클립 평균 — 라벨·동작(첫 낱말)·대상(나머지)·description 코사인과 시간 섞은 바닥.
      라벨 위치 = (라벨 유사도 − 바닥) ÷ (1fps 1회차의 라벨 유사도 − 바닥) — 1fps 전부 판독을 100%로.
판정(사전 등록 E-1): HY4 − U41이 개수 맞춤 F1·정답 재현·짧은 구간 재현 모두 +0.03 넘으면 "S1 혼합 이득".
실행: python analysis_h.py → runs/analysis_h/integrated_12.csv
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

OUT = HERE / "runs" / "analysis_h"
CONDS = [("1fps 전부(1회차)", "dev_A", "480p_b64_full"), ("1fps 전부(2회차)", "dev_C_reread", "480p_b64_full"),
         ("120장 통째", "dev_C", "480p_b120_full"), ("정답 생성 방식", "dev_C", "replica_v5"),
         ("균등 48%", "dev_B", "480p_b64_C1b"), ("S1 48%", "dev_B", "480p_b64_S1b"), ("m2_n8 41%", "dev_B", "480p_b64_C5"),
         ("균등 41% (U41)", "dev_D", "480p_b64_U41"), ("균등4초+S1±1 41% (HY4)", "dev_D", "480p_b64_HY4"),
         ("균등6초+S1±1 (HY6)", "dev_D", "480p_b64_HY6"), ("균등8초+S1±1 (HY8)", "dev_D", "480p_b64_HY8"),
         ("균등 27%", "dev_B", "480p_b64_C1a"), ("S1±1+중간점 27%", "dev_B", "480p_b64_S1a"),
         ("두 번 나눠 읽기 (TP12)", "dev_D", "480p_twopass_k12")]
LAB = ("emb_label", "emb_label_shuf", "emb_verb", "emb_obj", "emb_desc")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    sub = json.loads((HERE / "selections/subset_C.json").read_text())
    scores = {}
    for run in {r for _, r, _ in CONDS}:
        for r in csv.DictReader((HERE / "runs" / run / "scores.csv").open(encoding="utf-8")):
            sel = r["selection"]  # 판독 폴더 이름으로 맞춘다
            key = "replica_v5" if sel == "replica_v5" else (f"{r['res']}p_{sel}" if sel.startswith("twopass") else f"{r['res']}p_b{r['batch']}_{sel}")
            scores[(run, key, r["clip"])] = r
    B = lambda run, folder, k: bounds_from_segs(segs_of(HERE / "runs" / run / k / folder / "segments.json"), clips[k])
    ref = {k: B("dev_A", "480p_b64_full", k) for k in sub}
    cons = {k: [p for p, _ in match_boundaries(ref[k], B("dev_C_reread", "480p_b64_full", k), 1)] for k in sub}
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in sub}
    rows = []
    for name, run, folder in CONDS:
        pred = {k: B(run, folder, k) for k in sub}
        rec = [json.loads((HERE / "runs" / run / k / folder / "receipt.json").read_text(encoding="utf-8")) for k in sub]
        secs = sum(clips[k]["n"] for k in sub)
        rc = lambda R: sum(len(match_boundaries(pred[k], R[k], 3)) for k in sub) / sum(len(R[k]) for k in sub)
        g = tally([(pred[k], gt[k], clips[k]["n"]) for k in sub])
        errs = [abs(a - b) for k in sub for a, b in match_boundaries(pred[k], gt[k], 5)]
        short = [(k, s) for k in sub for s, e, _ in clips[k]["segs"][1:] if e - s < 5 and keep(s, clips[k])]
        hits = {k: {r for _, r in match_boundaries(pred[k], gt[k], 3)} for k in sub}
        lab = {}
        for m in LAB:
            vals = [float(scores[(run, folder, k)][m]) for k in sub if scores.get((run, folder, k), {}).get(m) not in (None, "")]
            lab[m] = round(sum(vals) / len(vals), 3) if vals else None
        rows.append(dict(condition=name, frames_pct=round(100 * sum(r["frames"] for r in rec) / secs, 1),
                         input_tokens_per_min=round(sum(r["input_tokens"] for r in rec) / (secs / 60)), calls=sum(r["calls"] for r in rec),
                         recall_vs_1fps=round(rc(ref), 3), recall_vs_consensus=round(rc(cons), 3),
                         recall_vs_gt=round(sum(len(match_boundaries(pred[k], gt[k], 3)) for k in sub) / sum(len(gt[k]) for k in sub), 3),
                         F1cm_vs_gt=round(g["F1_cm"], 3), mean_err_s=round(sum(errs) / len(errs), 2) if errs else None,
                         short_recall=round(sum(s in hits[k] for k, s in short) / len(short), 3), **lab))
    base = rows[0]
    for r in rows:
        if r["emb_label"] is not None:
            r["label_position"] = round((r["emb_label"] - r["emb_label_shuf"]) / (base["emb_label"] - base["emb_label_shuf"]), 2)
    with (OUT / "integrated_12.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r))); w.writeheader(); w.writerows(rows)
    by = {r["condition"]: r for r in rows}
    h, u = by["균등4초+S1±1 41% (HY4)"], by["균등 41% (U41)"]
    d = {m: round(h[m] - u[m], 3) for m in ("F1cm_vs_gt", "recall_vs_gt", "short_recall")}
    verdict = "S1 혼합 이득" if all(v > 0.03 for v in d.values()) else "구별 안 됨"
    (OUT / "verdict_E1.json").write_text(json.dumps(dict(HY4_minus_U41=d, verdict=verdict), ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(r)
    print("E-1:", d, verdict)


if __name__ == "__main__":
    main()
