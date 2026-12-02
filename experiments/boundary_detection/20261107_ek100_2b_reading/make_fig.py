"""잠금 35편 주 점수 막대그림 → README_figures/locked.svg (호출 없음)"""
import json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "reports"))
import benchmark_style as bs  # noqa: E402
R = {}
for f in ("final", "final27", "final_ctx", "final_app", "final_r3", "final_r6", "final_train", "final_train3", "final_train7", "final_train9"):
    R.update(json.loads((HERE / "runs" / f"locked_{f}.json").read_text(encoding="utf-8"))["results"])
names = {"lfuse:b120f": "Luna 120장 1초", "lfuse:luna_e3": "Luna 3초로 솎음", "lfuse:luna_r3": "Luna 3초 장면으로 판독", "lfuse:luna_r6": "Luna 6초 장면으로 판독", "lfuse:q27_e3": "27B 3초", "lfuse:t1ep2_e3": "2B 추가 학습(EK Luna 라벨)", "lfuse:t3ep2_e3": "2B 시각+언어 LoRA(3사이클)", "lfuse:t6ep1_e1": "2B 1초 학생(7사이클)", "lfuse:t7ep1_e3": "27B 학생(9사이클)", "lfuse:t2ep2_e3": "2B 추가 학습(EK 사람 주석)", "lfuse:lora_h8": "2B LoRA 앞 라벨",
         "lfuse:lora_e3": "2B LoRA 3초", "lfuse:sonnet_app": "앱 Sonnet 격자", "lfuse:base_e3": "2B base 3초", "lfuse:lora_w32": "2B LoRA 32장 창",
         "base": "S1만(출발점)", "lfuse:lora_e1": "2B LoRA 1초", "lfuse:base_h8": "2B base 앞 라벨", "lfuse:base_w32": "2B base 32장 창"}
bs.apply()
labels = [names[k] for k in names]; vals = [R[k]["main"] for k in names]
fig, ax = bs.bar_compare(labels, vals, highlight=("Luna 120장 1초", "2B 1초 학생(7사이클)", "S1만(출발점)"), xlabel="주 점수 (action·object F1 ±2초 평균, 잠금 35편)",
                         size="full")
ax.set_xlim(0.55, 0.635)
ax.axvline(R["base"]["main"], color=bs.COLORS["ink"], lw=0.8, ls="--")
fig.set_size_inches(*bs.fig_height(len(labels)))
bs.save(fig, HERE / "README_figures" / "locked.svg")
print("ok")
