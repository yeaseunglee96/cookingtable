"""1일차 형식 실패율·창당 생성 시간 그림. 입력은 runs/day1_summary.json."""
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

HERE = pathlib.Path(__file__).parent
d = {r["run"]: r for r in json.loads((HERE.parent / "runs" / "day1_summary.json").read_text(encoding="utf-8"))}
names = [("pod_08b", "0.8B"), ("pod_2b", "2B")]
bs.apply()
fig, (a, b) = plt.subplots(1, 2, figsize=bs.FIGSIZE["full"])
fail = [d[k]["failed_windows"] / d[k]["windows"] * 100 for k, _ in names]
a.bar([n for _, n in names], fail, color=[bs.COLORS["baseline"], bs.COLORS["primary"]])
for i, v in enumerate(fail):
    a.text(i, v + 1, f"{v:.1f}%", ha="center", fontsize=8)
a.set_ylabel("형식 실패 창 (%)"); a.set_ylim(0, 50)
x = range(len(names))
p50 = [d[k]["window_gen_s"]["p50"] for k, _ in names]; p95 = [d[k]["window_gen_s"]["p95"] for k, _ in names]
b.bar([i - .18 for i in x], p50, .36, color=bs.COLORS["primary"], label="p50")
b.bar([i + .18 for i in x], p95, .36, color=bs.COLORS["baseline"], label="p95")
b.set_xticks(list(x)); b.set_xticklabels([n for _, n in names])
b.set_ylabel("창당 생성 시간 (초, 재시도 포함)"); b.legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(HERE / "figures" / "fail_and_time.svg")
print("저장", HERE / "figures" / "fail_and_time.svg")
