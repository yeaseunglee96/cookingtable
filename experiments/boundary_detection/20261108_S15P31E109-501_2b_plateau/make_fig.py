"""501 그림(호출 없음): 개발 9갈래 막대 → README_figures/dev.svg, 잠금 막대 → README_figures/locked.svg"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "reports"))
import benchmark_style as bs  # noqa: E402

bs.apply()
dev = json.loads((HERE / "final_501.json").read_text(encoding="utf-8"))["dev_all"]
dev["d1_e1"] = 0.5783
names = {"a0_e3": "a0 대조(448px)", "a1_e3": "a1 대상 가중 3", "a2_e3": "a2 대상 고르기 보조", "a3_e3": "a3 a1+a2+r128",
         "b1_e3": "b1 판독만 640px", "b2_e3": "b2 640px 학습", "c2_e3": "c2 640px 4바퀴", "c3_e1": "c3 b2를 1초로 판독",
         "c1_e1": "c1 1초 학생 640px", "d1_e1": "d1 대상 640+행위 448"}
labels = [names[k] for k in names]; vals = [dev[k] for k in names]
fig, ax = bs.bar_compare(labels, vals, highlight=("c1 1초 학생 640px", "b2 640px 학습", "a0 대조(448px)"), xlabel="개발 23편 주 점수", size="full")
ax.set_xlim(0.55, 0.585)
ax.axvline(0.5615, color=bs.COLORS["ink"], lw=0.8, ls="--")
fig.set_size_inches(*bs.fig_height(len(labels)))
bs.save(fig, HERE / "README_figures" / "dev.svg")

R = {}
for f in ("final_501", "final_501d"):
    R.update(json.loads((HERE / "runs" / f"locked_{f}.json").read_text(encoding="utf-8"))["results"])
ln = {"lfuse:b120f": "Luna 1초 120장", "lfuse:luna_r3": "Luna 3초 판독", "lfuse:b2_e3": "b2 640px 학습", "lfuse:t4ep4_e3": "499 3초 학생(448px)",
      "lfuse:t6ep1_e1": "499 1초 학생(448px)", "lfuse:d1_e1": "d1 대상 640+행위 448", "lfuse:c1_e1": "c1 1초 학생 640px", "base": "S1만"}
labels = [ln[k] for k in ln]; vals = [R[k]["main"] for k in ln]
fig, ax = bs.bar_compare(labels, vals, highlight=("Luna 1초 120장", "c1 1초 학생 640px", "S1만"), xlabel="잠금 35편 주 점수", size="full")
ax.set_xlim(0.57, 0.63)
ax.axvline(R["lfuse:t4ep4_e3"]["main"], color=bs.COLORS["ink"], lw=0.8, ls="--")
fig.set_size_inches(*bs.fig_height(len(labels)))
bs.save(fig, HERE / "README_figures" / "locked.svg")
print("ok")
