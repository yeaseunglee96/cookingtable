"""S15P31E109-369: S1(CLIP 변화 점수)과 Luna 판독 라벨 변화를 합쳐 경계를 고른다. 모델 호출 없음(저장된 판독·임베딩만 사용).

사후 추가(2026-11-01 02:25, EK 개발에서 S1이 Luna보다 높게 나온 뒤). 개발 세트에서 격자를 고르고 확인 세트에 한 번 적용한다.
점수: 경계 후보 i(= 초 i-0.5)마다
  score = (1-α)·pct(S1[i]) + α·L[i]
  pct = 영상 안 백분위(0~1), L[i] = Luna 키가 i-1→i에서 바뀌면 1, 바로 옆(±1초)에서 바뀌면 0.5, 아니면 0.
분당 d개를 높은 순으로 2초 간격 억제로 고른다. α=0이면 S1만, α=1이면 Luna 변화만(동률은 S1 순).
실행: python fusion.py --selection selection_dev.json --run g4x4c240b128 --level object
"""
import argparse
import json
import pathlib

import numpy as np

from compare import load
from ek_eval import match_boundaries
from evaluate_runs import dense, keys, merge_short
from s1_signals import MODEL, PRETRAINED, WORK, scores

HERE = pathlib.Path(__file__).resolve().parent
ALPHAS = (0.0, 0.25, 0.5, 0.75, 0.9, 1.0)
DENS = (5, 6, 8, 10, 12, 15, 20)


def fused(v, run, level, min_s, dur, alpha):
    e = np.load(WORK / "emb" / f"{MODEL}_{PRETRAINED}" / f"{v}.npy")
    s = scores(e, 2)
    n = len(s)
    pct = np.argsort(np.argsort(s)) / max(1, n - 1)
    lab = np.zeros(n)
    if alpha > 0:
        rows = dense(json.loads((HERE / "runs" / run / v / "labels.json").read_text(encoding="utf-8")), int(dur))
        k = merge_short(keys(rows, level), min_s)
        ch = np.zeros(n)
        for i in range(1, min(n, len(k))):
            ch[i] = k[i] != k[i - 1]
        lab = np.maximum(ch, 0.5 * np.maximum(np.roll(ch, 1), np.roll(ch, -1)))
    return (1 - alpha) * pct + alpha * lab + 1e-6 * pct  # 동률은 S1 순


def pick(score, k, dur, gap=2):
    order = np.argsort(-score[1:]) + 1
    chosen = []
    for i in order:
        if len(chosen) >= k:
            break
        t = i - 0.5
        if 1 < t < dur - 1 and all(abs(i - j) >= gap for j in chosen):
            chosen.append(int(i))
    return sorted(i - 0.5 for i in chosen)


def f1(videos, preds, ref, tol):
    tp = sum(len(match_boundaries(preds[v], ref[v], tol)) for v in videos)
    p = sum(len(preds[v]) for v in videos); r = sum(len(ref[v]) for v in videos)
    return 2 * tp / (p + r) if p + r else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--level", default="object")
    ap.add_argument("--min", type=int, default=1)
    ap.add_argument("--alpha", type=float, help="하나만 평가(확인 세트용)")
    ap.add_argument("--d", type=float)
    ap.add_argument("--tol", type=float, default=2.0)
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    dur, ref = load(sel)
    videos = [v for v in sel["videos"] if (HERE / "runs" / a.run / v / "summary.json").exists()]
    grid = [(a.alpha, a.d)] if a.alpha is not None else [(al, d) for al in ALPHAS for d in DENS]
    rows = []
    for al, d in grid:
        preds = {v: pick(fused(v, a.run, a.level, a.min, dur[v], al), round(d * dur[v] / 60), dur[v]) for v in videos}
        rows.append({"alpha": al, "d": d, **{f"f1_{t:g}": round(f1(videos, preds, ref, t), 4) for t in (1.0, 2.0, 3.0)}})
    best = max(rows, key=lambda r: r[f"f1_{a.tol:g}"])
    out = {"selection": a.selection, "run": a.run, "level": a.level, "min_s": a.min, "videos": len(videos), "rows": rows, "best": best}
    name = f"fusion_{pathlib.Path(a.selection).stem}_{a.run}_{a.level}{'' if a.alpha is None else f'_a{a.alpha}_d{a.d}'}.json"
    (HERE / "runs" / name).write_text(json.dumps(out, indent=1), encoding="utf-8")
    for al in sorted({r["alpha"] for r in rows}):
        sub = [r for r in rows if r["alpha"] == al]
        print(f"α={al}: " + "  ".join(f"d{r['d']}:{r['f1_2']:.3f}" for r in sub))
    print("best", best)


if __name__ == "__main__":
    main()
