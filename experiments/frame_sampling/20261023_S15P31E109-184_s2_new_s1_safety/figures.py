"""Figures for S15P31E109-184 from runs/<run>/results.csv.

    python experiments/frame_sampling/20261023_S15P31E109-184_s2_new_s1_safety/figures.py --run 20261023_v1
"""
import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
import benchmark_style as bs  # noqa: E402

NAMES = {"none": "S1 없음", "lab": "색 신호(Lab) 분당 4", "lab8": "색 신호(Lab) 분당 8", "ivn": "IVN 분당 4",
         "ivn8": "IVN 분당 8", "tcn": "TCN (모진성)", "truth": "완벽한 S1 (상한)"}
COLOR = {"none": bs.COLORS["baseline"], "lab": "#b9c0c4", "lab8": "#6f787d", "ivn": "#9fb8d6", "ivn8": "#3a6ea5",
         "tcn": bs.COLORS["primary"], "truth": bs.COLORS["accent"]}


def frontier(points):
    """Points no other point beats on both cost (lower) and recall (higher), sorted by cost."""
    keep = [p for p in points if not any(q[0] <= p[0] and q[1] >= p[1] and q != p for q in points)]
    return sorted(set(keep))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = HERE / "runs" / ap.parse_args().run
    rows = list(csv.DictReader(open(run / "results.csv", encoding="utf-8")))
    bs.apply()
    for set_name, srcs in [("ivn9", ["none", "lab", "lab8", "ivn", "ivn8", "tcn", "truth"]), ("all15", ["none", "tcn", "truth"])]:
        fig, ax = bs.plt.subplots(figsize=bs.FIGSIZE["full"])
        for s in srcs:
            pts = [(float(r["frames_per_min"]), float(r["recall_5"])) for r in rows if r["set"] == set_name and r["s1"] == s]
            f = frontier(pts)
            ax.plot([p[0] for p in f], [p[1] * 100 for p in f], marker="o", ms=3.5, lw=2 if s == "tcn" else 1.2,
                    color=COLOR[s], label=NAMES[s], ls="--" if s == "truth" else "-")
        ax.set_xlabel("판독 프레임 수 (분당)")
        ax.set_ylabel("재현율 (±5초, %)")
        ax.set_xlim(12, 46)
        ax.legend(loc="lower right", fontsize=7.5, ncol=2 if set_name == "ivn9" else 1)
        bs.save(fig, run / f"frontier_{set_name}")
    print("wrote figures to", run)


if __name__ == "__main__":
    main()
