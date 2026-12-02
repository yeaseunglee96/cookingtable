"""Regenerate template D figures: score sparkline, 77-condition dot matrix and mono stage timeline."""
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
INK, INK3, OFF, POS = '#111111', '#8d8c88', '#d9d8d4', '#1f9d55'
STAGES = {  # alternating dark/light greys so neighbouring stages always contrast
    'empty_pan': ('빈 팬', '#e4e3df'), 'beef_cooking': ('고기 볶기', '#111111'), 'beef_removal': ('고기 건지기', '#b9b7b0'),
    'vegetables_cooking': ('채소 볶기', '#8a8983'), 'beef_vegetables_cooking': ('고기+채소', '#2f2f2d'),
    'sauce_cooking': ('양념 졸이기', '#5f5e59'), 'butter_finish': ('버터 마무리', '#cfcdc6'),
}

bs.COLORS.update(primary=INK, baseline='#b9b7b0', grid='#e6e5e2', ink=INK)
bs.apply()

with (RUN / 'ranking.csv').open(encoding='utf-8-sig', newline='') as stream:
    every = list(csv.DictReader(stream))
scores = sorted((float(r['composite_score']) for r in every), reverse=True)

# 1) sparkline of rank 1..30
fig, ax = plt.subplots(figsize=(3.1, 1.1))
xs = range(1, 31)
ax.fill_between(xs, scores[:30], min(scores[:30]) - 0.01, color=INK, alpha=0.08, linewidth=0)
ax.plot(xs, scores[:30], color=INK, linewidth=1.4)
ax.plot(1, scores[0], 'o', color=INK, markersize=4)
ax.set_axis_off()
bs.save(fig, HERE / 'fig_spark')

# 2) dot matrix: one dot per condition (all 77 rows), filled when composite >= 0.90
fig, ax = plt.subplots(figsize=(3.1, 1.3))
cols = 14
for i, s in enumerate(scores):
    x, y = i % cols, -(i // cols)
    if i == 0:
        ax.plot(x, y, 'o', markersize=7, markerfacecolor=INK, markeredgecolor=INK)
    else:
        ax.plot(x, y, 's', markersize=4.2, color=INK if s >= 0.90 else OFF)
ax.set_axis_off()
ax.set_aspect('equal')
bs.save(fig, HERE / 'fig_matrix')

# 3) monochrome stage timeline with reference boundaries in green
ref = json.loads((RUN / 'reference.json').read_text(encoding='utf-8'))
cuts = [b['time_s'] for b in ref['boundaries']]
labels = [ref['initial_label']] + [b['after'] for b in ref['boundaries']]
edges = [0.0] + cuts + [float(ref['duration_s'])]
lanes = [('참조', [(edges[i], edges[i + 1], labels[i]) for i in range(len(labels))])]
for name in ('tw_finch_level0', 'uniform_frames'):
    result = json.loads((RUN / 'results' / name / 'result.json').read_text(encoding='utf-8'))
    lanes.append((name, [(float(s['start_s']), float(s['end_s']), s['label']) for s in result['segments']]))
fig, ax = plt.subplots(figsize=(6.3, 2.5))
for row, (name, segs) in enumerate(lanes):
    y = len(lanes) - 1 - row
    for start, end, label in segs:
        ax.barh(y, end - start, left=start, height=0.6, color=STAGES[label][1], edgecolor='white', linewidth=1.5)
for cut in cuts:
    ax.axvline(cut, color=POS, linewidth=1.0)
ax.set_yticks(range(len(lanes)), [n for n, _ in reversed(lanes)])
ax.set_xlim(0, float(ref['duration_s']))
ax.set_xlabel('시간 (초)')
ax.grid(False)
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in STAGES.values()]
ax.legend(handles, [n for n, _ in STAGES.values()], ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.28), fontsize=7.5)
bs.save(fig, HERE / 'fig_timeline')

for svg in HERE.glob('fig_*.svg'):
    svg.unlink()  # Word uses PNG; the HTML version draws its own charts
