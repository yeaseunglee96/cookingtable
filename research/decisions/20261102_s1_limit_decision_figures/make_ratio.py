"""그림 2: 시험 20클립 위치 비율(듬성·분당 4개·자세히). 숫자는 f5·c0 결과 파일에서 옮겨 적었다(출처는 문서 5절).
python research/decisions/20261102_s1_limit_decision_figures/make_ratio.py  (저장소 루트, matplotlib 필요)"""
import sys, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "reports"))
import numpy as np
import matplotlib.pyplot as plt
from benchmark_style import apply, COLORS, SERIES, FIGSIZE, save

M = [  # 이름, (듬성, 하한, 상한), (분당 4개 …), (자세히 …)
    ("사진 변화\n(토큰 0)", (.327, .211, .496), (.539, .454, .634), (.605, .552, .662)),
    ("사진 +\n구간 나누기\n(토큰 0)", (.377, .281, .486), (.542, .455, .638), (.624, .577, .664)),
    ("사진 +\n움직임 학습\n(토큰 0)", (.566, .403, .786), (.696, .607, .800), (.689, .621, .760)),
    ("Luna 3초마다\n+ 사진 변화\n(토큰 사용)", (.486, .380, .604), (.757, .698, .813), (.758, .729, .781)),
    ("Luna 3초마다\n+ 움직임 학습\n(토큰 사용)", (.704, .567, .870), None, (.822, .773, .866)),  # c0 1cef59f0a6(결정 뒤 추가), 분당 4개 값 없음
]
apply()
fig, ax = plt.subplots(figsize=FIGSIZE["full"])
x = np.arange(len(M)); w = 0.26
for j, (lab, col) in enumerate((("듬성(분당 1·2개)", SERIES[1]), ("분당 4개", SERIES[2]), ("자세히(분당 6·8·12개)", SERIES[0]))):
    ok = [i for i, m in enumerate(M) if m[1 + j] is not None]
    v = np.array([M[i][1 + j][0] for i in ok]); lo = np.array([M[i][1 + j][1] for i in ok]); hi = np.array([M[i][1 + j][2] for i in ok])
    ax.bar(x[ok] + (j - 1) * w, v * 100, w, color=col, label=lab, yerr=[(v - lo) * 100, (hi - v) * 100], capsize=2, error_kw=dict(lw=0.8))
ax.axhline(90, color=COLORS["ink"], lw=0.8, ls="--")
ax.text(len(M) - 0.5, 91.5, "임시 합격선 90%", ha="right", va="bottom", fontsize=8)
ax.set_xticks(x); ax.set_xticklabels([m[0] for m in M], fontsize=7.5)
ax.set_ylabel("위치 비율 (%, 무작위 0 · Luna 다시 읽기 100)")
ax.set_ylim(0, 105)
ax.legend(fontsize=8, loc="upper left", frameon=False)
save(fig, HERE / "ratio.svg")
