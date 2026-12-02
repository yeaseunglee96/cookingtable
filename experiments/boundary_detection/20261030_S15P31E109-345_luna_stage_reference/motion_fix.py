"""S15P31E109-345: S1 작업 영역 움직임으로 판독 라벨의 hold를 바로잡고, 판독 실행끼리 일관성이 오르는지 본다. 모델 호출 없음.

규칙(README 5.9, 계산 전 고정): hold인 초 t의 앞뒤 WIN초 안에 음식 행위(동사 묶음 prep·mix·add)가 있으면 가장 가까운 그 동사 X.
t의 움직임 ≥ (같은 영상·같은 판독에서 X로 적힌 초들의 움직임 중앙값)이면 t를 X로 바꾼다.
움직임 = s1_signals_roi.py의 8×4칸 프레임 차분 평균을 초마다 평균한 값.
결과: runs/<run>_mfix/<clip>/labels.json (바꾼 초에는 "motion_fix_from": "hold"), runs/motion_fix_<runs>.json
실행: python motion_fix.py --runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d
      python motion_fix.py --runs ho2-a ho2-b --selection selection_heldout2.json --roi cache_roi_ho2
"""
import argparse
import itertools
import json
import statistics

import numpy as np

from evaluate import HERE
from evaluate_v4 import FAMILY
import s4_rules
from s1_learn import micro

WIN = 3
FOOD = {"prep", "mix", "add"}


def motion(npz, n: int) -> np.ndarray:
    z = np.load(npz)
    g, fps = z["grid"].mean(1), int(z["fps"])
    return np.array([g[t * fps:(t + 1) * fps].mean() if t * fps < len(g) else 0.0 for t in range(n)])


def fix(rows: list, m: np.ndarray) -> tuple[list, int]:
    verbs = [r.get("verb") for r in rows]
    med = {}
    for v in set(verbs):
        if FAMILY.get(v) in FOOD:
            vals = [m[t] for t, x in enumerate(verbs) if x == v and t < len(m)]
            med[v] = statistics.median(vals) if vals else float("inf")
    out, changed = [dict(r) for r in rows], 0
    for t, v in enumerate(verbs):
        if v != "hold" or t >= len(m):
            continue
        near = [(abs(d), verbs[t + d]) for d in range(-WIN, WIN + 1)
                if d and 0 <= t + d < len(verbs) and FAMILY.get(verbs[t + d]) in FOOD]
        if not near:
            continue
        x = min(near)[1]
        if m[t] >= med[x]:
            out[t]["verb"], out[t]["motion_fix_from"] = x, "hold"
            changed += 1
    return out, changed


def family_agreement(A: list, B: list) -> tuple[int, int]:
    n = min(len(A), len(B))
    return sum(FAMILY.get(A[t].get("verb")) == FAMILY.get(B[t].get("verb")) for t in range(n)), n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--roi", default="cache_roi")
    a = ap.parse_args()
    clips = [c["clip_sha256"][:12] for c in json.loads((HERE / a.selection).read_text(encoding="utf-8"))]
    lab = {}
    report = {"rule": {"WIN": WIN, "FOOD": sorted(FOOD)}, "changed": {}, "pairs": {}}
    for r in a.runs:
        tot = 0
        for k in clips:
            rows = json.loads((HERE / "runs" / r / k / "labels.json").read_text(encoding="utf-8"))
            fixed, c = fix(rows, motion(HERE / a.roi / f"{k}.npz", len(rows)))
            lab[(r, k, 0)], lab[(r, k, 1)] = rows, fixed
            out = HERE / "runs" / f"{r}_mfix" / k
            out.mkdir(parents=True, exist_ok=True)
            (out / "labels.json").write_text(json.dumps(fixed, ensure_ascii=False, indent=1), encoding="utf-8")
            tot += c
        report["changed"][r] = tot
        print(f"{r}: hold → 음식 행위로 바꾼 초 {tot}")
    for ver, name in ((0, "원래"), (1, "바로잡음")):
        f1s, agr = [], []
        for ra, rb in itertools.combinations(a.runs, 2):
            P, R, ag, nn = [], [], 0, 0
            for k in clips:
                A, B = lab[(ra, k, ver)], lab[(rb, k, ver)]
                n = min(len(A), len(B))
                P.append([float(s[0]) for s in s4_rules.segments(s4_rules.keyseq(A[:n], "family"), 3)[1:]])
                R.append([float(s[0]) for s in s4_rules.segments(s4_rules.keyseq(B[:n], "family"), 3)[1:]])
                x, y = family_agreement(A, B)
                ag, nn = ag + x, nn + y
            f1s.append(micro(P, R)["f1"])
            agr.append(ag / nn)
            report["pairs"].setdefault(f"{ra}~{rb}", {})[name] = {"shorts_f1_2s": f1s[-1], "family_agreement": agr[-1]}
        print(f"{name}: 쇼츠 경계 F1 평균 {np.mean(f1s):.3f} ({min(f1s):.3f}~{max(f1s):.3f}), 초 단위 동사 묶음 일치 {np.mean(agr):.3f}")
        report[name] = {"shorts_f1_mean": float(np.mean(f1s)), "family_agreement_mean": float(np.mean(agr))}
    name = "_".join(a.runs) if len(a.runs) <= 2 else f"{a.runs[0]}_x{len(a.runs)}"
    (HERE / "runs" / f"motion_fix_{name}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
