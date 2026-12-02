"""보고서 그림·표: runs/families_v1, runs/combos_v1 → report/figures, report/data. 모델 호출 없음.

  python analyze.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/reports"))
import benchmark_style as bs  # noqa: E402

RUN, COMBO = HERE / "runs/families_v1", HERE / "runs/combos_v1"
FIG, DATA = HERE / "report/figures", HERE / "report/data"

# 이 보고서 안에서만 쓰는 계열 색(공용 FAMILY_COLORS 는 고치지 않음)
FAMILY = {
    "Gemma embedding": "Gemma embedding", "CLIP embedding": "CLIP embedding",
    "개입 감지": "#c2185b", "움직임 구조": "#8a5a9e", "통계 상태 모형": "#d9822b", "의미 상태(제로샷)": "#2a9d8f",
    "계열 융합": "#5d4037", "기존 색·움직임": "#b0a07a", "기준선": "Baseline/control",
}
for k, v in FAMILY.items():
    if v.startswith("#"):
        bs.FAMILY_COLORS[k] = v
        bs.FAMILY_KO[k] = k

NAME = {
    "N01_bgs_onset": ("배경차분 · 증가 시점", "개입 감지"), "N02_bgs_window": ("배경차분 · 창 변화", "개입 감지"),
    "N03_skin_window": ("피부색 · 창 변화", "개입 감지"), "N04_hand_window": ("YOLO 손 · 창 변화", "개입 감지"),
    "N05_hand_onset": ("YOLO 손 · 증가 시점", "개입 감지"), "N06_object_window": ("COCO 객체 · 창 변화", "개입 감지"),
    "N07_flow_window": ("광류 기술자 · 창 변화", "움직임 구조"), "N08_flow_kts": ("광류 기술자 · KTS", "움직임 구조"),
    "N09_rotation_window": ("광류 회전·발산 · 창 변화", "움직임 구조"), "N10_rhythm_window": ("젓기 리듬 · 창 변화", "움직임 구조"),
    "N11_rhythm_kts": ("젓기 리듬 · KTS", "움직임 구조"), "N12_lowlevel_kts": ("저수준 36차원 · KTS", "통계 상태 모형"),
    "N13_lowlevel_window": ("저수준 36차원 · 창 변화", "통계 상태 모형"), "N14_lowlevel_hmm": ("저수준 · HMM 상태 전환", "통계 상태 모형"),
    "N15_lowlevel_bocpd": ("저수준 · BOCPD", "통계 상태 모형"), "N16_zeroshot_window": ("CLIP 제로샷 · 창 변화", "의미 상태(제로샷)"),
    "N17_zeroshot_kts": ("CLIP 제로샷 · KTS", "의미 상태(제로샷)"), "N18_zeroshot_switch": ("CLIP 제로샷 · 상태 전환", "의미 상태(제로샷)"),
    "N19_clip_full_kts": ("CLIP 전체 프레임 · KTS", "CLIP embedding"), "N20_fusion_new": ("새 계열 순위 융합", "계열 융합"),
    "N21_fusion_all": ("새 계열 + CLIP 순위 융합", "계열 융합"),
    "ref_egemma_kts_1fps": ("Gemma · KTS (기존)", "Gemma embedding"), "ref_egemma_window_change_1fps": ("Gemma · window change (기존)", "Gemma embedding"),
    "ref_clip_kts_1fps": ("CLIP ROI · KTS (기존)", "CLIP embedding"), "ref_e109_pmsc_full_w5": ("PMSC · 5 s (기존)", "기존 색·움직임"),
    "ref_e109_lab_tw5": ("Lab colour · 5 s (기존)", "기존 색·움직임"), "ref_frame_difference_4fps": ("Frame diff · 4 fps (기존)", "기존 색·움직임"),
    "ref_optical_flow_4fps": ("Optical flow · 4 fps (기존)", "기존 색·움직임"), "ref_flowgebd_ensemble": ("FlowGEBD · combined (기존)", "기존 색·움직임"),
    "uniform_new": ("균일 간격", "기준선"),
}
EVENT_KO = {"adding": "투입", "heat": "불·예열", "stirring": "젓기·볶기", "waiting": "끓이기·익히기", "plating": "담기", "other": "기타"}


def fam_key(m):
    f = NAME[m][1]
    v = FAMILY.get(f, f)
    return f if v.startswith("#") else v


def main():
    bs.apply()
    FIG.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    m = pd.read_csv(RUN / "metrics.csv")
    pv = pd.read_csv(RUN / "per_video_b4_t3.csv")
    d = pd.read_csv(RUN / "deltas.csv")
    m = m[m.method.isin(NAME)]

    # B: 기존 후보가 있는 13편으로 맞춘 분당 4개 ±3초
    b13 = set(pv[(pv.bench == "B") & (pv.method == "ref_egemma_kts_1fps")].key)
    x = pv[(pv.bench == "B") & pv.key.isin(b13) & pv.method.isin(NAME)].groupby("method")[["tp", "pred", "gt"]].sum()
    p, r = x["tp"] / x["pred"], x["tp"] / x["gt"]
    b13f = (2 * p * r / (p + r)).rename("F1_B13")

    def col(bench, bud, tol, c):
        return m[(m.bench == bench) & (m.budget == bud) & (m.tol == tol)].set_index("method")[c]

    t = pd.DataFrame({
        "A_F1_4_3": col("A", 4, 3, "F1"), "A_F1_4_1": col("A", 4, 1, "F1"), "A_F1_4_5": col("A", 4, 5, "F1"), "A_R_8_3": col("A", 8, 3, "R"),
        "B13_F1_4_3": b13f, "B_F1_4_1": col("B", 4, 1, "F1"), "B_R_8_3": col("B", 8, 3, "R"), "B_videos": col("B", 4, 3, "videos"),
    })
    g = d[(d.baseline == "ref_egemma_kts_1fps") & (d.metric == "F1") & (d.budget == 4) & (d.tol == 3)].set_index(["bench", "method"])
    for b in "AB":
        s = g.loc[b]
        t[f"{b}_dF1_vs_gemma"] = s.delta
        t[f"{b}_ci"] = s.apply(lambda r: f"[{r.ci_lo:+.3f}, {r.ci_hi:+.3f}]", axis=1)
        t[f"{b}_verdict"] = s.verdict
    t.insert(0, "family", [NAME[k][1] for k in t.index])
    t.insert(0, "name", [NAME[k][0] for k in t.index])
    t = t.sort_values("A_F1_4_3", ascending=False)
    t.round(4).to_csv(DATA / "method_summary.csv", encoding="utf-8-sig")

    for bench, series, fname, xl in (("A", t.A_F1_4_3, "rank_A", "F1 (A 사람 검수 16편, 분당 4개, ±3초)"),
                                      ("B", t.B13_F1_4_3, "rank_B13", "F1 (B 회사 시트 13편, 분당 4개, ±3초)")):
        s = series.dropna()
        fig, ax = bs.rank_bars([NAME[k][0] for k in s.index], list(s.values), [fam_key(k) for k in s.index], xlabel=xl)
        ax.legend_.remove()
        fams = []
        for k in s.index:
            f = fam_key(k)
            if f not in fams:
                fams.append(f)
        from matplotlib.patches import Patch
        ax.legend(handles=[Patch(color=bs.FAMILY_COLORS.get(f, bs.COLORS["baseline"]), label=bs.label(f)) for f in fams],
                  loc="lower right", fontsize=7.5, ncol=1, framealpha=0.95)
        bs.save(fig, FIG / fname)

    # 사건 유형별 포착률
    e = pd.read_csv(RUN / "events.csv")
    sel = ["ref_egemma_kts_1fps", "ref_e109_pmsc_full_w5", "ref_frame_difference_4fps", "N12_lowlevel_kts", "N08_flow_kts",
           "N02_bgs_window", "N09_rotation_window", "N06_object_window", "N04_hand_window", "N16_zeroshot_window", "uniform_new"]
    cols = ["adding", "heat", "stirring", "waiting"]
    rows = []
    for b in "AB":
        pvt = e[(e.bench == b) & e.method.isin(sel)].pivot(index="method", columns="event", values="rate").reindex(sel)
        tot = e[(e.bench == b) & (e.method == "uniform_new")].set_index("event").total
        fig, ax = bs.heatmap(pvt[cols].values, [NAME[k][0] for k in sel], [f"{EVENT_KO[c]} ({tot[c]})" for c in cols],
                             note=f"{'A 사람 검수 16편' if b == 'A' else 'B 회사 시트 13편(모든 방법 공통)'} · 분당 4개 · ±3초 · 괄호는 경계 수")
        bs.save(fig, FIG / f"events_{b}")
        pv2 = pvt[cols].copy()
        pv2.insert(0, "bench", b)
        rows.append(pv2)
    pd.concat(rows).round(4).to_csv(DATA / "event_rates.csv", encoding="utf-8-sig")

    # 탐색 조합
    cd = pd.read_csv(COMBO / "deltas.csv")
    cd = cd[(cd.baseline == "ref_egemma_kts_1fps") & cd.method.str.match("C")]
    cd.to_csv(DATA / "combo_deltas.csv", index=False, encoding="utf-8-sig")
    print(t[["name", "A_F1_4_3", "B13_F1_4_3", "A_dF1_vs_gemma", "A_ci", "B_dF1_vs_gemma", "B_ci"]].round(3).to_string())


if __name__ == "__main__":
    main()
