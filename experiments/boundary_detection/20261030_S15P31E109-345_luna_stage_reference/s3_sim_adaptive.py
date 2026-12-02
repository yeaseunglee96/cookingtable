"""S15P31E109-345: KTS 구간 수를 영상마다 자동으로 정하면 같은 평균 예산에서 오라클 복원 품질이 오르는가. 모델 호출 없음.

고정: 모든 영상에 분당 B구간(s3_sim의 seg:kts).
적응: 같은 벌점 λ를 모든 영상에 주고, 영상마다 "구간 안 산포 합 + λ × 구간 수"가 최소인 구간 수를 고른다(KTS 원 논문의
      벌점 선택을 단순화). λ를 바꿔 가며 10편 평균 분당 구간 수가 B에 가장 가까운 λ를 고른다.
읽기·복원·지표는 s3_sim과 같다(구간 가운데 1장, 오라클 판독, 정답 --ref, 천장 --peer).
실행: python s3_sim_adaptive.py --ref v4-a --peer v4-c
"""
import argparse
import json

import numpy as np

from evaluate import HERE
from evaluate_v4 import keys
from s1_eval import scores
from s3_sim import BUDGETS, metrics, reconstruct_segments


def kts_all(e: np.ndarray, kmax: int) -> tuple[np.ndarray, list[list[int]]]:
    """변화점 0..kmax개 각각의 최소 비용과 변화점 목록(한 번의 DP로)."""
    n = len(e)
    g = e @ e.T
    cs = np.cumsum(np.cumsum(g, 0), 1)
    diag = np.r_[0, np.cumsum(np.diag(g))]
    cost = np.full((n + 1, n + 1), np.inf)
    for i in range(n):
        j = np.arange(i + 1, n + 1)
        blk = cs[j - 1, j - 1] - (cs[i - 1, j - 1] + cs[j - 1, i - 1] - cs[i - 1, i - 1] if i else 0)
        cost[i, j] = (diag[j] - diag[i]) - blk / (j - i)
    kmax = min(kmax, n - 1)
    dp = np.full((kmax + 1, n + 1), np.inf)
    arg = np.zeros((kmax + 1, n + 1), int)
    dp[0, 1:] = cost[0, 1:]
    for m in range(1, kmax + 1):
        for j in range(m + 1, n + 1):
            cand = dp[m - 1, m:j] + cost[m:j, j]
            b = int(np.argmin(cand))
            dp[m, j], arg[m, j] = cand[b], b + m
    sols = []
    for k in range(kmax + 1):
        cps, j = [], n
        for m in range(k, 0, -1):
            j = arg[m, j]
            cps.append(j)
        sols.append(sorted(cps))
    return dp[:, n], sols


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="v4-a")
    ap.add_argument("--peer", default="v4-c")
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    gold = load(a.ref)
    gk = {lv: [keys(x, lv) for x in gold] for lv in ("verb", "family")}
    n = [len(g) for g in gk["verb"]]
    minutes = sum(n) / 60
    sols = []
    for c, m in zip(clips, n):
        s = scores(np.load(HERE / "cache_signals" / f"{c['clip_sha256'][:12]}.npz"))
        t1, e1 = s["_e1"]
        cost, cps = kts_all(e1[:m], kmax=int(m * 35 / 60))
        sols.append((cost, cps))
    out = []
    for budget in BUDGETS:
        target = budget * minutes
        # 고정 밀도
        fixed = [cps[min(len(cps) - 1, max(0, round(budget * m / 60) - 1))] for (_, cps), m in zip(sols, n)]
        # 적응: λ 이분 탐색으로 총 구간 수를 목표에 맞춘다
        lo, hi = 1e-6, 1e3
        for _ in range(60):
            lam = (lo * hi) ** 0.5
            ks = [int(np.argmin(cost + lam * np.arange(len(cost)))) for cost, _ in sols]
            if sum(k + 1 for k in ks) > target:
                lo = lam
            else:
                hi = lam
        ks = [int(np.argmin(cost + hi * np.arange(len(cost)))) for cost, _ in sols]
        adaptive = [cps[k] for (_, cps), k in zip(sols, ks)]
        for name, cuts in (("seg:kts fixed", fixed), ("seg:kts adaptive", adaptive)):
            per = {lv: [reconstruct_segments(g, c) for g, c in zip(gk[lv], cuts)] for lv in ("verb", "family")}
            rk = {lv: [x[0] for x in per[lv]] for lv in per}
            reads = sum(len(x[1]) for x in per["verb"])
            row = {"budget": budget, "plan": name, "frames_per_min": round(reads / minutes, 2), **metrics(rk, gk)}
            if name.endswith("adaptive"):
                row["segments_per_min_by_clip"] = [round((k + 1) / (m / 60), 1) for k, m in zip(ks, n)]
            out.append(row)
            print(f"{budget:3d} {name:17s} fpm {row['frames_per_min']:5.1f} verb {row['agree_verb']:.3f} "
                  f"fam {row['agree_family']:.3f} susF1 {row['family_sustained_f1_2s']:.3f}"
                  + (f"  per-clip {row['segments_per_min_by_clip']}" if "segments_per_min_by_clip" in row else ""), flush=True)
    (HERE / "runs" / f"s3_sim_adaptive_{a.ref}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
