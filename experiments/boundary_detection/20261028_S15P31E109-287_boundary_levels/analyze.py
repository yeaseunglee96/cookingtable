"""Summary and figures for a finished boundary_levels run. Reads result.json only."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent
# Validated default categorical slots 1-3 (dataviz reference palette, light surface).
SERIES = ['#2a78d6', '#eb6834', '#1baf7a']
GRAY = '#9a9893'
INK = '#52514e'
PANELS = ['단계 (사람 검수 16편)', '동작 (AI 재라벨 10클립)', '동작, 2초 미만 옆 제외 (AI 재라벨)']
# Kinds with fewer references than this are listed in the table but not drawn.
MIN_KIND = 13


def font(repo):
    path = repo / 'experiments/boundary_detection/20261022_S15P31E109-134_ai50_best_embedding_signals/fonts/Pretendard-Regular.ttf'
    font_manager.fontManager.addfont(str(path))
    plt.rcParams['font.family'] = font_manager.FontProperties(fname=str(path)).get_name()
    plt.rcParams['axes.unicode_minus'] = False
    plt.rcParams['svg.fonttype'] = 'path'  # glyphs embedded as paths so the SVG keeps Pretendard


def short(m):
    return m.split(' (')[0]


def level_figure(r, out, tol):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.6), sharex=True)
    for ax, level in zip(axes, PANELS):
        rows = [x for x in r['table'] if x['level'] == level]
        rows.sort(key=lambda x: x['metrics'][tol]['lift_f1'])
        y = range(len(rows))
        f1 = [x['metrics'][tol]['f1'] for x in rows]
        rnd = [x['metrics'][tol]['random_f1']['mean'] for x in rows]
        ax.barh(y, f1, height=.56, color=SERIES[0], label='방법 F1')
        ax.barh(y, rnd, height=.22, color=GRAY, label='같은 개수 무작위 평균')
        for i, x in enumerate(rows):
            m = x['metrics'][tol]
            ax.text(max(m['f1'], m['random_f1']['mean']) + .01, i, f"+{m['lift_f1']:.2f}" if m['lift_f1'] >= 0 else f"{m['lift_f1']:.2f}", va='center', fontsize=8, color=INK)
        ax.set_yticks(list(y), [f"{short(x['method'])}  ({x['per_min']:.1f}/분)" for x in rows], fontsize=8)
        ax.set_title(f"{level}\n정답 밀도 {r['reference_density_per_min'][level]:.1f}/분", fontsize=9.5)
        ax.set_xlim(0, 1); ax.grid(axis='x', alpha=.3); ax.spines[['top', 'right']].set_visible(False)
        ax.set_xlabel(f'micro F1 (±{tol}초)')
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8.5, loc='upper center', ncol=2, frameon=False, bbox_to_anchor=(.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, .93))
    fig.savefig(out / 'levels.svg')
    plt.close(fig)


def kind_figure(r, out, tol):
    spec = [('단계 (사람 검수 16편)', ['KTS 분당 4', 'KTS 분당 6', '차분 TCN + 확인기 (저장 예측)'], 'stage'),
            ('동작 (AI 재라벨 10클립)', ['KTS 분당 6', 'KTS 분당 20', 'HGB leaves15 (저장 점수, 학습 분할)'], 'action'),
            ('동작·규칙별 (AI 재라벨 10클립)', ['KTS 분당 6', 'KTS 분당 20', 'KTS 분당 20 + 자기 유사성 반복 억제'], 'action_rule')]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.8), sharex=True)
    for ax, (level, methods, kc) in zip(axes, spec):
        kinds = [k for k, n in sorted(r['kind_counts'][kc].items(), key=lambda kv: -kv[1]) if n >= MIN_KIND]
        for j, m in enumerate(methods):
            row = next(x for x in r['table'] if x['level'] == level and x['method'] == m)
            lift = [row['metrics'][tol]['lift_recall_by_kind'][k] for k in kinds]
            ax.scatter(lift, [i + (j - 1) * .22 for i in range(len(kinds))], s=46, color=SERIES[j], edgecolor='white', linewidth=1.2,
                       label=short(m) if '반복 억제' not in m else 'KTS 20 + 반복 억제', zorder=3)
        ax.axvline(0, color=GRAY, lw=1)
        ax.set_yticks(range(len(kinds)), [f"{k} ({r['kind_counts'][kc][k]})" for k in kinds], fontsize=8.5)
        ax.invert_yaxis()
        ax.set_title(level, fontsize=9.5); ax.grid(axis='x', alpha=.3); ax.spines[['top', 'right']].set_visible(False)
        ax.set_xlabel(f'재현율 − 같은 개수 무작위 재현율 (±{tol}초)')
        ax.legend(fontsize=7.5, loc='upper center', bbox_to_anchor=(.5, -.2), ncol=3, frameon=False, handletextpad=.2, columnspacing=.8)
    fig.tight_layout()
    fig.savefig(out / 'kinds.svg')
    plt.close(fig)


def summary(r):
    s = {'ranking_by_lift_f1': {}, 'reference_density_per_min': r['reference_density_per_min'], 'self_similarity': {
        k: v for k, v in r['self_similarity'].items() if k != 'detected_windows'}}
    for level in r['reference_density_per_min']:
        rows = [x for x in r['table'] if x['level'] == level]
        s['ranking_by_lift_f1'][level] = {
            tol: [{'method': x['method'], 'per_min': round(x['per_min'], 2), 'f1': round(x['metrics'][tol]['f1'], 3),
                   'random_mean': round(x['metrics'][tol]['random_f1']['mean'], 3), 'random_p95': round(x['metrics'][tol]['random_f1']['p95'], 3),
                   'lift': round(x['metrics'][tol]['lift_f1'], 3),
                   # Chance-corrected share of the remaining headroom, kappa-style: (F1 - random) / (1 - random).
                   'lift_over_headroom': round(x['metrics'][tol]['lift_f1'] / (1 - x['metrics'][tol]['random_f1']['mean']), 3),
                   'share_random_ge': x['metrics'][tol]['share_random_ge']}
                  for x in sorted(rows, key=lambda x: -x['metrics'][tol]['lift_f1'])]
            for tol in ('1', '2', '3')}
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--repo', required=True)
    a = ap.parse_args()
    run = HERE / 'runs' / a.run
    r = json.loads((run / 'result.json').read_text(encoding='utf-8'))
    font(Path(a.repo))
    fig = run / 'figures'
    fig.mkdir(exist_ok=True)
    level_figure(r, fig, '2')
    kind_figure(r, fig, '2')
    (run / 'summary.json').write_text(json.dumps(summary(r), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
