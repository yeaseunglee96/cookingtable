"""S15P31E109-399 보고서 그림·사례 수치(모델 호출 0). 실행: python report/make_figures.py
그림: figures/fig_test.svg(test 결과), fig_oracle.svg(test 오라클), fig_grid.svg(dev 12칸), fig_timeline.svg(test 예시 클립)
사례: figures/cases.json(test에서 S1 주변 판독이 놓치고 균등 간격 대조군은 맞힌 정답 경계의 원인 분류)
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "tools/reports"))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from coverage import load_clips, observed  # noqa: E402
from analysis_d import keep, segs_of, bounds_from_segs, match_boundaries  # noqa: E402

FIG = HERE / "report" / "figures"
bs.apply()
C = dict(full="#6b7378", s1="#d9822b", uni="#3a6ea5", hy="#08715b")


def fig_test():
    rows = list(csv.DictReader((HERE / "runs/test/compare.csv").open(encoding="utf-8")))
    names = ["1fps 전체 판독", "S1 주변 판독", "균등 간격 대조군 A", "혼합 판독", "균등 간격 대조군 B"]
    cols = [C["full"], C["s1"], C["uni"], C["hy"], C["uni"]]
    mets = [("recall_gt", "경계 재현율"), ("F1cm", "F1 (경계 수 보정)"), ("F1raw", "F1 (보정 없음)"), ("short_recall", "짧은 구간 재현율")]
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    w = 0.16
    for i, (r, nm, c) in enumerate(zip(rows, names, cols)):
        xs = [j + (i - 2) * w for j in range(len(mets))]
        vs = [float(r[m]) for m, _ in mets]
        ax.bar(xs, vs, w * 0.9, color=c, alpha=0.55 if i == 4 else 1, label=f"{nm} ({float(r['frames_pct']):.0f}%)")
        for x, v in zip(xs, vs):
            ax.text(x, v + 0.01, f"{v:.2f}", ha="center", fontsize=7, rotation=90)
    ax.set_xticks(range(len(mets)), [n for _, n in mets])
    ax.set_ylim(0, 1.08); ax.set_ylabel("값 (±3초 일대일 매칭)")
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=7.5)
    bs.save(fig, FIG / "fig_test.svg")


def fig_grid():
    rows = [r for r in csv.DictReader((HERE / "runs/analysis_i/grid_12.csv").open(encoding="utf-8")) if r["margin"].startswith("±")]
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows), per_row=0.26, extra=1.0))
    for y, r in enumerate(rows[::-1]):
        s, u = float(r["S1_F1cm"]), float(r["U_F1cm"])
        ax.plot([s, u], [y, y], color=bs.COLORS["grid"], lw=2.5, zorder=1)
        ax.scatter([u], [y], color=C["uni"], s=28, zorder=3, label="균등 간격 대조군" if y == 0 else None)
        ax.scatter([s], [y], color=C["s1"], s=28, zorder=3, label="S1 주변 판독" if y == 0 else None)
    ax.set_yticks(range(len(rows)), [f"{r['margin']} · 안전 {r['safety']} · 사진 {float(r['S1_frames_pct']):.0f}%" for r in rows[::-1]], fontsize=7.5)
    ax.set_xlabel("F1 (경계 수 보정, ±3초)")
    ax.legend(loc="lower right")
    bs.save(fig, FIG / "fig_grid.svg")


def fig_oracle():
    rows = {r["condition"]: r for r in csv.DictReader((HERE / "runs/test/oracle_compare.csv").open(encoding="utf-8"))}
    order = [("S1 주변 판독", C["s1"], 1), ("균등 간격 대조군 A", C["uni"], 1), ("오라클 같은 장수", "#8a5a9e", 1),
             ("오라클 같은 규칙", "#8a5a9e", 0.55), ("오라클 같은 규칙의 균등 간격", C["uni"], 0.55), ("1fps 전체 판독", C["full"], 1)]
    mets = [("recall", "경계 재현율"), ("F1cm", "F1 (경계 수 보정)"), ("F1raw", "F1 (보정 없음)"), ("short", "짧은 구간 재현율")]
    fig, ax = plt.subplots(figsize=bs.FIGSIZE["full"])
    w = 0.13
    for i, (nm, c, al) in enumerate(order):
        r = rows[nm]
        xs = [j + (i - 2.5) * w for j in range(len(mets))]
        vs = [float(r[m]) for m, _ in mets]
        ax.bar(xs, vs, w * 0.9, color=c, alpha=al, label=f"{nm} ({float(r['frames_pct']):.0f}%)")
        for x, v in zip(xs, vs):
            ax.text(x, v + 0.01, f"{v:.2f}", ha="center", fontsize=7, rotation=90)
    ax.set_xticks(range(len(mets)), [n for _, n in mets])
    ax.set_ylim(0, 1.1); ax.set_ylabel("값 (±3초 일대일 매칭)")
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=7.5)
    bs.save(fig, FIG / "fig_oracle.svg")


def cases():
    clips = {c["key"]: c for c in load_clips() if c["split"] == "test"}
    sel = {nm: json.loads((HERE / f"selections/test/{nm}.json").read_text()) for nm in ("S1m3_10", "U_S1m3_10")}
    out = dict(both_hit=0, s1_only=0, uni_only=0, both_miss=0, uni_only_unobserved=0, uni_only_observed=0, examples=[])
    per_clip = []
    for k, c in sorted(clips.items()):
        gt = [b for b, _ in c["gt"] if keep(b, c)]
        lab = {b: l for b, l in c["gt"]}
        hit = {}
        for nm in sel:
            p = bounds_from_segs(segs_of(HERE / f"runs/test/{k}/480p_b64_{nm}/segments.json"), c)
            hit[nm] = {g for _, g in match_boundaries(p, gt, 3)}
        lost = 0
        for b in gt:
            a, u = b in hit["S1m3_10"], b in hit["U_S1m3_10"]
            key = "both_hit" if a and u else "s1_only" if a else "uni_only" if u else "both_miss"
            out[key] += 1
            if key == "uni_only":
                obs = observed(b, set(sel["S1m3_10"][k]), 3)
                out["uni_only_observed" if obs else "uni_only_unobserved"] += 1
                lost += 1
                if len(out["examples"]) < 40:
                    prev = max((s for s, _, _ in c["segs"] if s < b), default=0.0)
                    out["examples"].append(dict(clip=k, t=b, label=lab.get(b, ""), observed=obs,
                                                prev_len=round(b - prev, 1)))
        per_clip.append((lost, k))
    out["worst_clip"] = max(per_clip)[1]
    (FIG / "cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in out.items() if k != "examples"})
    return clips, out["worst_clip"]


def fig_timeline(clips, k):
    c = clips[k]
    gt = [b for b, _ in c["gt"] if keep(b, c)]
    rows = []
    for nm, title in (("full", "1fps 전체 판독"), ("S1m3_10", "S1 주변 판독"), ("U_S1m3_10", "균등 간격 대조군 A")):
        rows.append((title, bounds_from_segs(segs_of(HERE / f"runs/test/{k}/480p_b64_{nm}/segments.json"), c)))
    fig, ax = bs.timeline(gt, rows, c["n"], tol=3)
    bs.save(fig, FIG / "fig_timeline.svg")
    print("timeline clip", k)


if __name__ == "__main__":
    fig_test(); fig_grid(); fig_oracle()
    clips, worst = cases()
    fig_timeline(clips, sys.argv[1] if len(sys.argv) > 1 else worst)
