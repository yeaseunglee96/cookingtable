"""S15P31E109-428 보고서 그림(모델 호출 0). 실행: python report/make_figures.py
그림: fig_interval(간격별 단계 일치율·짧은 구간 재현율, 20클립), fig_s1(S1 지점 효과, 10클립·앞 묶음 라벨 지시문). fig_cost·fig_effects(처음 지표)는 보고서에서 뺐고 함수만 남김
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

FIG = HERE / "report" / "figures"
RUN = HERE / "runs" / "test"
bs.apply()
plt.rcParams["axes.unicode_minus"] = False
COL = {"U": "#6b7378", "S1": "#8050b9", "UC": "#3a6ea5"}
OFF = {"U1": (-8, 6), "U2": (12, -16), "U3": (-6, -18), "U4": (-6, 8)}


def name(c):
    if c[0] == "U" and c[1].isdigit():
        return f"{c[1]}초마다"
    _, r, m, sf = c.split("_")
    return f"분당 {r[1:]}개 ±{m[1:]}초 + {'8초마다' if sf == '8' else '중간점'}"


def fig_cost():
    rows = {r["cond"]: r for r in csv.DictReader((RUN / "summary.csv").open(encoding="utf-8"))}
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    for c, r in rows.items():
        if c.startswith("S1"):
            u = rows["UC" + c[2:]]
            ax.plot([float(r["frames_pct"])] * 2, [float(r["emb_label"]), float(u["emb_label"])], color="#cfc8d6", lw=1.5, zorder=1)
    for c, r in rows.items():
        g = "U" if c[0] == "U" and c[1].isdigit() else c.split("_")[0]
        ax.scatter([float(r["frames_pct"])], [float(r["emb_label"])], s=40, color=COL[g], zorder=3)
        if g == "U":
            ax.annotate(f"{name(c)} {float(r['emb_label']):.3f}", (float(r["frames_pct"]), float(r["emb_label"])),
                        textcoords="offset points", xytext=OFF[c], fontsize=8, ha="right" if c == "U1" else "left")
    for g, lab in (("U", "일정 간격(1·2·3·4초마다)"), ("S1", "S1 ±마진 + 안전 프레임"), ("UC", "같은 사진 수 일정 간격")):
        ax.scatter([], [], s=40, color=COL[g], label=lab)
    ax.axhline(float(rows["U1"]["emb_label"]), color="#b9b2c0", lw=1, ls="--")
    ax.legend(fontsize=8, loc="center right", frameon=False)
    ax.set_xlabel("읽은 사진 비율 (1초마다 = 100%)"); ax.set_ylabel("정답 라벨 유사도")
    ax.set_xlim(15, 105); ax.set_ylim(0.46, 0.515)
    bs.save(fig, FIG / "fig_cost.svg")


def fig_effects():
    v = json.loads((RUN / "verdict.json").read_text(encoding="utf-8"))
    rows = []
    for k in ("U2", "U3", "U4"):
        rows.append((f"H2 {name(k)} - 1초마다", v["emb_label"][f"H2 {k}-U1"], "H"))
    for k, x in v["emb_label"].items():
        if k.startswith("H1"):
            a = k.split(" ")[1].split("-")[0]
            rows.append((f"H1 {name(a)}: S1 - 같은 수", x, "H"))
    rr = v["reread"]
    rows.append(("1초마다 재판독 - 1초마다 (5클립)", dict(diff=rr["diff"], ci95=rr["ci95"]), "R"))
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows), per_row=0.42, extra=1.0))
    for y, (lab, r, kind) in enumerate(rows[::-1]):
        c = "#8050b9" if kind == "H" else "#6b7378"
        ax.plot(r["ci95"], [y, y], color=c, lw=2, zorder=2)
        ax.scatter([r["diff"]], [y], color=c, s=30, zorder=3)
        ax.text(r["ci95"][1] + 0.003, y, f"{r['diff']:+.3f} ({r['ci95'][0]:+.3f} ~ {r['ci95'][1]:+.3f})", va="center", fontsize=7.5)
    ax.axvline(0, color=bs.COLORS["grid"], lw=1)
    for x in (-0.02, 0.02):
        ax.axvline(x, color="#b9b2c0", lw=1, ls="--")
    ax.set_yticks(range(len(rows)), [lab for lab, _, _ in rows[::-1]], fontsize=8)
    ax.set_xlim(-0.06, 0.12); ax.set_xlabel("정답 라벨 유사도 차이 · 점선 = 실질 차이 기준 ±0.02")
    bs.save(fig, FIG / "fig_effects.svg")


def fig_interval():
    v = json.loads((RUN / "lex" / "verdict.json").read_text(encoding="utf-8"))
    s = {r["cond"]: r for r in csv.DictReader((RUN / "lex" / "summary.csv").open(encoding="utf-8"))}
    ks = [1, 2, 3, 4, 5, 6, 8, 10]
    fig, axes = plt.subplots(1, 2, figsize=(bs.FIGSIZE["full"][0], bs.FIGSIZE["full"][1] * 0.9))
    for ax, key, col, title in ((axes[0], "stage", "stage_match", "단계 일치율"), (axes[1], "short_verb", "short_verb_recall", "짧은 구간(4초 미만) 재현율")):
        base = float(s["U1"][col])
        ys, lo, hi = [], [], []
        for k in ks:
            y = float(s[f"U{k}"][col])
            ys.append(y)
            if k == 1:
                lo.append(0); hi.append(0)
            else:
                ci = v[f"U{k} - U1"][key]["ci95"]
                lo.append(y - (base + ci[0])); hi.append((base + ci[1]) - y)
        ax.errorbar(ks, ys, yerr=[lo, hi], fmt="o-", color="#8050b9", ecolor="#cfc8d6", lw=2, ms=5, capsize=3)
        ax.axhline(base, color="#b9b2c0", lw=1, ls="--")
        ax.set_xticks(ks, [f"{k}초" for k in ks], fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("사진 간격")
    axes[0].set_ylim(0.30, 0.52); axes[1].set_ylim(0.10, 0.45)
    bs.save(fig, FIG / "fig_interval.svg")


def fig_s1():
    v = json.loads((RUN / "lex" / "s14.json").read_text(encoding="utf-8"))["pairs"]
    rows = [("S1 지점 + 8초마다 - 같은 장수", "S1_r8_m0_8_prev - UC_r8_m0_8_prev"),
            ("S1 지점 + 중간점 - 같은 장수", "S1_r8_m0_mid_prev - UC_r8_m0_mid_prev"),
            ("(보조) S1 지점 + 8초마다 - 8초마다", "S1_r8_m0_8_prev - U8_prev")]
    fig, axes = plt.subplots(1, 3, figsize=bs.fig_height(len(rows), per_row=0.6, extra=1.3), sharey=True)
    for ax, key, title in ((axes[0], "stage", "단계 일치율"), (axes[1], "short", "짧은 구간 재현율"), (axes[2], "time", "경계 시각 F1 ±1초")):
        for y, (lab, k) in enumerate(rows[::-1]):
            r = v[k][key]
            c = "#6b7378" if lab.startswith("(보조)") else "#8050b9"
            ax.plot(r["ci95"], [y, y], color=c, lw=2)
            ax.scatter([r["diff"]], [y], color=c, s=30, zorder=3)
        ax.axvline(0, color=bs.COLORS["grid"], lw=1)
        ax.set_title(title, fontsize=10)
    axes[0].axvline(-0.03, color="#b9b2c0", lw=1, ls="--")
    axes[0].set_yticks(range(len(rows)), [lab for lab, _ in rows[::-1]], fontsize=8)
    bs.save(fig, FIG / "fig_s1.svg")

if __name__ == "__main__":
    fig_interval(); fig_s1()
