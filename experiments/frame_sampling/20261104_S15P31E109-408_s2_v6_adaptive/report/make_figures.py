"""S15P31E109-408 보고서 그림(모델 호출 0). 실행: python report/make_figures.py
그림: figures/fig_cost.svg(조건별 F1과 토큰), figures/fig_effects.svg(사전 등록 비교와 사후 비교의 차이·95% 구간)
"""
import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

FIG = HERE / "report" / "figures"
SC = HERE / "runs" / "test" / "score"
bs.apply()
plt.rcParams["axes.unicode_minus"] = False
NAME = {"U1": "1초 간격", "U2": "2초 간격", "U3": "3초 간격", "I3a2": "변화 집중", "UI3a2": "같은 장수 간격", "UI3a2F": "같은 장수 간격 + 변화 채우기"}
COL = {"U1": "#6b7378", "U2": "#3a6ea5", "U3": "#3a6ea5", "I3a2": "#d9822b", "UI3a2": "#3a6ea5", "UI3a2F": "#8a5a9e"}


def fig_cost():
    f1 = {r["cond"]: float(r["F1_3s"]) for r in csv.DictReader((SC / "summary.csv").open(encoding="utf-8")) if r["rule"] == "k=정답 수"}
    tok = {r["cond"]: int(r["input_tokens_per_min"]) for r in csv.DictReader((SC / "cost.csv").open(encoding="utf-8"))}
    tok["UI3a2F"] = tok["UI3a2"]
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    off = {"UI3a2": (8, -14), "UI3a2F": (8, 6), "I3a2": (8, -4)}
    for nm in NAME:
        ax.scatter([tok[nm] / 1000], [f1[nm]], s=46, color=COL[nm], zorder=3)
        ax.annotate(f"{NAME[nm]} {f1[nm]:.3f}", (tok[nm] / 1000, f1[nm]), textcoords="offset points", xytext=off.get(nm, (8, 4)), fontsize=8)
    ax.set_xlabel("영상 1분당 입력 토큰 (천)"); ax.set_ylabel("F1 (±3초, 경계 수 = 정답 수)")
    ax.set_xlim(0, 21); ax.set_ylim(0.48, 0.58)
    bs.save(fig, FIG / "fig_cost.svg")


def fig_effects():
    v = json.loads((SC / "verdict.json").read_text(encoding="utf-8"))
    ph = (HERE / "report" / "posthoc.txt").read_text(encoding="utf-8")
    rows = [("H1 변화 집중 - 같은 장수 간격", v["H1 I3a2F-UI3a2"]), ("H2a 2초 - 1초", v["H2a U2-U1"]), ("H2b 3초 - 1초", v["H2b U3-U1"]),
            ("보조: 채우기 효과", v["보조 UI3a2F-UI3a2(채우기 효과)"]), ("보조: 위치 효과", v["보조 I3a2F-UI3a2F(배분 효과)"])]
    for lab, key in (("사후: 같은 장수 간격(22.5%) - 3초", "UI3a2 − U3"), ("사후: 3초 - 2초", "U3 − U2")):
        m = re.search(re.escape(key) + r".*?차이 (-?[\d.]+), 95% 구간 (-?[\d.]+) ~ (-?[\d.]+)", ph)
        rows.append((lab, dict(diff=float(m[1]), ci95=[float(m[2]), float(m[3])])))
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows), per_row=0.42, extra=1.0))
    for y, (lab, r) in enumerate(rows[::-1]):
        c = "#8050b9" if lab.startswith("H") else "#6b7378"
        ax.plot(r["ci95"], [y, y], color=c, lw=2, zorder=2)
        ax.scatter([r["diff"]], [y], color=c, s=30, zorder=3)
        ax.text(r["ci95"][1] + 0.003, y, f"{r['diff']:+.3f} ({r['ci95'][0]:+.3f} ~ {r['ci95'][1]:+.3f})", va="center", fontsize=7.5)
    ax.axvline(0, color=bs.COLORS["grid"], lw=1); ax.axvline(-0.03, color="#b9b2c0", lw=1, ls="--"); ax.axvline(0.03, color="#b9b2c0", lw=1, ls="--")
    ax.set_yticks(range(len(rows)), [lab for lab, _ in rows[::-1]], fontsize=8)
    ax.set_xlim(-0.07, 0.13); ax.set_xlabel("F1 차이 (±3초) · 점선 = 실용 기준 ±0.03")
    bs.save(fig, FIG / "fig_effects.svg")


if __name__ == "__main__":
    fig_cost(); fig_effects()
