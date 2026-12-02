"""S15P31E109-345 보고서 그림을 runs/의 실제 결과에서 다시 계산해 그린다. 모델 호출 없음.

- report/figures/cost_consistency.svg: 판독 방식마다 영상 1분당 입력 토큰(실측) 대 같은 방식 2회끼리 초 단위 동사 묶음 일치율
- report/figures/shorts_length.svg: 쇼츠 구간 규칙의 평균 구간 길이 대 판독 2회끼리 경계 ±2초 F1(개발 10편 6쌍 평균, 미관측 11편)
실행: python make_figures.py
"""
import itertools
import json
import pathlib
import random
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from evaluate import SEED, summary  # noqa: E402
from evaluate_v4 import FAMILY  # noqa: E402
import s4_rules  # noqa: E402

OUT = HERE / "report" / "figures"
PROTOCOLS = [  # (이름, 같은 방식 실행들, 선정 파일)
    ("v4 (9장)", ["v4-a", "v4-c", "v4-d"], "selection.json"),
    ("v4-lean (9장)", ["v4l-a", "v4l-b"], "selection.json"),
    ("lean + 18장 (채택)", ["v4lb18-a", "v4lb18-b", "v4lb18-c", "v4lb18-d"], "selection.json"),
    ("lean + S1 적응형", ["s3-adapt_kts6_l10_m2_s3-r3", "s3-adapt_kts6_l10_m2_s3-r4"], "selection.json"),
    ("작업 영역 잘라내기", ["v4r-a", "v4r-b"], "selection.json"),
    ("2×2 격자", ["v4p-a", "v4p-b"], "selection.json"),
    ("호출당 36장", ["v4b36-a", "v4b36-b"], "selection.json"),
]


def load(run: str, sel: str) -> list:
    clips = json.loads((HERE / sel).read_text(encoding="utf-8"))
    return [json.loads((HERE / "runs" / run / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8")) for c in clips]


def fam_agree(ra: list, rb: list) -> float:
    vals = []
    for x, y in zip(ra, rb):
        n = min(len(x), len(y))
        vals += [FAMILY.get(x[t].get("verb")) == FAMILY.get(y[t].get("verb")) for t in range(n)]
    return float(np.mean(vals))


def tokens_per_min(run: str, sel: str) -> float:
    clips = json.loads((HERE / sel).read_text(encoding="utf-8"))
    summ = json.loads((HERE / "runs" / run / "summary.json").read_text(encoding="utf-8"))
    return sum(s.get("input_tokens", 0) for s in summ) / (sum(c["duration_s"] for c in clips) / 60)


def cost_figure() -> list:
    rows = []
    for name, runs, sel in PROTOCOLS:
        labs = {r: load(r, sel) for r in runs}
        ag = [fam_agree(labs[a], labs[b]) for a, b in itertools.combinations(runs, 2)]
        tk = [tokens_per_min(r, sel) for r in runs]
        rows.append({"name": name, "agree": float(np.mean(ag)), "agree_min": min(ag), "agree_max": max(ag),
                     "tokens_per_min": float(np.mean(tk))})
    bs.apply()
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    for r in rows:
        main = r["name"].endswith("(채택)")
        c = bs.COLORS["primary"] if main else bs.COLORS["baseline"]
        ax.errorbar(r["tokens_per_min"] / 1e4, r["agree"], yerr=[[r["agree"] - r["agree_min"]], [r["agree_max"] - r["agree"]]],
                    fmt="o", color=c, ms=6 if main else 4.5, capsize=2, lw=0.8)
        ax.annotate(r["name"], (r["tokens_per_min"] / 1e4, r["agree"]), xytext=(5, 4), textcoords="offset points",
                    fontsize=7.5, color=bs.COLORS["ink"])
    ax.set_xlabel("영상 1분당 입력 토큰 (만, 실측)")
    ax.set_ylabel("같은 방식 2회끼리 일치율 (초 단위 동사 묶음)")
    ax.set_xlim(0, max(r["tokens_per_min"] for r in rows) / 1e4 * 1.25)
    fig.tight_layout()
    fig.savefig(OUT / "cost_consistency.svg")
    plt.close(fig)
    return rows


def shorts_points(runs: list, sel: str, absorb: tuple) -> list:
    clips = json.loads((HERE / sel).read_text(encoding="utf-8"))
    durations = [c["duration_s"] for c in clips]
    labs = {r: load(r, sel) for r in runs}
    s4_rules.ABSORB = absorb
    pts = []
    for min_s in (3, 5, 8, 12, 20):
        f1, lens = [], []
        for a, b in itertools.combinations(runs, 2):
            sa = [s4_rules.segments(s4_rules.keyseq(x, "family"), min_s) for x in labs[a]]
            sb = [s4_rules.segments(s4_rules.keyseq(x, "family"), min_s) for x in labs[b]]
            ea = [[float(s[0]) for s in x[1:]] for x in sa]
            eb = [[float(s[0]) for s in x[1:]] for x in sb]
            f1.append(summary(list(zip(eb, ea)), durations, random.Random(SEED))["tol_2"]["f1"])
            lens.append(sum(durations) / sum(map(len, sa)))
        pts.append({"min_s": min_s, "mean_len_s": float(np.mean(lens)), "f1": float(np.mean(f1))})
    s4_rules.ABSORB = ("rest",)
    return pts


def shorts_figure() -> dict:
    dev = ["v4lb18-a", "v4lb18-b", "v4lb18-c", "v4lb18-d"]
    ho = ["ho2-a", "ho2-b"]
    series = {
        "개발 10편 · 기존 규칙": shorts_points(dev, "selection.json", ("rest",)),
        "개발 10편 · 옮기기 흡수": shorts_points(dev, "selection.json", ("rest", "move")),
        "미관측 11편 · 기존 규칙": shorts_points(ho, "selection_heldout2.json", ("rest",)),
        "미관측 11편 · 옮기기 흡수": shorts_points(ho, "selection_heldout2.json", ("rest", "move")),
    }
    bs.apply()
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    style = {"개발 10편 · 기존 규칙": (bs.COLORS["baseline"], "-"), "개발 10편 · 옮기기 흡수": (bs.COLORS["primary"], "-"),
             "미관측 11편 · 기존 규칙": (bs.COLORS["baseline"], "--"), "미관측 11편 · 옮기기 흡수": (bs.COLORS["primary"], "--")}
    for name, pts in series.items():
        c, ls = style[name]
        ax.plot([p["mean_len_s"] for p in pts], [p["f1"] for p in pts], ls, marker="o", ms=3.5, color=c, lw=1.2, label=name)
    ax.set_xlabel("평균 구간 길이 (초)")
    ax.set_ylabel("판독 2회끼리 구간 경계 F1 (±2초)")
    ax.legend(fontsize=7.5, frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "shorts_length.svg")
    plt.close(fig)
    return series


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = {"cost_consistency": cost_figure(), "shorts_length": shorts_figure()}
    (HERE / "report" / "figures" / "figure_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in data["cost_consistency"]:
        print(f"{r['name']:18s} tokens/min {r['tokens_per_min']:8.0f}  agree {r['agree']:.3f} ({r['agree_min']:.3f}-{r['agree_max']:.3f})")
    for k, pts in data["shorts_length"].items():
        print(k, [(round(p["mean_len_s"]), round(p["f1"], 3)) for p in pts])


if __name__ == "__main__":
    main()
