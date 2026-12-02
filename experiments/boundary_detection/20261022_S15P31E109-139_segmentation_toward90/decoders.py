"""저장된 예측 점수(scores.npz)로 복호기 비교. 설정은 inner 점수로 고르고 outer에 적용(요리 단위 교차검증 유지).

  python decoders.py <run_id> [<run_id> ...]   # 여러 run이면 점수를 평균(앙상블)
"""
import json
import sys
from collections import defaultdict

import numpy as np
from scipy.signal import find_peaks

from common import HERE, STATES, prf, sheet_boundaries, sheet_videos

TOLS = (1.0, 2.0, 3.0, 5.0)
ADD = STATES.index("add")


def load(runs):
    hz = {json.loads((HERE / "runs" / r / "result.json").read_text(encoding="utf-8"))["args"].get("hz", 1) for r in runs}
    assert len(hz) == 1, "격자가 다른 run은 평균할 수 없음"
    acc = defaultdict(list)
    for r in runs:
        z = np.load(HERE / "runs" / r / "scores.npz")
        for k in z.files:
            acc[k].append(z[k])
    return hz.pop(), {k: np.mean(v, 0) for k, v in acc.items()}


def peaks(score, h, dist, hz):
    pk, _ = find_peaks(np.r_[0, score, 0], height=h, distance=dist)
    return [(p - 1) / hz for p in pk if p > 1]


def add_runs(prob, th, min_len, hz):
    on = prob[:, ADD] > th
    runs, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            if j - i >= min_len:
                runs.append((i / hz, j / hz))
            i = j
        else:
            i += 1
    return runs


def decode(score, prob, cfg, hz):
    kind = cfg[0]
    if kind == "peaks":
        return peaks(score, cfg[1], cfg[2], hz)
    _, h, dist, th, min_len, r = cfg  # addrun: 투입 확률 구간의 양 끝 + 그 밖의 봉우리
    edges = [t for a, b in add_runs(prob, th, min_len, hz) for t in (a, b) if t > 0]
    pk = [p for p in peaks(score, h, dist, hz) if all(abs(p - e) > r for e in edges)]
    return sorted(set(pk + edges))


def greedy_f1(gts, preds, tol):
    found = 0
    for g, p in zip(gts, preds):
        p = sorted(p); i = j = 0
        while i < len(g) and j < len(p):
            if abs(g[i] - p[j]) <= tol:
                found += 1; i += 1; j += 1
            elif p[j] < g[i]:
                j += 1
            else:
                i += 1
    n, t = sum(map(len, preds)), sum(map(len, gts))
    return 2 * found / (n + t) if n + t else 0.0


def family(name, hz):
    HS = np.round(np.arange(0.05, 0.9, 0.025), 3)
    if name == "peaks":
        return [("peaks", h, d) for h in HS for d in (1, 2, 3, 4 * hz)]
    return [("addrun", h, d, th, ml, r) for h in HS[::2] for d in (1, 2, 3) for th in (0.2, 0.3, 0.4, 0.5, 0.6)
            for ml in (1, 2) for r in (0.5, 1.0, 1.5)]


def main():
    runs = sys.argv[1:]
    hz, S = load(runs)
    gts = {v["video_id"]: sheet_boundaries(v["rows"]) for v in sheet_videos()}
    folds = sorted({k.split("|")[1] for k in S if k.startswith("outer|")})
    out = {}
    for fam in ("peaks", "addrun"):
        cfgs = family(fam, hz)
        oof = {tol: {} for tol in TOLS}
        for dish in folds:
            inner = sorted({k.split("|")[2] for k in S if k.startswith(f"inner|{dish}|")})
            outer = sorted({k.split("|")[2] for k in S if k.startswith(f"outer|{dish}|")})
            for tol in TOLS:
                best = max(cfgs, key=lambda c: greedy_f1([gts[v] for v in inner],
                                                         [decode(S[f"inner|{dish}|{v}|score"], S[f"inner|{dish}|{v}|prob"], c, hz) for v in inner], tol))
                for v in outer:
                    oof[tol][v] = decode(S[f"outer|{dish}|{v}|score"], S[f"outer|{dish}|{v}|prob"], best, hz)
        vids = sorted(oof[1.0])
        out[fam] = {f"tol{t:g}": round(prf([gts[v] for v in vids], [oof[t][v] for v in vids], t)[2], 4) for t in TOLS}
        print("+".join(runs), fam, out[fam], flush=True)
    return out


if __name__ == "__main__":
    main()
