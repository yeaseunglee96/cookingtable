"""S15P31E109-282 step 3 scoring. Run from the repository root after both reads of run 20261028_s2_282.
-180 evaluate.py unchanged (only the condition list is swapped in memory; label-similarity columns blanked because
sentence-transformers is not installed). Pooled R/P/F1 at +-1/2/5 s, short-segment recall, frames/min, tokens,
paired bootstrap over videos (2,000 resamples, seed 20261027, same as -239).
"""
import sys, csv, types, random
from pathlib import Path
E = Path("experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net"); sys.path.insert(0, str(E))
import evaluate as ev, numpy as np
RUN, A, B = "20261028_s2_282", "m1_n8_b0", "m2_n8_b0"
ev.conditions = lambda: [B, A]
ev.embed = lambda texts: np.zeros((len(texts), 4))
ev.per_video(types.SimpleNamespace(run=RUN, videos=None, runner=None, reader="gemini"))
def rows(run, cond):
    out = {}
    for f in sorted((E / "runs" / run / "metrics" / "per_video").glob("*.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r["cond"] == cond and r["reader"] == "gemini": out[f.stem] = r
    return out
S = lambda R, vs, c: sum(int(R[v][c]) for v in vs)
def prf(R, vs, t):
    tp, fp, fn = S(R, vs, f"tp_{t}"), S(R, vs, f"fp_{t}"), S(R, vs, f"fn_{t}")
    return tp / (tp + fp), tp / (tp + fn), 2 * tp / (2 * tp + fp + fn)
res = {f"{B} (10/28 재실행)": rows(RUN, B), f"{A} (개선)": rows(RUN, A), f"{B} (10/26 원본)": rows("20261027_v1", B)}
lines = []
for k, R in res.items():
    vs = sorted(R); mi = sum(float(R[v]["minutes"]) for v in vs)
    cells = " ".join(f"±{t}s P={prf(R,vs,t)[0]:.3f} R={prf(R,vs,t)[1]:.3f} F1={prf(R,vs,t)[2]:.3f}" for t in (1, 2, 5))
    lines.append(f"{k}: videos={len(vs)} frames/min={S(R,vs,'frames')/mi:.1f} calls={S(R,vs,'calls')} failed={S(R,vs,'failed')} tokens={S(R,vs,'tokens')} short_R={S(R,vs,'short_tp')/S(R,vs,'short_n'):.3f} {cells}")
X, Y = res[f"{A} (개선)"], res[f"{B} (10/28 재실행)"]; vids = sorted(X); rnd = random.Random(20261027)
sr = lambda R, vs: S(R, vs, "short_tp") / S(R, vs, "short_n")
stats = {"dF1_5": lambda R, vs: prf(R, vs, 5)[2], "dR_5": lambda R, vs: prf(R, vs, 5)[1], "dF1_2": lambda R, vs: prf(R, vs, 2)[2],
         "dF1_1": lambda R, vs: prf(R, vs, 1)[2], "dShortR": sr, "dTokens": lambda R, vs: S(R, vs, "tokens")}
boot = {k: [] for k in stats}
for _ in range(2000):
    s_ = [rnd.choice(vids) for _ in vids]
    for k, f in stats.items(): boot[k].append(f(X, s_) - f(Y, s_))
for k, f in stats.items():
    b = sorted(boot[k]); lines.append(f"{A} - {B}(same day): {k} {f(X, vids) - f(Y, vids):+.4g} [{b[50]:+.4g}, {b[1949]:+.4g}]")
print("\n".join(lines)); Path(__file__).with_name("results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
