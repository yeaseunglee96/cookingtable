"""보고서 그림·표: runs/<run> → report/figures, report/data. 모델 호출 없음.

  python analyze.py --run ai100_v2
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/reports"))
import benchmark_style as bs  # noqa: E402

ENC302 = ROOT / "experiments/boundary_detection/20261028_S15P31E109-302_s1_paper_encoders/runs"
FIG, DATA = HERE / "report/figures", HERE / "report/data"
ENC_KO = {"gemma": "Gemma", "ivn": "IVN", "pecore": "PE-Core", "gemma+ivn+pecore": "Gemma + IVN + PE-Core"}
DEC_KO = {"kts": "KTS", "wc2": "창 변화 2초", "wc3": "창 변화 3초"}
HYP = {"gemma+ivn+pecore__wc3": "H1", "ivn__wc2": "H2"}


def label(m):
    if m == "uniform":
        return "균일 간격"
    enc, dec = m.split("__")
    return f"{HYP[m] + ' ' if m in HYP else ''}{ENC_KO[enc]} · {DEC_KO[dec]}"


def main(run):
    import matplotlib.pyplot as plt
    bs.apply()
    FIG.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    R = HERE / "runs" / run
    m = pd.read_csv(R / "metrics.csv")
    d = pd.read_csv(R / "deltas.csv")

    # 1) 기준 대비 차이(분당 4개, ±3초 / ±1초 / ±5초)
    for tol in (3, 1, 5):
        t = d[(d.metric == "F1") & (d.budget == 4) & (d.tol == tol)].copy()
        t["label"] = t.method.map(label)
        t = t.sort_values("delta")
        fig, ax = plt.subplots(figsize=bs.fig_height(len(t), per_row=0.3, extra=1.0))
        colors = [bs.COLORS["primary"] if c == "앞섬" else (bs.COLORS["accent"] if c == "뒤짐" else bs.COLORS["baseline"]) for c in t.claim]
        y = np.arange(len(t))
        ax.barh(y, t.delta, color=colors, height=0.6, xerr=[t.delta - t.lo, t.hi - t.delta], error_kw=dict(lw=0.8, capsize=2))
        ax.axvline(0, color=bs.COLORS["ink"], lw=0.8)
        ax.set_yticks(y, t.label, fontsize=7.5)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel(f"Gemma · KTS 대비 F1 차이 (분당 4개, ±{tol}초) · 초록 앞섬, 주황 뒤짐, 회색 차이 확인 안 됨, 선은 95% 구간", fontsize=7.5)
        bs.save(fig, FIG / f"delta_F1_4_{tol}")

    # 2) 허용 오차별 F1(분당 4개): 기준·H1·H2·균일
    sel = ["gemma__kts", "gemma+ivn+pecore__wc3", "ivn__wc2", "uniform"]
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    for meth, col in zip(sel, (bs.COLORS["ink"], bs.SERIES[0], bs.SERIES[2], bs.COLORS["baseline"])):
        x = m[(m.method == meth) & (m.budget == 4)].sort_values("tol")
        ax.plot(x.tol, x.F1, marker="o", color=col, label="Gemma · KTS (기준)" if meth == "gemma__kts" else label(meth))
    ax.set_xlabel("허용 오차(초)")
    ax.set_ylabel("F1 (분당 4개)")
    ax.legend(fontsize=7.5, frameon=False)
    bs.save(fig, FIG / "f1_by_tolerance")

    # 3) 표: 주·보조 지표 차이, 절대 점수
    d.to_csv(DATA / "deltas.csv", index=False, encoding="utf-8-sig")
    piv = m[m.tol.isin([1, 3, 5])].pivot_table(index="method", columns=["budget", "tol"], values="F1")
    piv.columns = [f"F1_b{b}_t{t}" for b, t in piv.columns]
    piv.round(4).to_csv(DATA / "f1_table.csv", encoding="utf-8-sig")

    # 4) -302(A·B)와 이번(AI100) 비교: 같은 두 후보의 분당 4개 ±3초 차이
    rows = []
    for meth, src in (("gemma+ivn+pecore__wc3", "combo_v2"), ("ivn__wc2", "enc_v2")):
        p = pd.read_csv(ENC302 / src / "deltas.csv")
        for b in "AB":
            x = p[(p.bench == b) & (p.method == meth) & (p.metric == "F1") & (p.budget == 4) & (p.tol == 3)].iloc[0]
            rows.append(dict(hypothesis=HYP[meth], method=meth, data=b, delta=x.delta, lo=x.ci_lo, hi=x.ci_hi, claim=x.verdict))
        y = d[(d.method == meth) & (d.metric == "F1") & (d.budget == 4) & (d.tol == 3)].iloc[0]
        rows.append(dict(hypothesis=HYP[meth], method=meth, data="AI100", delta=y.delta, lo=y.lo, hi=y.hi, claim=y.claim))
    pd.DataFrame(rows).to_csv(DATA / "replication.csv", index=False, encoding="utf-8-sig")
    print(pd.DataFrame(rows).to_string())
    print(d[(d.metric == "F1") & (d.budget == 4) & (d.tol == 3)].to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
