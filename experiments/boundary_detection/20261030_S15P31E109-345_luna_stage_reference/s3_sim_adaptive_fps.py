"""S15P31E109-345: S1(KTS)이 안정 구간으로 본 곳만 프레임 간격을 넓히면 오라클 복원 품질이 얼마나 유지되는가. 모델 호출 없음.

낱장만 골라 읽는 방식은 실제 판독에서 맥락이 끊겨 실패했다(s3_real r1). 그래서 연속 판독은 유지하고,
KTS 구간(분당 D구간) 중 길이가 L초 이상인 구간의 안쪽(가장자리 margin초 제외)만 step초마다 읽는다. 나머지는 1fps.
읽지 않은 초는 가장 가까운 읽은 초로 채운다(s3_sim.reconstruct_nearest). 지표는 s3_sim.metrics.
실행: python s3_sim_adaptive_fps.py --ref v4l-a --peer v4l-b
"""
import argparse
import itertools
import json

import numpy as np

from evaluate import HERE
from evaluate_v4 import keys
from s1_eval import kts, scores
from s3_sim import metrics, reconstruct_nearest


def reads_for(n: int, cuts: list[int], min_len: int, margin: int, step: int) -> set[int]:
    edges = [0] + sorted(c for c in cuts if 0 < c < n) + [n]
    read = set()
    for s, e in zip(edges, edges[1:]):
        if e - s >= min_len:
            read |= set(range(s, min(s + margin, e))) | set(range(max(e - margin, s), e))
            read |= set(range(s + margin, e - margin, step))
        else:
            read |= set(range(s, e))
    return read


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="v4l-a")
    ap.add_argument("--peer", default="v4l-b")
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    gold, peer = load(a.ref), load(a.peer)
    gk = {lv: [keys(x, lv) for x in gold] for lv in ("verb", "family")}
    pk = {lv: [keys(x, lv)[:len(g)] for x, g in zip(peer, gk[lv])] for lv in ("verb", "family")}
    print("ceiling(peer):", json.dumps({k: round(v, 3) for k, v in metrics(pk, gk).items()}))
    n = [len(g) for g in gk["verb"]]
    sig = [scores(np.load(HERE / "cache_signals" / f"{c['clip_sha256'][:12]}.npz"))["_e1"] for c in clips]
    out = []
    for dens, min_len, margin, step in itertools.product((6, 10, 15), (6, 10), (1, 2), (2, 3)):
        cuts = [[int(round(float(t1[i]))) for i in kts(e1[:m], max(1, round(dens * m / 60)))] for (t1, e1), m in zip(sig, n)]
        reads = [reads_for(m, c, min_len, margin, step) for m, c in zip(n, cuts)]
        rk = {lv: [reconstruct_nearest(g, r) for g, r in zip(gk[lv], reads)] for lv in ("verb", "family")}
        frac = sum(len(r) for r in reads) / sum(n)
        row = {"density": dens, "min_len": min_len, "margin": margin, "step": step, "frames_frac": round(frac, 3), **metrics(rk, gk)}
        out.append(row)
    # 같은 비율의 균등 간격 대조
    for frac in sorted({r["frames_frac"] for r in out}):
        reads = [set(np.linspace(0, m - 1, max(1, round(frac * m))).round().astype(int).tolist()) for m in n]
        rk = {lv: [reconstruct_nearest(g, r) for g, r in zip(gk[lv], reads)] for lv in ("verb", "family")}
        out.append({"uniform_frac": frac, **metrics(rk, gk)})
    best = sorted([r for r in out if "density" in r], key=lambda r: (-r["agree_family"], r["frames_frac"]))
    for r in sorted([r for r in out if "density" in r], key=lambda r: r["frames_frac"]):
        u = next(x for x in out if x.get("uniform_frac") == r["frames_frac"])
        print(f"D{r['density']:2d} L{r['min_len']:2d} m{r['margin']} s{r['step']}  frames {r['frames_frac']:.2f}  "
              f"verb {r['agree_verb']:.3f} fam {r['agree_family']:.3f} susF1 {r['family_sustained_f1_2s']:.3f}   "
              f"| uniform verb {u['agree_verb']:.3f} fam {u['agree_family']:.3f}")
    (HERE / "runs" / f"s3_sim_adaptive_fps_{a.ref}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
