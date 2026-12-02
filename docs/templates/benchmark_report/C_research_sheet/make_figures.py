"""Regenerate template C figures: stage timeline and top-10 dot plot (flame accent)."""
import csv
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'tools/reports'))
import benchmark_style as bs  # noqa: E402

RUN = ROOT / 'experiments/boundary_detection/all_methods_20261013'
ACCENT, INK, INK2, INK3, LINE = '#d2561c', '#16201f', '#44504e', '#74807d', '#d8dddb'
STAGES = {  # same stage colors as the HTML version; keep them identical across reports
    'empty_pan': ('빈 팬', '#c9cfcc'), 'beef_cooking': ('고기 볶기', '#8c4a3c'), 'beef_removal': ('고기 건지기', '#c99a6b'),
    'vegetables_cooking': ('채소 볶기', '#6f8f4e'), 'beef_vegetables_cooking': ('고기+채소', '#a3743a'),
    'sauce_cooking': ('양념 졸이기', '#4e5f86'), 'butter_finish': ('버터 마무리', '#d9b54a'),
}

bs.COLORS.update(primary=ACCENT, baseline='#b9c1be', grid=LINE, ink=INK)
bs.apply()


def reference_segments():
    ref = json.loads((RUN / 'reference.json').read_text(encoding='utf-8'))
    cuts = [b['time_s'] for b in ref['boundaries']]
    labels = [ref['initial_label']] + [b['after'] for b in ref['boundaries']]
    edges = [0.0] + cuts + [float(ref['duration_s'])]
    return [(edges[i], edges[i + 1], labels[i]) for i in range(len(labels))], cuts, float(ref['duration_s'])


def method_segments(name):
    result = json.loads((RUN / 'results' / name / 'result.json').read_text(encoding='utf-8'))
    return [(float(s['start_s']), float(s['end_s']), s['label']) for s in result['segments']]


ref_segs, ref_cuts, duration = reference_segments()
lanes = [('참조 경계', ref_segs), ('tw_finch_level0', method_segments('tw_finch_level0')), ('uniform_frames', method_segments('uniform_frames'))]
fig, ax = plt.subplots(figsize=(6.3, 2.5))
for row, (name, segs) in enumerate(lanes):
    y = len(lanes) - 1 - row
    for start, end, label in segs:
        ax.barh(y, end - start, left=start, height=0.62, color=STAGES[label][1], edgecolor='white', linewidth=1.2)
for cut in ref_cuts:
    ax.axvline(cut, color=INK, linestyle=(0, (3, 2)), linewidth=0.9, alpha=0.6)
ax.set_yticks(range(len(lanes)), [n for n, _ in reversed(lanes)])
ax.get_yticklabels()[1].set_color(ACCENT)
ax.set_xlim(0, duration)
ax.set_xlabel('시간 (초)')
ax.grid(False)
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in STAGES.values()]
ax.legend(handles, [n for n, _ in STAGES.values()], ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.28), fontsize=7.5)
bs.save(fig, HERE / 'fig_timeline')

with (RUN / 'ranking.csv').open(encoding='utf-8-sig', newline='') as stream:
    top = [r for r in csv.DictReader(stream) if not r['alias_of']][:10]
fig, ax = plt.subplots(figsize=bs.FIGSIZE['full'])
for i, r in enumerate(reversed(top)):
    score, hot = float(r['composite_score']), r['method'] == 'tw_finch_level0'
    color = ACCENT if hot else (INK2 if r['method'] == 'uniform_frames' else INK3)
    ax.hlines(i, 0.90, score, color=ACCENT if hot else LINE, linewidth=1.6)
    ax.plot(score, i, 'o', color=color, markersize=7 if hot else 5)
    ax.text(score + 0.0006, i, f'{score:.3f}', va='center', fontsize=7.5, color=color)
labels = [r['method'] + (' (기준)' if r['method'] == 'uniform_frames' else '') for r in reversed(top)]
ax.set_yticks(range(len(top)), labels)
ax.get_yticklabels()[-1].set_color(ACCENT)
ax.set_xlim(0.90, 0.95)
ax.set_xlabel('종합 점수 (0–1, 높을수록 좋음)')
ax.grid(axis='y', visible=False)
bs.save(fig, HERE / 'fig_dotplot')

for svg in HERE.glob('fig_*.svg'):
    svg.unlink()  # Word uses PNG; the HTML version draws its own charts
