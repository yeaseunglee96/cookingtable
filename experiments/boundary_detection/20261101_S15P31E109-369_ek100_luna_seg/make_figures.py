"""S15P31E109-369: 비용(영상 1분당 입력 토큰)과 ±2초 F1 그림. 저장된 채점 JSON만 읽는다(모델 호출 없음).
실행: python make_figures.py  → report/figures/cost_f1_robotable.svg, cost_f1_ek_heldout.svg (+png)
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
from benchmark_style import COLORS, apply, save  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

NAMES = {"b18w640": "낱장 18장 640px(기준)", "b36w448": "낱장 36장 448px", "b72w448": "낱장 72장 448px",
         "g3x3c320b36": "3×3 격자 36초", "g3x3c320b72": "3×3 격자 72초", "g4x4c240b64": "4×4 격자 64초",
         "g4x4c240b128": "4×4 격자 128초", "g4x4c240b256": "4×4 격자 256초", "g5x5c192b200": "5×5 격자 200초",
         "g4x4c240b64e2": "4×4 격자 0.5fps"}


def points(files, prefix, key):
    pts = {}
    for f in files:
        for r in json.load(open(HERE / "runs" / f, encoding="utf-8")):
            name = r["run"].removeprefix(prefix)
            if name in NAMES and r["cost"] and key in r["scores"]:
                pts[name] = (r["cost"]["input_per_min"], r["scores"][key]["2"]["f1"], r["scores"][key]["2"]["random_f1_mean"])
    return pts


def draw(pts, s1, title, out, hl):
    apply()
    fig, ax = plt.subplots(figsize=(6.3, 3.6))
    for n, (c, f, rnd) in pts.items():
        hot = n in hl
        ax.scatter(c / 1000, f, s=40 if hot else 20, color=COLORS["primary"] if hot else COLORS["baseline"], zorder=3)
        if hot:  # 겹침을 피하려고 강조한 조건만 이름을 적는다(나머지는 README 표)
            ax.annotate(NAMES[n], (c / 1000, f), xytext=(4, -11), textcoords="offset points", fontsize=7.5)
    if s1 is not None:
        ax.axhline(s1, color=COLORS["accent"], lw=1, ls="--")
        ax.text(ax.get_xlim()[1], s1, " S1 CLIP(토큰 0)", va="bottom", ha="right", fontsize=7.5, color=COLORS["accent"])
    ax.set_xlabel("영상 1분당 입력 토큰(천)")
    ax.set_ylabel("경계 F1 (±2초)")
    ax.set_title(title, fontsize=9)
    save(fig, HERE / "report" / "figures" / out)


def main():
    rt = points(["eval_robotable_wave1.json", "eval_robotable_wave2.json", "eval_robotable_wave3.json"], "rt_", "core/min1/gt_company")
    draw(rt, 0.488, "회사 정답 15편(고정 화각): core 규칙", "cost_f1_robotable", {"b18w640", "b72w448", "g4x4c240b128"})
    ho = points(["eval_heldout_final.json"], "ho_", "object/min1/gt_action")
    s1 = json.load(open(HERE / "runs" / "eval_heldout_final.json", encoding="utf-8"))
    s1v = next(r["scores"]["boundary/min1/gt_action"]["2"]["f1"] for r in s1 if r["run"].startswith("s1_"))
    draw(ho, s1v, "EPIC-KITCHENS-100 확인 12편(머리 착용): 대상 경계", "cost_f1_ek_heldout", {"b18w640", "b36w448"})


if __name__ == "__main__":
    main()
