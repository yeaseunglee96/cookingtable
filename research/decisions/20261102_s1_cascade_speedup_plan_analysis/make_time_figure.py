"""S15P31E109-379: draw the processing-time scenario chart for the S1 future-plan report.

    python -X utf8 research/decisions/20261102_s1_cascade_speedup_plan_analysis/make_time_figure.py

Values are seconds of processing per minute of video. Only the current row is measured (IVN receipts,
10 steady videos); the others are the estimates derived in the report's section 5 and are drawn hatched.
Text stays SVG <text> in Pretendard so the P renderer's embedded font applies.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools/reports'))
import benchmark_style as S  # noqa: E402

BASE = 28.9
ROWS = [  # label, seconds per video-minute, measured?, highlight
    ('현재: IVN 전 구간 (실측)', BASE, True, False),
    ('캐스케이드, 두 단계 순서대로', 30.7, False, False),
    ('캐스케이드, CPU·GPU 동시 실행', 16.5, False, True),
    ('+ 가벼운 1단계', 14.2, False, False),
    ('장기: IVN 증류', 8.7, False, False),
]


def main():
    S.apply()
    plt.rcParams.update({'svg.fonttype': 'none', 'font.family': ['Pretendard', S.FONT]})
    fig, ax = plt.subplots(figsize=S.FIGSIZE['full'])
    y = list(range(len(ROWS)))[::-1]
    for yy, (name, value, measured, hot) in zip(y, ROWS):
        color = S.COLORS['primary'] if hot else S.COLORS['baseline']
        ax.barh(yy, value, height=0.6, color=color if measured or hot else 'white',
                edgecolor=color, hatch=None if measured else '///', linewidth=1.0)
        delta = '' if measured else f'  ({(value - BASE) / BASE:+.0%})'
        ax.text(value + 0.4, yy, f'{value:.1f}초{delta}', va='center', fontsize=8, color=S.COLORS['ink'])
    ax.axvline(BASE, color=S.COLORS['ink'], linewidth=0.8, linestyle=(0, (3, 3)))
    ax.set_yticks(y, [r[0] for r in ROWS], fontsize=8)
    ax.set_xlim(0, 38)
    ax.set_xlabel('처리 시간 (영상 1분당 초, 짧을수록 빠름)')
    ax.grid(axis='x', color='#e6e6e6', linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    fig.text(0.01, 0.01, '채운 막대 = 실측(RTX 4070 Laptop, 안정 구간 10편) · 빗금 = 추정 · 점선 = 현재 기준',
             fontsize=7.5, color=S.COLORS['ink'])
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    out = ROOT / 'research/decisions/20261102_s1_cascade_speedup_plan_figures/time_estimates.svg'
    small = S.small_text(fig)
    if small:
        print('small text:', small[:3])
    fig.savefig(out)
    plt.close(fig)
    print('wrote', out.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    main()
