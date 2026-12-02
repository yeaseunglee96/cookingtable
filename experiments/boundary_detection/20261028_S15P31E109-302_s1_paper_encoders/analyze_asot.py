"""ASOT 그림·표: runs/asot_v2 + runs/enc_v2 → report/figures/delta_asot, report/data/asot_deltas.csv. 모델 호출 없음."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analyze_enc import DATA, ENC_KO, FIG, HERE, bs

DEC_KO = {"kts": "KTS", "wc3": "창 변화 3초", "asotk8": "ASOT K8", "asotk16": "ASOT K16", "asotk8p15": "ASOT K8 순서 사전"}


def main():
    bs.apply()
    d = pd.concat([pd.read_csv(HERE / "runs/enc_v2/deltas.csv"), pd.read_csv(HERE / "runs/asot_v2/deltas.csv")])
    d = d[d.method.str.contains("__")].copy()
    d[["enc", "dec"]] = d.method.str.split("__", expand=True)
    d = d[d.dec.isin(DEC_KO)]
    d.to_csv(DATA / "asot_deltas.csv", index=False, encoding="utf-8-sig")

    import matplotlib.pyplot as plt
    x = d[(d.metric == "F1") & (d.budget == 4) & (d.tol == 3) & d.dec.isin(["kts", "wc3", "asotk8"])]
    encs = list(ENC_KO)
    decs = ["kts", "wc3", "asotk8"]
    fig, axes = plt.subplots(1, 2, figsize=bs.fig_height(len(encs) * 3, per_row=0.2, extra=1.2), sharey=True)
    for ax, b, name in zip(axes, "AB", ("A 사람 검수 16편", "B 회사 시트 13편")):
        for j, dec in enumerate(decs):
            r = x[(x.bench == b) & (x.dec == dec)].set_index("enc").reindex(encs)
            y = np.arange(len(encs)) * 4 + j
            ax.barh(y, r.delta, height=0.85, color=bs.SERIES[j], label=DEC_KO[dec],
                    xerr=[r.delta - r.ci_lo, r.ci_hi - r.delta], error_kw=dict(lw=0.8, capsize=2))
        ax.axvline(0, color=bs.COLORS["ink"], lw=0.8)
        ax.set_yticks(np.arange(len(encs)) * 4 + 1, [ENC_KO[e] for e in encs], fontsize=8)
        ax.set_title(name, fontsize=8.5)
        ax.grid(axis="y", visible=False)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=7.5, loc="upper center", ncol=3, frameon=False)
    fig.subplots_adjust(top=0.86)
    fig.supxlabel("Gemma · KTS 대비 F1 차이 (분당 4개, ±3초) · 막대 끝선 95% 구간", fontsize=7.5)
    bs.save(fig, FIG / "delta_asot")
    print(x.pivot_table(index=["bench", "enc"], columns="dec", values="delta").round(3))


if __name__ == "__main__":
    main()
