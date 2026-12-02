"""Static figures (PNG + SVG) for the Korean S1 behaviour report -> report/figures/.

Uses the team chart style (S15P31E109/tools/reports/benchmark_style.py, read-only import).
Timelines keep the review style used in discussion: blue candidate lines (solid = within
±3 s of an answer, dashed = not), red X = answer with no candidate within ±3 s, faint answer
guides; answer ticks are coloured by event type (palette without blue/red).

    python tools/make_report_figures.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parents[1]
REPO = Path(r"C:\Users\SSAFY\projects\S15P31E109")
sys.path.insert(0, str(REPO / "tools" / "reports"))
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tools"))
import benchmark_style as bs  # noqa: E402
from style_analysis import answer_sets  # noqa: E402

FIG = HERE / "report" / "figures"
DATA = HERE / "report" / "data"
STYLE = HERE / "results" / "style"
BLUE, RED, INK, GUIDE = "#2a78d6", "#e34948", "#242b2f", "#c3c2b7"

EVENT_KO = {"add solid": "재료 투입", "add liquid": "액체 투입", "add seasoning": "양념·소량 투입",
            "stir/mix": "젓기·섞기 시작", "flip/shake": "뒤집기·흔들기", "leave to cook": "그대로 익히기",
            "heat/prep": "불·예열", "serve/clear": "담기·웍 정리", "other": "기타"}
EVENT_COL = {"add solid": "#6250d6", "add liquid": "#eb6834", "add seasoning": "#1baf7a", "stir/mix": "#eda100",
             "flip/shake": "#e87ba4", "leave to cook": "#008300", "heat/prep": "#888780", "serve/clear": INK,
             "other": "#b4b2a9"}
FAM_KO = {"Baseline/control": "균일 간격\n(우연 수준)", "Pixel motion": "픽셀 움직임", "Colour/texture statistics": "색·질감 통계",
          "CLIP embedding": "CLIP 임베딩", "Gemma embedding": "Gemma 임베딩"}
FAMS = list(FAM_KO)


def read_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fig_density():
    rows = sorted(read_csv(DATA / "label_density.csv"), key=lambda r: float(r["per_min"]))
    fig, ax = plt.subplots(figsize=(6.3, 2.8))
    col = {"coarse (<2.5/min)": "#9aa3a8", "medium (2.5-4/min)": "#3a6ea5", "fine (>=4/min)": "#08715b"}
    x = np.arange(len(rows))
    ax.bar(x, [float(r["per_min"]) for r in rows], color=[col[r["group"]] for r in rows], width=0.7)
    sh = [(i, int(r["sheet_boundaries"]) / float(r["minutes"])) for i, r in enumerate(rows) if r["sheet_boundaries"]]
    ax.scatter([i for i, _ in sh], [v for _, v in sh], marker="D", s=16, color="#d9822b", zorder=3, label="스프레드시트 정답")
    ax.axhline(4, color=INK, lw=0.8, ls="--")
    ax.text(-0.4, 4.2, "후보 예산 4개/분", ha="left", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(x, [r["dish"] for r in rows], rotation=90, fontsize=6.5)
    ax.set_ylabel("분당 경계 수")
    ax.set_title("영상별 정답 경계 밀도 (Dataset 32편)")
    ax.legend(handles=[Patch(color=col[k], label=k.replace("coarse", "성김").replace("medium", "중간").replace("fine", "촘촘"))
                       for k in col] + [Line2D([], [], marker="D", ls="", color="#d9822b", label="스프레드시트 정답 (13편)")],
              loc="upper left", bbox_to_anchor=(0.0, 1.0), ncol=1, fontsize=7, handlelength=1.2, borderaxespad=0.2)
    ax.set_ylim(0, 17)
    ax.grid(axis="x", visible=False)
    bs.save(fig, FIG / "fig1_label_density")
    plt.close(fig)


def fig_heatmap():
    d = json.loads((STYLE.parent / "style" / "heatmap_families.json").read_text(encoding="utf-8"))
    rows = [("add solid",), ("add liquid",), ("add seasoning",), ("stir/mix",), ("flip/shake",), ("leave to cook",),
            ("heat/prep",), ("serve/clear",), None, ("first 20 s", "영상 앞 20초"), ("middle", "중간"),
            ("last 20 s", "영상 끝 20초"), None, ("clustered (<3 s to next answer)", "다른 경계와 3초 이내"),
            ("isolated (>=3 s)", "떨어진 경계"), None, ("all", "전체")]
    short = ["균일\n(우연)", "픽셀\n움직임", "색·질감\n통계", "CLIP\n임베딩", "Gemma\n임베딩"]
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 5.8), gridspec_kw={"wspace": 0.12})
    for p, (ax, (key, title)) in enumerate(zip(axes, [("dataset", "Dataset 정답 (32편, 419개)"),
                                                      ("sheet", "스프레드시트 정답 (13편, 410개)")])):
        S = d["sets"][key]
        labels, mat, ns = [], [], []
        for r in rows:
            if r is None:
                labels.append(""); mat.append([np.nan] * 5); ns.append(None); continue
            k = r[0]; labels.append(r[1] if len(r) > 1 else EVENT_KO[k]); n = S["n"].get(k, 0); ns.append(n)
            mat.append([S["cells"][k].get(f) if (S["cells"].get(k) and n >= 5) else np.nan for f in FAMS])
        m = np.array(mat, dtype=float)
        ax.imshow(np.ma.masked_invalid(m), cmap="Blues", vmin=0, vmax=1, aspect="auto")
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                v = m[i, j]
                if not np.isnan(v):
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7, color="white" if v > 0.6 else INK)
                elif labels[i] and ns[i] is not None:
                    ax.text(j, i, "–", ha="center", va="center", fontsize=7, color="#9aa3a8")
            if labels[i] and ns[i] is not None:
                ax.text(4.62, i, f"n={ns[i]}", ha="left", va="center", fontsize=6.5, color="#7a8288")
        ax.set_xlim(-0.5, 5.3)
        ax.set_xticks(range(5), short, fontsize=7)
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(labels)), labels if p == 0 else [""] * len(labels), fontsize=7.5)
        ax.set_title(title, fontsize=9, pad=30)
        ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
    fig.text(0.01, 0.005, "값: 정답 경계 ±3초 안에 후보가 있는 비율 (분당 4개 예산). 계열 값은 구성 방법 평균. 사건 5개 미만은 '–'.",
             fontsize=7, color=INK)
    bs.save(fig, FIG / "fig2_event_family_heatmap")
    plt.close(fig)


def fig_far():
    rows = read_csv(DATA / "far_by_family.csv")
    keys = [("during add solid", "재료 투입 구간 (긴 '넣고 볶기' 단계 포함)"), ("during add seasoning", "양념·마무리 구간"),
            ("during stir/mix", "젓기 구간"), ("during leave to cook", "그대로 익히기 구간"),
            ("during serve/clear", "담기·웍 정리 구간"), ("during heat/prep", "불·예열 구간")]
    cols = ["#6250d6", "#1baf7a", "#eda100", "#008300", INK, "#888780"]
    fig, ax = plt.subplots(figsize=(6.3, 3.2))
    y = np.arange(len(rows))
    left = np.zeros(len(rows))
    for (k, lab), c in zip(keys, cols):
        vals = np.array([float(r[k]) * float(r["far_share"]) for r in rows])
        ax.barh(y, vals, left=left, color=c, height=0.6, label=lab)
        left += vals
    for i, r in enumerate(rows):
        ax.text(left[i] + 0.005, i, f"{float(r['far_share']):.0%}", va="center", fontsize=7.5)
    ax.set_yticks(y, [FAM_KO[r["family"]].replace("\n", " ") for r in rows])
    ax.set_xlabel("어느 정답과도 5초 이상 떨어진 후보의 비율 (분당 4개)")
    ax.set_xlim(0, 0.65)
    ax.set_title("정답과 떨어진 후보는 어느 조리 단계에 찍히는가")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.25), fontsize=6.5, ncol=3)
    ax.grid(axis="y", visible=False)
    bs.save(fig, FIG / "fig3_far_candidates")
    plt.close(fig)


def fig_within():
    w = json.loads((DATA / "within_family.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 3.6), gridspec_kw={"width_ratios": [1.15, 1]})
    g = sorted(w["gemma"], key=lambda r: r["catch3_dataset"])
    ax = axes[0]
    y = np.arange(len(g))
    ax.barh(y - 0.18, [r["catch3_dataset"] for r in g], height=0.34, color="#08715b", label="Dataset")
    ax.barh(y + 0.18, [r["catch3_sheet"] for r in g], height=0.34, color="#d9822b", label="스프레드시트")
    ax.set_yticks(y, [r["name"].replace("Gemma · ", "") for r in g], fontsize=7)
    ax.set_xlim(0, 1.0); ax.set_xlabel("±3초 포착률")
    ax.set_title("Gemma 특징, 분할 방식별")
    ax.legend(loc="lower right"); ax.grid(axis="y", visible=False)
    a = sorted(w["gemma_input_ablation"], key=lambda r: r["full_fp32_f1@5"])
    ax = axes[1]
    y = np.arange(len(a))
    for i, r in enumerate(a):
        ax.plot([r["crop_bf16_f1@5"], r["full_fp32_f1@5"]], [i, i], color=GUIDE, lw=1.5, zorder=1)
    ax.scatter([r["crop_bf16_f1@5"] for r in a], y, s=18, color="#9aa3a8", label="조리 영역 crop, bf16", zorder=2)
    ax.scatter([r["full_fp32_f1@5"] for r in a], y, s=18, color="#08715b", label="전체 화면 원본 해상도, FP32", zorder=3)
    ax.set_yticks(y, [r["name"].replace("Gemma · ", "") for r in a], fontsize=7)
    ax.set_xlabel("F1 (±5초, Dataset)")
    ax.set_title("Gemma 입력 방식")
    ax.legend(loc="upper left", fontsize=6.5); ax.grid(axis="y", visible=False)
    fig.tight_layout()
    bs.save(fig, FIG / "fig7_within_family")
    plt.close(fig)


XCOL = "#eb6834"  # miss marker, as in the review figures


def _ranks():
    R = read_csv(DATA / "ranking_4min.csv")
    ds = {r["method_id"]: i for i, r in enumerate(R, 1)}
    sh = {r["method_id"]: i for i, r in enumerate(sorted(R, key=lambda r: -float(r["sh12_f1@5"])), 1)}
    return R, ds, sh


def _timeline_panel(ax, gt, rows, dur, ref_label, tol=5.0):
    """Review format: black answer ticks, blue candidates (solid matched / dashed not), orange X = missed answer.

    rows: list of (name, rank_text, candidates). Matching is one-to-one within +-tol (s1bench.evaluate.match).
    """
    from s1bench.evaluate import match
    n = len(rows) + 1
    for t in gt:
        ax.plot([t, t], [0.15, n - 1.05], color=GUIDE, lw=0.6, alpha=0.7, zorder=0)
        ax.plot([t, t], [n - 1 + 0.18, n - 1 + 0.82], color="black", lw=1.8, solid_capstyle="butt", zorder=2)
    ax.text(-dur * 0.015, n - 0.5, ref_label, ha="right", va="center", fontsize=7.5, fontweight="bold")
    for i, (name, rank_text, c) in enumerate(rows):
        y = n - 2 - i
        m = match(gt, c, tol)
        hit = {q["candidate_s"] for q in m["matches"]}
        tp = m["found"]
        P = tp / len(c) if c else 0
        R = tp / len(gt) if gt else 0
        F = 2 * tp / (len(gt) + len(c)) if gt or c else 0
        ax.plot([0, dur], [y + 0.02, y + 0.02], color="#e1e0d9", lw=0.6, zorder=0)
        for u in c:
            ok = u in hit
            ax.plot([u, u], [y + 0.2, y + 0.8], color=BLUE, lw=1.5, ls="-" if ok else (0, (1.6, 1.4)),
                    alpha=1 if ok else 0.65, zorder=2)
        for g in m["missed_s"]:
            ax.scatter([g], [y + 0.5], marker="x", s=20, color=XCOL, linewidths=1.3, zorder=3)
        ax.text(-dur * 0.015, y + 0.62, name, ha="right", va="center", fontsize=7)
        ax.text(-dur * 0.015, y + 0.3, f"{rank_text}P {P:.2f} · R {R:.2f} · F1 {F:.3f}", ha="right", va="center",
                fontsize=6.5, color="#52514e")
    ax.set_xlim(0, dur)
    ax.set_ylim(0, n)
    ticks = np.arange(0, dur + 1, 60)
    ax.set_xticks(ticks, [f"{int(t // 60)}:00" for t in ticks], fontsize=7)
    ax.set_yticks([])
    ax.grid(False)
    for sp in ("left", "right", "top"):
        ax.spines[sp].set_visible(False)


def _legend(fig, y):
    handles = [Line2D([], [], color="black", lw=1.8, label="정답 경계"),
               Line2D([], [], color=BLUE, lw=1.5, label="후보, ±5초 일대일 매칭"),
               Line2D([], [], color=BLUE, lw=1.5, ls=(0, (1.6, 1.4)), alpha=0.65, label="후보, 매칭 안 됨"),
               Line2D([], [], marker="x", ls="", color=XCOL, label="놓친 정답"),
               Line2D([], [], color=GUIDE, lw=0.8, label="정답 위치 보조선")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.55, y), ncol=5, fontsize=6.5, frameon=False)


def fig_timelines():
    """Section 7 examples: five representative methods, Dataset rank shown as #k."""
    d = json.loads((STYLE / "timeline_examples.json").read_text(encoding="utf-8"))
    _, ds_rank, _ = _ranks()
    A = answer_sets()
    for k, v in enumerate(d["videos"], start=1):
        ref = "sheet" if v["ref"] == "Spreadsheet" else "dataset"
        gt = [t for t, _, _ in A[v["id"]][ref]]
        rows = [(name, f"#{ds_rank[mid]} · ", v["rows"][i]["c"]) for i, (mid, name) in enumerate(d["methods"])]
        fig, ax = plt.subplots(figsize=(6.3, 0.46 * (len(rows) + 1) + 0.7))
        label = "스프레드시트" if ref == "sheet" else "Dataset"
        _timeline_panel(ax, gt, rows, v["dur"], f"{label} 정답 ({len(gt)})")
        ax.set_title(f"{v['title']} · {v['id']} · {v['dur']:.0f}초", fontsize=9)
        _legend(fig, 0.0)
        bs.save(fig, FIG / f"fig{3 + k}_timeline_{k}")
        plt.close(fig)


def fig_ranking():
    R, _, sh_rank = _ranks()
    col = {"Gemma embedding": "#08715b", "CLIP embedding": "#3a6ea5", "Colour/texture statistics": "#d9822b",
           "Pixel motion": "#8a5a9e", "Baseline/control": "#9aa3a8"}
    fig, ax = plt.subplots(figsize=(6.3, 0.165 * len(R) + 1.1))
    y = np.arange(len(R))[::-1]
    ax.barh(y, [float(r["ds_f1@5"]) for r in R], color=[col[r["features"]] for r in R], height=0.68)
    ax.scatter([float(r["sh12_f1@5"]) for r in R], y, marker="D", s=9, color=INK, zorder=3)
    for yy, r in zip(y, R):
        ax.text(float(r["ds_f1@5"]) + 0.004, yy, f"{float(r['ds_f1@5']):.3f}", va="center", fontsize=5.6, color=INK)
    ax.set_yticks(y, [f"{i}. {r['name']}" for i, r in enumerate(R, 1)], fontsize=5.8)
    ax.set_xlim(0, 0.8)
    ax.set_xlabel("F1 (±5초 일대일 매칭, 분당 4개)")
    ax.set_title("S1 방법 벤치마크 순위 (Dataset F1 기준)")
    ax.grid(axis="y", visible=False)
    names = [("Gemma 임베딩", "Gemma embedding"), ("CLIP 임베딩", "CLIP embedding"), ("색·질감 통계", "Colour/texture statistics"),
             ("픽셀 움직임", "Pixel motion"), ("기준선", "Baseline/control")]
    handles = [Patch(color=col[k], label=lab) for lab, k in names]
    handles.append(Line2D([], [], marker="D", ls="", color=INK, markersize=3.5, label="스프레드시트 F1 (12편)"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.4, -0.045), ncol=3, fontsize=6.5)
    bs.save(fig, FIG / "fig8_ranking")
    plt.close(fig)


def fig_best_worst():
    """Top 6 on spreadsheet answers (12 videos, 필라프3 excluded): each method's best and worst video."""
    from s1bench.evaluate import match
    R, _, sh_rank = _ranks()
    top = sorted(R, key=lambda r: -float(r["sh12_f1@5"]))[:6]
    A = answer_sets()
    pil3 = "sha256-e65db103d9c6"
    recs = {vid: json.loads((HERE / "results/unified/candidates" / f"{vid}.json").read_text(encoding="utf-8"))
            for vid, v in A.items() if v["sheet"] and vid != pil3}
    title = {r["video_id"]: r["sheet"] for r in read_csv(HERE / "references/spreadsheet/manifest.csv") if r["video_id"]}
    tags = {}
    for r in top:
        f1 = {}
        for vid, rec in recs.items():
            gt = [t for t, _, _ in A[vid]["sheet"]]
            c = rec["methods"][r["method_id"]]["4"]
            f1[vid] = 2 * match(gt, c, 5.0)["found"] / (len(gt) + len(c))
        best, worst = max(f1, key=f1.get), min(f1, key=f1.get)
        tags.setdefault(best, set()).add(("best", r["name"]))
        tags.setdefault(worst, set()).add(("worst", r["name"]))
    order = sorted(tags, key=lambda v: (not any(t == "best" for t, _ in tags[v]), title[v]))
    for old in FIG.glob("fig9_*"):
        old.unlink()
    for k, vid in enumerate(order, start=1):
        gt = [t for t, _, _ in A[vid]["sheet"]]
        rows = [(r["name"], f"#{sh_rank[r['method_id']]} · ", recs[vid]["methods"][r["method_id"]]["4"]) for r in top]
        fig, ax = plt.subplots(figsize=(6.3, 0.46 * (len(rows) + 1) + 0.7))
        _timeline_panel(ax, gt, rows, A[vid]["dur"], f"스프레드시트 정답 ({len(gt)})")
        b = sorted(nm for t, nm in tags[vid] if t == "best")
        w = sorted(nm for t, nm in tags[vid] if t == "worst")
        parts = []
        if b:
            parts.append("최고: " + ", ".join(b))
        if w:
            parts.append("최저: 상위 6개 모두" if len(w) == len(top) else "최저: " + ", ".join(w))
        ax.set_title(f"{title[vid]} · {A[vid]['dur']:.0f}초 — " + "; ".join(parts), fontsize=8.5)
        _legend(fig, 0.0)
        bs.save(fig, FIG / f"fig9_{k}_top6_{'best' if b else 'worst'}")
        plt.close(fig)


def main():
    bs.apply()
    FIG.mkdir(parents=True, exist_ok=True)
    fig_density(); fig_heatmap(); fig_far(); fig_within(); fig_timelines(); fig_ranking(); fig_best_worst()
    print("figures ->", FIG)


if __name__ == "__main__":
    main()
