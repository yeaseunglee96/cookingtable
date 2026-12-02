"""S15P31E109-345: S1 후보 신호가 행위 타임라인 정답(v4)의 경계를 분당 몇 개의 후보로 얼마나 잡는가. 모델 호출 없음.

탐지 방법(학습 없음, cache_signals/*.npz 사용):
- emb1: 1fps CLIP 임베딩 이웃 코사인 거리
- embw: 4fps CLIP 임베딩, 시점 앞 1초 평균과 뒤 1초 평균의 코사인 거리(창 대비)
- pixw: 4fps 픽셀 차분을 1초 창으로 합친 값
- kts:  1fps CLIP 임베딩 코사인 커널 KTS(변화점 개수 = 밀도 × 분)
후보 = 점수 상위에서 1초 간격 NMS로 밀도만큼 고름(kts는 DP 결과 그대로).
정답 = v4 실행 하나의 labels.json에서 evaluate_v4의 수준·종류 정의로 만든 경계.
지표: 수준마다 전체 F1·재현율, 종류별 재현율(후보 전체 대비), 같은 개수 무작위 대비 향상. ±1·2초.
실행: python s1_eval.py --ref v4-a  → runs/s1_eval_<ref>.json
"""
import argparse
import json
import random

import numpy as np

from evaluate import HERE, SEED  # 공용 평가기(tools/boundary_eval) 경로도 여기서 잡힌다
from evaluate_v4 import KINDS, LEVELS, keys, kinded_boundaries
from boundary_eval import counts_metric, match_boundaries  # noqa: E402

DENSITIES = (2, 4, 6, 10, 15, 20, 30)
TOLS = (1.0, 2.0)
N_RANDOM = 100


def nms_pick(t: np.ndarray, score: np.ndarray, k: int, gap: float = 1.0) -> list[float]:
    picked = []
    for i in np.argsort(-score):
        if t[i] <= 0.5:
            continue
        if all(abs(t[i] - p) >= gap for p in picked):
            picked.append(float(t[i]))
            if len(picked) >= k:
                break
    return sorted(picked)


def cos_dist(a, b):
    return 1.0 - np.sum(a * b, axis=-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1) + 1e-9)


def scores(z) -> dict:
    t, emb, pix, fps = z["t"], z["emb"], z["pix"], int(z["fps"])
    e1 = emb[::fps]
    t1 = t[::fps]
    out = {"emb1": (t1, np.r_[0, cos_dist(e1[1:], e1[:-1])])}
    w = fps  # 1초 창
    s = np.zeros(len(t))
    for i in range(w, len(t) - w):
        s[i] = cos_dist(emb[i - w:i].mean(0), emb[i:i + w].mean(0))
    out["embw"] = (t, s)
    c = np.convolve(pix, np.ones(w), "same")
    out["pixw"] = (t, c)
    out["_e1"] = (t1, e1)
    return out


def kts(e: np.ndarray, k: int) -> list[int]:
    """코사인 커널 KTS: 구간 안 산포 합을 최소로 하는 변화점 k개(DP)."""
    n = len(e)
    k = max(0, min(k, n - 1))
    g = e @ e.T
    cs = np.cumsum(np.cumsum(g, 0), 1)
    diag = np.r_[0, np.cumsum(np.diag(g))]

    def block(i, j):  # [i, j) 구간 커널 합
        s = cs[j - 1, j - 1]
        if i:
            s = s - cs[i - 1, j - 1] - cs[j - 1, i - 1] + cs[i - 1, i - 1]
        return s

    cost = np.full((n + 1, n + 1), np.inf)
    for i in range(n):
        js = np.arange(i + 1, n + 1)
        cost[i, js] = (diag[js] - diag[i]) - np.array([block(i, j) for j in js]) / (js - i)
    dp = np.full((k + 2, n + 1), np.inf)
    arg = np.zeros((k + 2, n + 1), int)
    dp[0, 1:] = cost[0, 1:]
    for m in range(1, k + 1):
        for j in range(m + 1, n + 1):
            cand = dp[m - 1, m:j] + cost[m:j, j]
            b = int(np.argmin(cand))
            dp[m, j], arg[m, j] = cand[b], b + m
    cps, j = [], n
    for m in range(k, 0, -1):
        j = arg[m, j]
        cps.append(j)
    return sorted(cps)


def evaluate_pred(preds, refs, durations, tol, rng) -> dict:
    def micro(pairs):
        tp = fp = fn = 0
        for p, r in pairs:
            m = len(match_boundaries(p, r, tol))
            tp, fp, fn = tp + m, fp + len(p) - m, fn + len(r) - m
        return counts_metric(tp, fp, fn)
    m = micro(list(zip(preds, refs)))
    rand = []
    for _ in range(N_RANDOM):
        fake = [sorted(rng.sample(range(1, max(2, int(d))), min(len(p), max(1, int(d) - 1)))) if p else []
                for p, d in zip(preds, durations)]
        rand.append(micro(list(zip(fake, refs))))
    return {**m, "random_f1": float(np.mean([x["f1"] for x in rand])),
            "random_recall": float(np.mean([x["recall"] for x in rand])),
            "gain_f1": m["f1"] - float(np.mean([x["f1"] for x in rand])),
            "gain_recall": m["recall"] - float(np.mean([x["recall"] for x in rand]))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="v4-a")
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    durations = [c["duration_s"] for c in clips]
    minutes = [d / 60 for d in durations]
    sig = [scores(np.load(HERE / "cache_signals" / f"{c['clip_sha256'][:12]}.npz")) for c in clips]
    labels = [json.loads((HERE / "runs" / a.ref / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
              for c in clips]
    refs = {lv: [kinded_boundaries(keys(x, lv)) for x in labels] for lv in LEVELS}
    rng = random.Random(SEED)
    results = []
    for method in ("emb1", "embw", "pixw", "kts"):
        for dens in DENSITIES:
            ks = [max(1, round(dens * m)) for m in minutes]
            if method == "kts":
                preds = [[float(s["_e1"][0][i]) for i in kts(s["_e1"][1], k)] for s, k in zip(sig, ks)]
            else:
                preds = [nms_pick(*s[method], k) for s, k in zip(sig, ks)]
            row = {"method": method, "density": dens}
            for lv in LEVELS:
                for tol in TOLS:
                    every = [sorted(t for kd in KINDS for t in r[kd]) for r in refs[lv]]
                    row[f"{lv}|all|{tol:g}"] = evaluate_pred(preds, every, durations, tol, rng)
                    for kd in KINDS:
                        row[f"{lv}|{kd}|{tol:g}"] = evaluate_pred(preds, [r[kd] for r in refs[lv]], durations, tol, rng)
            results.append(row)
            print(method, dens, " ".join(f"{lv}:R{row[f'{lv}|sustained|2']['recall']:.2f}(+{row[f'{lv}|sustained|2']['gain_recall']:.2f})"
                                         for lv in LEVELS), flush=True)
    (HERE / "runs" / f"s1_eval_{a.ref}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
