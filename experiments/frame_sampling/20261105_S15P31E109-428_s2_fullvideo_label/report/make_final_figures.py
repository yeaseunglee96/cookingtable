"""S15P31E109-428 최종 보고서(final.md) 그림(모델 호출 0). 실행: python report/make_final_figures.py
입력: report/final_data.json(final_data.py), runs/test/lex/{summary.csv, verdict.json, s14.json}, selections/test/
그림: figures/final_select.svg(보낸 초 예시), final_safety.svg(안전 프레임 간격별 상한), final_interval.svg(간격별 실제 판독),
      final_timeline.svg(시간축 예시). S1 비교는 기존 fig_s1.svg를 쓴다.
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
sys.path.insert(0, str(HERE))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

FIG = HERE / "report" / "figures"
RUN = HERE / "runs" / "test"
D = json.loads((HERE / "report" / "final_data.json").read_text(encoding="utf-8"))
bs.apply()
plt.rcParams["axes.unicode_minus"] = False
PURPLE, GREY, BLUE, ORANGE = "#8050b9", "#6b7378", "#3a6ea5", "#d9822b"
GROUP_KO = {"add": "넣기", "transfer": "옮기기", "place": "놓기·담기", "cut": "자르기", "tear": "찢기·깨기", "press": "누르기·짜기",
            "mix": "섞기", "cook": "익히기", "heat": "데우기", "wash": "씻기", "clean": "닦기·치우기", "drain": "물 빼기", "peel": "껍질·손질",
            "coat": "옷 입히기", "shape": "모양 잡기·싸기", "lid": "뚜껑", "turn": "뒤집기", "show": "보여 주기", "idle": "멈춤·대기",
            "check": "확인·맛보기", "broad": "넓은 동사", "기타": "기타"}
PALETTE = ["#6250d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#3a6ea5"]


def fig_select(lo=30, hi=90):
    """같은 60초 구간에서 조건마다 어떤 초를 보내는지."""
    t = D["timeline"]
    key = "af9cbb996106"
    s1 = [p for p in t["s1"] if lo <= p < hi]
    gtb = [s for s, _, _, _ in t["gt"][1:] if lo <= s < hi]
    rows = [("1초마다", "U1"), ("4초마다", "U4"), ("8초마다", "U8"), ("S1 지점 + 8초마다", "S1_r8_m0_8"),
            ("S1 지점 + 중간점", "S1_r8_m0_mid"), ("S1 지점 ±1초 + 8초마다", "S1_r8_m1_8")]
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows) + 1, per_row=0.42, extra=0.9))
    for x in gtb:
        ax.axvline(x, color="#cfc8d6", lw=6, zorder=0)
    for y, (lab, cond) in enumerate(rows[::-1]):
        sel = json.loads((HERE / "selections" / "test" / f"{cond}.json").read_text(encoding="utf-8"))[key]
        xs = [s for s in sel if lo <= s < hi]
        ax.scatter(xs, [y] * len(xs), marker="|", s=110, lw=1.6, color=PURPLE if "S1" in lab else GREY, zorder=3)
        ax.text(hi + 1, y, f"{len(xs)}장", va="center", fontsize=8, color=bs.COLORS["ink"])
    for p in s1:
        ax.axvline(p, color=ORANGE, lw=1, ls="--", zorder=1)
    ax.set_yticks(range(len(rows)), [lab for lab, _ in rows[::-1]], fontsize=8)
    ax.set_xlim(lo - 1, hi + 6); ax.set_xlabel(f"영상 시각(초), 클립 {key}")
    ax.legend(handles=[Patch(color="#cfc8d6", label="정답 경계"), plt.Line2D([], [], color=ORANGE, ls="--", label="S1 지점")],
              loc="upper center", bbox_to_anchor=(0.45, -0.22), ncol=2, fontsize=8)
    bs.save(fig, FIG / "final_select.svg")


def fig_safety():
    """완벽한 판독기를 가정한 상한: 사진 비율 대 경계 시각 F1, 사진 비율 대 짧은 구간 놓침."""
    s = D["safety"]
    uni = [f"일정 {k}초" for k in (2, 4, 6, 8, 10, 15)]
    s1 = [f"S1 + {k}초" for k in (4, 6, 8, 10, 15)]
    fig, axes = plt.subplots(1, 2, figsize=(bs.FIGSIZE["full"][0], bs.FIGSIZE["full"][1] * 0.95))
    for ax, key, title in ((axes[0], "time", "경계 시각 F1 ±1초 (상한)"), (axes[1], "short_miss", "사진 없는 4초 미만 구간 비율")):
        for names, col, lab in ((uni, GREY, "일정 간격"), (s1, PURPLE, "S1 지점 + 안전 프레임")):
            xs = [100 * s[n]["frames"] for n in names]; ys = [s[n][key] for n in names]
            ax.plot(xs, ys, "o-", color=col, lw=2, ms=4, label=lab)
            for n, x, y in zip(names, xs, ys):
                ax.annotate(n.split()[-1], (x, y), textcoords="offset points", xytext=(4, 4), fontsize=7, color=col)
        m = s["S1 + 중간점"]
        ax.scatter([100 * m["frames"]], [m[key]], marker="D", color=ORANGE, s=30, zorder=4, label="S1 지점 + 중간점")
        ax.set_title(title, fontsize=10); ax.set_xlabel("보낸 사진 (%)")
    axes[0].legend(fontsize=7, loc="lower right")
    bs.save(fig, FIG / "final_safety.svg")


def fig_interval():
    s = {r["cond"]: r for r in csv.DictReader((RUN / "lex" / "summary.csv").open(encoding="utf-8"))}
    v = json.loads((RUN / "lex" / "verdict.json").read_text(encoding="utf-8"))
    tm = {"U1": 0.482, "U2": 0.473, "U3": 0.445, "U4": 0.391, "U5": 0.300, "U6": 0.236, "U8": 0.212, "U10": 0.166}  # 경계 시각 F1(사후, final_data와 같은 계산)
    ks = [1, 2, 3, 4, 5, 6, 8, 10]
    fig, axes = plt.subplots(1, 3, figsize=(bs.FIGSIZE["full"][0], bs.FIGSIZE["full"][1] * 0.85))
    for ax, key, col, title in ((axes[0], "stage", "stage_match", "단계 일치율"), (axes[1], "short_verb", "short_verb_recall", "짧은 구간 재현율"),
                                (axes[2], None, None, "경계 시각 F1 ±1초")):
        if key:
            base = float(s["U1"][col]); ys = [float(s[f"U{k}"][col]) for k in ks]
            lo = [0] + [ys[i] - (base + v[f"U{k} - U1"][key]["ci95"][0]) for i, k in enumerate(ks) if k > 1]
            hi = [0] + [(base + v[f"U{k} - U1"][key]["ci95"][1]) - ys[i] for i, k in enumerate(ks) if k > 1]
            ax.errorbar(ks, ys, yerr=[lo, hi], fmt="o-", color=PURPLE, ecolor="#cfc8d6", lw=2, ms=4, capsize=2)
        else:
            base = tm["U1"]; ax.plot(ks, [tm[f"U{k}"] for k in ks], "o-", color=PURPLE, lw=2, ms=4)
        ax.axhline(base, color="#b9b2c0", lw=1, ls="--")
        ax.set_xticks(ks, [str(k) for k in ks], fontsize=7); ax.set_xlabel("사진 간격(초)"); ax.set_title(title, fontsize=10)
    axes[0].set_ylim(0.30, 0.52); axes[1].set_ylim(0.10, 0.45); axes[2].set_ylim(0.0, 0.55)
    bs.save(fig, FIG / "final_interval.svg")


def fig_timeline(lo=0, hi=150):
    t = D["timeline"]
    rows = [("정답", None), ("1초마다", "U1"), ("8초마다", "U8"), ("같은 장수 일정 간격", "UC_r8_m0_8"), ("S1 지점 + 8초마다", "S1_r8_m0_8")]
    segs = {"정답": t["gt"], **{lab: t["rows"][c]["runs"] for lab, c in rows[1:]}}
    dur = {}
    for lab in segs:
        for s, e, g, _ in segs[lab]:
            if e > lo and s < hi:
                dur[g] = dur.get(g, 0) + min(e, hi) - max(s, lo)
    top = [g for g, _ in sorted(dur.items(), key=lambda x: -x[1]) if g not in ("기타", "broad")][:len(PALETTE)]
    col = {g: PALETTE[i] for i, g in enumerate(top)}
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows), per_row=0.55, extra=1.4))
    for y, (lab, cond) in enumerate(rows[::-1]):
        for s, e, g, _ in segs[lab]:
            if e <= lo or s >= hi:
                continue
            c = col.get(g, "#d9d7d0" if g == "broad" else "#b4b2a9")
            ax.broken_barh([(max(s, lo), min(e, hi) - max(s, lo))], (y - 0.35, 0.7), facecolors=c, edgecolor="white", lw=0.8)
        if cond:
            sent = [x for x in t["rows"][cond]["sent"] if lo <= x < hi]
            ax.scatter(sent, [y + 0.45] * len(sent), marker="v", s=8, color=bs.COLORS["ink"], zorder=3)
    for p in t["s1"]:
        if lo <= p < hi:
            ax.axvline(p, color=ORANGE, lw=0.8, ls="--", zorder=0)
    ax.set_yticks(range(len(rows)), [lab for lab, _ in rows[::-1]], fontsize=8)
    ax.set_xlim(lo, hi); ax.set_ylim(-0.6, len(rows) - 0.1); ax.set_xlabel("영상 시각(초) · ▼ 보낸 사진 · 주황 점선 S1 지점")
    handles = [Patch(color=col[g], label=GROUP_KO.get(g, g)) for g in top] + [Patch(color="#d9d7d0", label="넓은 동사"), Patch(color="#b4b2a9", label="기타")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=5, fontsize=7)
    bs.save(fig, FIG / "final_timeline.svg")


if __name__ == "__main__":
    fig_select(); fig_safety(); fig_interval(); fig_timeline()
