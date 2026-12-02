"""Figures for S15P31E109-238 from runs/<run>/grid.csv and replay_vs_actual.csv. No model calls.

    python experiments/frame_sampling/20261027_S15P31E109-238_s2_replay_check/figures.py --run 20261027_v1
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools/reports'))
import benchmark_style as bs  # noqa: E402


def rows(path):
    return list(csv.DictReader(open(path, encoding='utf-8')))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    run = HERE / 'runs' / ap.parse_args().run
    grid, check = rows(run / 'grid.csv'), rows(run / 'replay_vs_actual.csv')
    tm = json.loads((run / 'protocol.json').read_text(encoding='utf-8'))['token_model']
    tok = lambda frames: tm['intercept'] + tm['per_frame'] * frames  # noqa: E731
    src = ROOT / json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))['source']['experiment']
    summ = {r['cond']: r for r in rows(src / 'runs' / run.name / 'metrics' / 'summary.csv') if r['reader'] == 'gemini'}
    bs.apply()

    # 그림 1: 재생 대 실제 (5개 조건)
    fig, ax = bs.plt.subplots(figsize=bs.FIGSIZE['half'])
    xs = [float(c['actual_f1']) for c in check]
    ys = [float(c['replay_f1']) for c in check]
    ax.plot([0.54, 0.74], [0.54, 0.74], color=bs.COLORS['grid'], lw=1, zorder=0)
    ax.fill_between([0.54, 0.74], [0.52, 0.72], [0.56, 0.76], color=bs.COLORS['grid'], alpha=0.35, lw=0, zorder=0)
    ax.scatter(xs, ys, s=22, color=bs.COLORS['primary'], zorder=3)
    for c, x, y in zip(check, xs, ys):
        ax.annotate(c['cond'].replace('_b0', ''), (x, y), xytext=(4, -9 if c['cond'] == 'm5_nnone_b0' else 3), textcoords='offset points', fontsize=7)
    ax.set_xlim(0.54, 0.74)
    ax.set_ylim(0.54, 0.74)
    ax.set_xlabel('실제 판독 F1 (±5초)')
    ax.set_ylabel('재생 추정 F1 (±5초)')
    bs.save(fig, run / 'replay_vs_actual')

    # 그림 2: 토큰-F1 (격자 재생 + 실제 조건)
    fig, ax = bs.plt.subplots(figsize=bs.FIGSIZE['full'])
    plain = [g for g in grid if not g['bisect_stop_s']]
    ax.scatter([float(g['token_ratio_est']) for g in plain], [float(g['f1_5']) for g in plain], s=12, color=bs.COLORS['baseline'],
               label='재생 추정 (마진 × 안전망 40개)', zorder=2)
    bis = [g for g in grid if g['bisect_stop_s']]
    ax.scatter([float(g['token_ratio_est']) for g in bis], [float(g['f1_5']) for g in bis], s=16, marker='^', color=bs.COLORS['accent'],
               label='재생 추정 + 이분 탐색 1초 (토큰은 하한)', zorder=3)
    fr = sorted((float(g['token_ratio_est']), float(g['f1_5'])) for g in plain if g['on_frontier'] == '1')
    ax.plot([p[0] for p in fr], [p[1] for p in fr], color=bs.COLORS['baseline'], lw=1, zorder=1)
    act = [c for c in check]
    ax.scatter([float(summ[c['cond']]['token_ratio_vs_control']) for c in act], [float(c['actual_f1']) for c in act], s=26, marker='s',
               facecolor='white', edgecolor=bs.COLORS['ink'], lw=1.1, label='실제 판독 (5개 조건)', zorder=4)
    for name, label in (('control', '대조군'), ('full_s1batch', '전수 묶음(상한)')):
        ax.scatter([float(summ[name]['token_ratio_vs_control'])], [float(summ[name]['f1_5'])], s=30, marker='D', color=bs.COLORS['ink'], zorder=4)
        ax.annotate(label, (float(summ[name]['token_ratio_vs_control']), float(summ[name]['f1_5'])), xytext=(-6, 6), textcoords='offset points', fontsize=7, ha='right')
    pick = next(g for g in grid if g['cond'] == 'm1_n10_b0')
    ax.scatter([float(pick['token_ratio_est'])], [float(pick['f1_5'])], s=46, color=bs.COLORS['primary'], zorder=5, label='재생 선택 m1_n10 (확인 필요)')
    m28 = summ['m2_n8_b0']
    ax.annotate('m2_n8 실제', (float(m28['token_ratio_vs_control']), float(m28['f1_5'])), xytext=(6, 4), textcoords='offset points', fontsize=7)
    ax.set_xlabel('토큰 (대조군 = 1)')
    ax.set_ylabel('F1 (±5초, 16편 합산)')
    ax.set_xlim(0.2, 1.12)
    ax.set_ylim(0.42, 0.74)
    ax.legend(loc='lower right', fontsize=7)
    bs.save(fig, run / 'token_f1')
    print('wrote figures to', run)


if __name__ == '__main__':
    main()
