"""S15P31E109-239 scoring. Run from the repository root:
    python experiments/frame_sampling/20261027_S15P31E109-239_s2_proposal_real/score.py
"""
# Score the extra condition m1_n16_b0 with the -180 evaluator unchanged (only the condition list is swapped in memory),
# then pool 16 videos and compare with control / m2_n8_b0 from run 20261027_v1.
import sys, csv, types
from pathlib import Path
E = Path("experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net")
sys.path.insert(0, str(E))
import evaluate as ev
ev.conditions = lambda: ["m1_n16_b0"]
import numpy as np
# sentence-transformers is not installed here: label-similarity columns are blanked afterwards, boundary metrics are unaffected
ev.embed = lambda texts: np.zeros((len(texts), 4))
ev.per_video(types.SimpleNamespace(run="20261027_s2prop", videos=None, runner=None, reader="gemini"))
LABEL_COLS = ["label_cos", "label_cos_floor", "label_gain"]
for f in (E / "runs" / "20261027_s2prop" / "metrics" / "per_video").glob("*.csv"):
    rs = list(csv.DictReader(open(f, encoding="utf-8"))); cols = list(rs[0].keys()) if rs else []
    for r in rs:
        for c in LABEL_COLS: r[c] = ""
    if rs:
        with open(f, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rs)
def rows(run, cond):
    out = []
    for f in sorted((E / "runs" / run / "metrics" / "per_video").glob("*.csv")):
        out += [r for r in csv.DictReader(open(f, encoding="utf-8")) if r["cond"] == cond and r["reader"] == "gemini"]
    return out
ctrl = rows("20261027_v1", "control")
res = {"control": ctrl, "m2_n8_b0": rows("20261027_v1", "m2_n8_b0"), "m1_n16_b0": rows("20261027_s2prop", "m1_n16_b0")}
ctok = sum(int(r["tokens"]) for r in ctrl)
for k, rs in res.items():
    tp, fp, fn = (sum(int(r[c]) for r in rs) for c in ("tp_5", "fp_5", "fn_5"))
    fr = sum(int(r["frames"]) for r in rs); mi = sum(float(r["minutes"]) for r in rs); tok = sum(int(r["tokens"]) for r in rs)
    st = sum(int(r["short_tp"]) for r in rs); sn = sum(int(r["short_n"]) for r in rs)
    print(f"{k:10} videos={len(rs)} frames/min={fr/mi:5.1f} tokens={tok:>8} ratio={tok/ctok:.3f} F1@5={2*tp/(2*tp+fp+fn):.3f} P={tp/(tp+fp):.3f} R={tp/(tp+fn):.3f} short_R={st/sn:.3f}")

# paired bootstrap over videos (2,000 resamples, seed 20261027) for F1 and recall at +-5 s
import random
def byvid(run, cond): return {r["_v"]: r for r in rows_v(run, cond)}
def rows_v(run, cond):
    out = []
    for f in sorted((E / "runs" / run / "metrics" / "per_video").glob("*.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r["cond"] == cond and r["reader"] == "gemini": r["_v"] = f.stem; out.append(r)
    return out
A = byvid("20261027_s2prop", "m1_n16_b0"); vids = sorted(A); rnd = random.Random(20261027)
def f1(R, vs): tp, fp, fn = (sum(int(R[v][c]) for v in vs) for c in ("tp_5", "fp_5", "fn_5")); return 2 * tp / (2 * tp + fp + fn)
def rc(R, vs): tp, fn = (sum(int(R[v][c]) for v in vs) for c in ("tp_5", "fn_5")); return tp / (tp + fn)
for name, X in (("m2_n8_b0", byvid("20261027_v1", "m2_n8_b0")), ("control", byvid("20261027_v1", "control"))):
    d, dr = [], []
    for _ in range(2000):
        s_ = [rnd.choice(vids) for _ in vids]; d.append(f1(A, s_) - f1(X, s_)); dr.append(rc(A, s_) - rc(X, s_))
    d.sort(); dr.sort()
    print(f"m1_n16_b0 - {name}: dF1 {f1(A, vids) - f1(X, vids):+.3f} [{d[50]:+.3f}, {d[1949]:+.3f}]  dRecall {rc(A, vids) - rc(X, vids):+.3f} [{dr[50]:+.3f}, {dr[1949]:+.3f}]")
