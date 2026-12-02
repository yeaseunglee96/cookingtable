"""보고서 그림·표: runs/enc_v1 → report/figures, report/data. 모델 호출 없음."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/reports"))
import benchmark_style as bs  # noqa: E402

RUN = HERE / "runs/enc_v2"
FIG, DATA = HERE / "report/figures", HERE / "report/data"
ENC_KO = {"gemma": "Gemma", "ivn": "InternVideo-Next", "siglip2": "SigLIP 2", "pecore": "PE-Core", "vjepa2": "V-JEPA 2"}
DEC_KO = {"kts": "KTS", "wc2": "창 변화 2초", "wc3": "창 변화 3초"}
EVENT_KO = {"adding": "투입", "heat": "불·예열", "stirring": "젓기·볶기", "waiting": "끓이기·익히기"}


def main():
    bs.apply()
    FIG.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    m = pd.read_csv(RUN / "metrics.csv")
    d = pd.read_csv(RUN / "deltas.csv")
    pv = m[m.method.str.contains("__")].copy()
    pv[["enc", "dec"]] = pv.method.str.split("__", expand=True)

    # 공통 영상(B 13편) 기준 표: 지표는 metrics(전체)와 deltas(쌍) 따로
    rows = []
    for meth in sorted(set(pv.method)):
        enc, dec = meth.split("__")
        r = dict(method=meth, encoder=ENC_KO[enc], decoder=DEC_KO[dec])
        for b in "AB":
            for metric, bud, tol, col in (("F1", 4, 3, "F1_4_3"), ("F1", 4, 1, "F1_4_1"), ("F1", 4, 5, "F1_4_5"), ("recall", 8, 3, "R_8_3")):
                x = d[(d.bench == b) & (d.method == meth) & (d.metric == metric) & (d.budget == bud) & (d.tol == tol)]
                if len(x):
                    x = x.iloc[0]
                    r[f"{b}_{col}_d"] = x.delta
                    r[f"{b}_{col}_ci"] = f"{x.ci_lo:+.3f} ~ {x.ci_hi:+.3f}"
                    r[f"{b}_{col}_v"] = x.verdict
                    r[f"{b}_{col}_n"] = x.videos
        rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(DATA / "encoder_decoder_deltas.csv", index=False, encoding="utf-8-sig")

    # 공통 영상 기준 절대 점수: deltas 의 n 과 같은 영상 집합으로 다시 계산
    ref = m[m.method == "ref_egemma_kts_1fps"]
    absrows = []
    for b in "AB":
        for metric, bud, tol in (("F1", 4, 3), ("F1", 4, 1), ("F1", 4, 5), ("R", 8, 3)):
            base = ref[(ref.bench == b) & (ref.budget == bud) & (ref.tol == tol)][metric].iloc[0]
            mm = "F1" if metric == "F1" else "recall"
            for meth in sorted(set(pv.method)):
                x = d[(d.bench == b) & (d.method == meth) & (d.metric == mm) & (d.budget == bud) & (d.tol == tol)]
                if len(x):
                    absrows.append(dict(bench=b, setting=f"{metric}_{bud}_{tol}", method=meth, value=round(base + x.delta.iloc[0], 4)))
    ab = pd.DataFrame(absrows)
    ab.to_csv(DATA / "paired_scores.csv", index=False, encoding="utf-8-sig")

    # 그림: 인코더 × 분할기 Δ(분당 4개 ±3초, ±1초) — A, B 각각 막대
    for setting, col, xl in (("F1_4_3", "F1_4_3", "Gemma · KTS 대비 F1 차이 (분당 4개, ±3초)"),
                             ("F1_4_1", "F1_4_1", "Gemma · KTS 대비 F1 차이 (분당 4개, ±1초)")):
        import matplotlib.pyplot as plt
        tt = t[~((t.encoder == "Gemma") & (t.decoder == "KTS"))].copy()
        tt["label"] = tt.encoder + " · " + tt.decoder
        tt = tt.sort_values(f"A_{col}_d")
        fig, axes = plt.subplots(1, 2, figsize=bs.fig_height(len(tt), per_row=0.26, extra=1.2), sharey=True)
        for ax, b, name in zip(axes, "AB", ("A 사람 검수 16편", "B 회사 시트 13편")):
            vals = tt[f"{b}_{col}_d"].values
            lo = vals - tt[f"{b}_{col}_ci"].str.split(" ~ ").str[0].astype(float).values
            hi = tt[f"{b}_{col}_ci"].str.split(" ~ ").str[1].astype(float).values - vals
            colors = [bs.COLORS["primary"] if v == "앞섬" else (bs.COLORS["accent"] if v == "뒤짐" else bs.COLORS["baseline"])
                      for v in tt[f"{b}_{col}_v"]]
            y = np.arange(len(tt))
            ax.barh(y, vals, color=colors, height=0.6, xerr=[lo, hi], error_kw=dict(lw=0.8, capsize=2))
            ax.axvline(0, color=bs.COLORS["ink"], lw=0.8)
            ax.set_yticks(y, tt.label, fontsize=7.5)
            ax.set_title(name, fontsize=8.5)
            ax.grid(axis="y", visible=False)
        fig.supxlabel(xl + "  · 초록 앞섬, 주황 뒤짐, 회색 차이 확인 안 됨, 막대 끝선 95% 구간", fontsize=7.5)
        bs.save(fig, FIG / f"delta_{setting}")

    # 사건 유형
    e = pd.read_csv(RUN / "events.csv")
    sel = ["ref_egemma_kts_1fps", "gemma__wc2", "ivn__kts", "ivn__wc2", "siglip2__kts", "siglip2__wc2", "pecore__kts", "pecore__wc2",
           "vjepa2__kts", "vjepa2__wc2", "ref_uniform"]
    lab = {"ref_egemma_kts_1fps": "Gemma · KTS (기준)", "ref_uniform": "균일 간격"}
    out = []
    for b in "AB":
        p = e[(e.bench == b) & e.method.isin(sel)].pivot(index="method", columns="event", values="rate").reindex(sel)
        tot = e[(e.bench == b) & (e.method == "ref_uniform")].set_index("event").total
        cols = list(EVENT_KO)
        names = [lab.get(k) or f"{ENC_KO[k.split('__')[0]]} · {DEC_KO[k.split('__')[1]]}" for k in sel]
        fig, ax = bs.heatmap(p[cols].values, names, [f"{EVENT_KO[c]} ({tot[c]})" for c in cols],
                             note=f"{'A 사람 검수 16편' if b == 'A' else 'B 회사 시트 13편'} · 분당 4개 · ±3초 · 괄호는 경계 수")
        bs.save(fig, FIG / f"events_{b}")
        q = p[cols].copy()
        q.insert(0, "bench", b)
        out.append(q)
    pd.concat(out).round(4).to_csv(DATA / "event_rates.csv", encoding="utf-8-sig")
    print(t[["method", "A_F1_4_3_d", "A_F1_4_3_ci", "B_F1_4_3_d", "B_F1_4_3_ci", "A_F1_4_1_d", "B_F1_4_1_d", "B_F1_4_1_ci"]].to_string())


if __name__ == "__main__":
    main()
