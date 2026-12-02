"""469 보고서 그림 두 개를 runs/v2_judge/results.json에서 그린다(모델 호출 없음).
  python report/make_figures.py   → report/figures/fig_premise.svg, fig_loop.svg"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "tools/reports"))
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from benchmark_style import COLORS, FIGSIZE, SERIES, apply, save  # noqa: E402

R = json.loads((HERE.parent / "runs/v2_judge/results.json").read_text(encoding="utf-8"))
CFG = {v["id"]: v for v in __import__("yaml").safe_load((HERE.parent / "config.yaml").read_text(encoding="utf-8"))["videos"]}
VIDS = R["videos"]
NAME = {v: f"{CFG[v]['dish']} {v[5:11]}" for v in VIDS}
apply()

# 그림 2: 원본(3회 평균) vs 변형 4개, 영상별
fig, ax = plt.subplots(figsize=FIGSIZE["full"])
y = np.arange(len(VIDS))
var = [("head30", "앞 30%"), ("mid30", "가운데 30%"), ("tail30", "뒤 30%"), ("nocook", "조리 제거")]
for k, (w, lab) in enumerate(var):
    xs = [R["per_video"][v][w]["completeness_mean"] for v in VIDS]
    ax.scatter(xs, y + (k - 1.5) * 0.08, s=14, color=SERIES[1:][k % 4], label=lab, zorder=2)
full = [R["per_video"][v]["read3"]["completeness_mean"] for v in VIDS]
ax.scatter(full, y, s=40, color=COLORS["primary"], marker="D", label="원본(3회 평균)", zorder=3)
ax.set_yticks(y, [NAME[v] for v in VIDS])
ax.set_xlabel("완결성 점수 (0~100, 판정 claude-sonnet-5-5)")
ax.set_xlim(0, 100)
ax.invert_yaxis()
ax.legend(fontsize=7, loc="lower right", ncol=2)
save(fig, HERE / "figures/fig_premise")

# 그림 3: 루프 전 → 후, 영상별(3회 평균)
fig, axs = plt.subplots(1, 2, figsize=FIGSIZE["full"], sharey=True)
for ax, (b, a, title) in zip(axs, (("loop1_before", "loop1_after", "루프 1판"), ("td2_before", "td2_after", "루프 2판(위에서 아래로)"))):
    for i, v in enumerate(VIDS):
        x0, x1 = R["per_video"][v][b]["completeness_mean"], R["per_video"][v][a]["completeness_mean"]
        c = COLORS["primary"] if x1 > x0 else (COLORS["accent"] if x1 < x0 else COLORS["baseline"])
        ax.plot([x0, x1], [i, i], color=c, lw=1.5)
        ax.scatter([x0], [i], s=14, color=COLORS["baseline"], zorder=3)
        ax.scatter([x1], [i], s=20, color=c, zorder=3)
    q = R["q2_loop"][f"{b}->{a}"]
    ax.set_xlabel(f"{title}  Δ {q['delta_mean']:+.2f} ({q['ci95'][0]:+.1f}~{q['ci95'][1]:+.1f})", fontsize=8)
    ax.set_xlim(35, 65)
axs[0].set_yticks(range(len(VIDS)), [NAME[v] for v in VIDS])
axs[0].invert_yaxis()
save(fig, HERE / "figures/fig_loop")
print("ok")
