"""그림 1: 사람끼리 값과 대조 둘(전이 보존, 단계 생존). results.json에서 그린다. 모델 호출 없음."""
import json, pathlib, sys
ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parents[2] / "tools" / "reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

bs.apply()
M = json.loads((ME / "results.json").read_text(encoding="utf-8"))["summary"]["main"]
kinds = [("human", "사람끼리"), ("ten", "10초마다 자르기"), ("whole", "영상 전체 한 단계")]
mets = [("trans_rate", "전이 보존(주된 값)"), ("surv_rate", "단계 생존")]
fig, axes = plt.subplots(1, 2, figsize=bs.FIGSIZE["full"])
for ax, (k, title) in zip(axes, mets):
    vals = [M[kd][k]["mean_clip"] for kd, _ in kinds]
    lo = [M[kd][k]["mean_clip"] - M[kd][k]["ci95_clip"][0] for kd, _ in kinds]
    hi = [M[kd][k]["ci95_clip"][1] - M[kd][k]["mean_clip"] for kd, _ in kinds]
    colors = [bs.COLORS["primary"], bs.COLORS["baseline"], bs.COLORS["baseline"]]
    ax.bar([n for _, n in kinds], vals, color=colors, yerr=[lo, hi], capsize=3, width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.3f}", ha="center", fontsize=8)
    ax.set_ylim(0, 1); ax.set_title(title); ax.grid(axis="x", visible=False)
    ax.tick_params(axis="x", labelsize=8)
bs.save(fig, ME / "report" / "figures" / "values.svg")
