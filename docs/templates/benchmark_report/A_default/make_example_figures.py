"""Regenerate the template's example figures with the shared benchmark style."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools/reports'))
from benchmark_style import apply, bar_compare, line_trend, scatter_cost, save  # noqa: E402

OUT = Path(__file__).resolve().parent / 'figures'
RANKING = ROOT / 'experiments/boundary_detection/all_methods_20261013/ranking.csv'

apply()
with RANKING.open(encoding='utf-8-sig', newline='') as stream:
    rows = [r for r in csv.DictReader(stream) if not r['alias_of']]

top = rows[:10]
fig, ax = bar_compare([r['method'] for r in top], [float(r['composite_score']) for r in top],
                      highlight={'tw_finch_level0', 'uniform_frames'}, xlabel='종합 점수 (0–1, 높을수록 좋음)')
ax.set_xlim(0.85, 0.96)
save(fig, OUT / 'fig_bar')

fig, ax = scatter_cost([int(r['input_tokens']) / 1000 for r in rows], [float(r['composite_score']) for r in rows],
                       [r['method'] for r in rows], highlight={'tw_finch_level0', 'uniform_frames', 'uniform_input_w320_pack4'},
                       xlabel='입력 토큰 (천 개)', ylabel='종합 점수')
save(fig, OUT / 'fig_scatter')

# Illustrative values only: shows the line_trend layout, not a measured result.
fig, ax = line_trend([1, 2, 4, 8], {'방법 A': [0.71, 0.80, 0.86, 0.87], '기준: 균등 추출': [0.65, 0.74, 0.80, 0.83]},
                     xlabel='분석 FPS', ylabel='경계 F1 (±5초)')
save(fig, OUT / 'fig_line')
