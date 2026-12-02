"""README 데이터 그림 2개를 runs/<실행ID>/score_dev16.json에서 그린다. 모델 호출 없음.
benchmark_style로 그리고, SVG 글자를 <text>로 남겨 font-family를 Pretendard로 바꾼다(움직이는 웹 문서 표준).
"""
import json
import re
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import paths
sys.path.insert(0, str(paths.ROOT / 'tools/reports'))
from benchmark_style import apply, COLORS, FIGSIZE  # noqa: E402

OUT = paths.HERE / 'README_figures'
S = json.loads((paths.RUN / 'score_dev16.json').read_text('utf-8'))
ROWS = {r['name']: r for r in S['rows']}
SHORT = {'control (팀 방식)': 'Gemini 대조군 (팀 방식)', 'vc_f1_c60': 'Gemini vc_f1_c60', 'vc_f05_c120': 'Gemini vc_f05_c120',
         'p2_f05_c120': 'Gemini p2_f05_c120', '!167 S5 R0_A': 'S5 R0 운영점 A', '!167 S5 R0_B': 'S5 R0 운영점 B',
         '!167 S5 R3_A': 'S5 R3 운영점 A', '!167 S5 R0_C (사람 CV 운영점)': 'S5 R0 운영점 C', '!167 S5 R3_C (사람 CV 운영점)': 'S5 R3 운영점 C'}


def save(fig, name):
    p = OUT / name
    fig.savefig(p, format='svg')
    plt.close(fig)
    svg = p.read_text('utf-8')
    svg = re.sub(r"font-family:\s*(?:'[^']*'|[^;\"'])+", 'font-family:Pretendard,sans-serif', svg)
    svg = re.sub(r'font-family="[^"]*"', 'font-family="Pretendard,sans-serif"', svg)
    p.write_text(svg, 'utf-8')


def f1_vs_random():
    names = list(SHORT)
    fig, ax = plt.subplots(figsize=(FIGSIZE['full'][0], 3.9))
    y = list(range(len(names)))[::-1]
    for yy, n in zip(y, names):
        m = ROWS[n]['metrics']['3']
        gem = ROWS[n]['kind'] != 'S1 HGB'
        ax.barh(yy, m['f1'], height=0.62, color=COLORS['baseline'] if gem else COLORS['primary'])
        ax.plot([m['random_f1']] * 2, [yy - 0.38, yy + 0.38], color=COLORS['ink'], lw=1.6)
        ax.text(max(m['f1'], m['random_f1']) + 0.01, yy, f"{m['f1']:.3f} (무작위 {m['random_f1']:.3f}) · 분당 {ROWS[n]['per_min']:.1f}개",
                va='center', fontsize=7.5, color=COLORS['ink'])
    ax.set_yticks(y, [SHORT[n] for n in names], fontsize=8)
    ax.set_xlim(0, 1.0)
    ax.set_xlabel('F1 (±3초, 사람 정답 U0 경계 280개)')
    ax.grid(axis='y', visible=False)
    save(fig, 'f1_vs_random.svg')


def by_tolerance():
    keep = ['control (팀 방식)', 'vc_f1_c60', '!167 S5 R0_A', '!167 S5 R0_B', '!167 S5 R0_C (사람 CV 운영점)', '!167 S5 R3_C (사람 CV 운영점)']
    tols = ['1', '2', '3', '5']
    fig, ax = plt.subplots(figsize=FIGSIZE['full'])
    colors = {'control (팀 방식)': COLORS['baseline'], 'vc_f1_c60': COLORS['ink'], '!167 S5 R0_A': '#8a5a9e', '!167 S5 R0_B': '#3a6ea5',
              '!167 S5 R0_C (사람 CV 운영점)': COLORS['primary'], '!167 S5 R3_C (사람 CV 운영점)': COLORS['accent']}
    for n in keep:
        m = ROWS[n]['metrics']
        ax.plot([int(t) for t in tols], [m[t]['f1'] - m[t]['random_f1'] for t in tols], marker='o', color=colors[n], label=SHORT[n])
    ax.axhline(0, color=COLORS['ink'], lw=0.8)
    ax.set_xticks([1, 2, 3, 5])
    ax.set_xlabel('허용 오차 (초)')
    ax.set_ylabel('F1 − 같은 개수 무작위 F1')
    ax.legend(loc='upper left', bbox_to_anchor=(1.0, 1.0), fontsize=7.5)
    save(fig, 'f1_gain_by_tolerance.svg')


if __name__ == '__main__':
    apply()
    plt.rcParams['svg.fonttype'] = 'none'
    f1_vs_random()
    by_tolerance()
    print('saved', sorted(p.name for p in OUT.glob('*.svg')))
