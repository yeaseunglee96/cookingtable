"""Regenerate template B2 figures (monochrome) with the shared benchmark style."""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'tools/reports'))
import benchmark_style as bs  # noqa: E402

RANKING = ROOT / 'experiments/boundary_detection/all_methods_20261013/ranking.csv'
HIGHLIGHT = {'tw_finch_level0', 'uniform_frames'}

# Monochrome palette: darkest grey for highlights, mid grey for everything else.
bs.COLORS.update(primary='#2b2d2f', baseline='#a3a8ac', grid='#e6e7e7', ink='#2b2d2f')
bs.SERIES[:] = ['#2b2d2f', '#8b9095', '#55595d', '#c2c6c9']
bs.apply()

with RANKING.open(encoding='utf-8-sig', newline='') as stream:
    rows = [r for r in csv.DictReader(stream) if not r['alias_of']]

top = rows[:10]
fig, ax = bs.bar_compare([r['method'] for r in top], [float(r['composite_score']) for r in top],
                         highlight=HIGHLIGHT, xlabel='종합 점수 (0–1, 높을수록 좋음)')
ax.set_xlim(0.85, 0.96)
bs.save(fig, HERE / 'fig_bar')

fig, ax = bs.scatter_cost([int(r['input_tokens']) / 1000 for r in rows], [float(r['composite_score']) for r in rows],
                          [r['method'] for r in rows], highlight=HIGHLIGHT | {'uniform_input_w320_pack4'},
                          xlabel='입력 토큰 (천 개)', ylabel='종합 점수')
bs.save(fig, HERE / 'fig_scatter')

for svg in HERE.glob('fig_*.svg'):
    svg.unlink()  # Word uses PNG; the HTML version draws its own charts
