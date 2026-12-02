"""Figures + summary numbers for the MR/Jira write-up, from runs/*.json (no new fitting)."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402

HERE = Path(__file__).resolve().parent
FIG = HERE / 'report/figures'
INK, INK2, MUTED, GRID, SURF = '#0b0b0b', '#52514e', '#8a8984', '#e4e3df', '#fcfcfb'
BLUE, ORANGE, GRAY = '#2a78d6', '#eb6834', '#a3a29d'
SEQ = ['#b9d3f2', '#6fa5e6', '#2a78d6', '#174a8a']  # one hue light->dark for ordinal tolerance

plt.rcParams.update({'font.family': ['Malgun Gothic', 'DejaVu Sans'], 'font.size': 10, 'axes.edgecolor': GRID,
                     'axes.labelcolor': INK2, 'xtick.color': INK2, 'ytick.color': INK2, 'axes.unicode_minus': False,
                     'figure.facecolor': SURF, 'axes.facecolor': SURF, 'savefig.facecolor': SURF,
                     'svg.fonttype': 'path'})  # glyphs as paths: Korean renders without the font


def style(ax):
    ax.grid(axis='y', color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)


def load_runs(tags):
    out = {}
    for t in tags:
        r = json.loads((HERE / 'runs' / f'{t}.json').read_text('utf8'))
        for k, v in r['methods'].items():
            out[k] = v
        meta = r
    return out, meta


LABEL = {'B0_frozen_native_union': '기존 frozen\nunion', 'B1_uniform_grid': '균일 격자\n(무정보)',
         'U1_step_change': '임베딩 변화\n(비지도)', 'U3_pixel_difference': '픽셀 차분\n(비지도)',
         'S1_logreg_change': '로지스틱\n(변화 특징)', 'S3_hgb_change_pca': 'HGB\n(변화+PCA)',
         'S4_hgb_pca_autocontext': 'HGB\n+auto-context', 'S5_hgb_pca_motion': 'HGB\n+4fps 움직임',
         'S6_logreg_motion': '로지스틱\n+4fps 움직임', 'S7_hgb_pca_motion_flow': 'HGB\n+움직임+광류'}


def fig_tolerance(m, names, best):
    fig, ax = plt.subplots(figsize=(9, 3.8))
    x = np.arange(len(names))
    w = 0.26
    for j, (t, col) in enumerate(zip(('0', '1', '3'), SEQ[1:])):
        vals = [m[n]['metrics'][t]['f1'] for n in names]
        ax.bar(x + (j - 1) * w, vals, w - 0.03, color=col, label=f'±{t}초', zorder=2)
        for xi, v, n in zip(x, vals, names):
            if n in (best, 'B1_uniform_grid', 'B0_frozen_native_union'):
                ax.text(xi + (j - 1) * w, v + 0.012, f'{v:.2f}', ha='center', va='bottom', fontsize=7.5, color=INK2)
    ax.set_xticks(x, [LABEL[n] for n in names], fontsize=8.5)
    ax.set_ylim(0, 1)
    ax.set_ylabel('F1 (교차검증 held-out)')
    ax.legend(frameon=False, ncol=3, loc='upper left', fontsize=9)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIG / 'f1_by_tolerance.svg')
    plt.close(fig)


def budget_curve(clips, scores, dist, tol):
    """Threshold sweep on held-out scores -> (pred/min, precision, recall, f1). Display only, not selection."""
    allv = np.concatenate([np.array(scores[c['id']])[c['cand']] for c in clips])
    out = []
    minutes = sum(c['labeled_s'] for c in clips) / 60
    for thr in np.quantile(allv, np.linspace(0.01, 0.995, 60)):
        preds = {c['id']: bench.peaks(np.array(scores[c['id']]), c['cand'], thr, dist) for c in clips}
        s = bench.score_set(clips, preds, tol)
        out.append((sum(len(v) for v in preds.values()) / minutes, s['precision'], s['recall'], s['f1']))
    return np.array(out)


def top_budget(clips, scores, rate, dist, tol):
    """Same output budget per clip as a rate (predictions per labeled minute): take the top-N peaks."""
    preds = {}
    for c in clips:
        n = int(round(rate * c['labeled_s'] / 60))
        preds[c['id']] = bench.peaks(np.array(scores[c['id']]), c['cand'], -np.inf, dist)
        sc = np.array(scores[c['id']])
        preds[c['id']] = sorted(sorted(preds[c['id']], key=lambda i: -sc[int(i)])[:n])
    return bench.score_set(clips, preds, tol), sum(len(v) for v in preds.values())


def fig_timeline(source, start, span=60):
    """One real 60 s window: reference boundaries vs frozen vs operating points A / B (held-out predictions)."""
    d = {c['source']: c for c in json.loads((HERE / 'data/context_labels.json').read_text('utf8'))['clips']}[source]
    cid = d['clip_sha256']
    run = lambda tag, name: json.loads((HERE / 'runs' / f'{tag}.json').read_text('utf8'))['methods'][name]['predictions'][cid]
    rows = [('정답 (AI 문맥 라벨)', d['boundary_samples'], INK2), ('기존 frozen union', run('v2_all', 'B0_frozen_native_union'), ORANGE),
            ('제안 B (precision 우선)', run('v7_p90', 'S5p90_hgb_motion_precision90'), BLUE),
            ('제안 A (F1 최대)', run('v4_motion', 'S5_hgb_pca_motion'), BLUE)]
    ph = dict(zip(d['labeled_samples'], d['phases']))
    fig, ax = plt.subplots(figsize=(10, 2.9))
    for t in range(start, start + span):
        if 'idle' in str(ph.get(t, '')):
            ax.axvspan(t - 0.5, t + 0.5, color=GRID, lw=0, zorder=0)
    for y, (name, xs, col) in enumerate(rows[::-1]):
        xs = [x for x in xs if start <= x < start + span]
        ax.vlines(xs, y - 0.32, y + 0.32, color=col, lw=2, zorder=2)
        ax.text(start + span + 0.6, y, f'{len(xs)}개', va='center', fontsize=8.5, color=INK2)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows[::-1]], fontsize=9)
    ax.set_xlim(start - 0.5, start + span + 3)
    ax.set_xlabel(f'클립 내 시각 (초) · {source} · 회색 배경 = idle 구간')
    for sp in ('top', 'right', 'left'):
        ax.spines[sp].set_visible(False)
    ax.tick_params(axis='y', length=0)
    fig.tight_layout()
    fig.savefig(FIG / 'timeline.svg')
    plt.close(fig)


def fig_learning_curve(full):
    lc = json.loads((HERE / 'runs/v12_learning_curve.json').read_text('utf8'))['methods']
    pts = []
    for k, v in lc.items():
        n = int(np.mean([np.mean([x['originals'] for x in fp['reps']]) for fp in v['fold_params']]))
        pts.append((n, [m['1']['f1'] for m in v['rep_metrics']], [m['3']['f1'] for m in v['rep_metrics']]))
    n_full = int(round(34 * 4 / 5))
    pts.append((n_full, [full['metrics']['1']['f1']], [full['metrics']['3']['f1']]))
    pts.sort()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for j, (col, lab) in enumerate(((SEQ[3], 'F1 ±3초'), (SEQ[2], 'F1 ±1초'))):
        xs = [p[0] for p in pts]
        ys = [np.mean(p[2 - j]) for p in pts]
        ax.plot(xs, ys, color=col, lw=2, marker='o', ms=6, label=lab, zorder=3)
        for p in pts:
            ax.scatter([p[0]] * len(p[2 - j]), p[2 - j], s=14, color=col, alpha=0.45, zorder=2)
        ax.text(xs[-1] + 0.6, ys[-1], f'{ys[-1]:.3f}', va='center', fontsize=8.5, color=INK2)
    ax.set_xscale('log', base=2)
    ax.set_xticks([p[0] for p in pts], [str(p[0]) for p in pts])
    ax.set_xlabel('fold당 학습 원본 수 (로그 축) · 평가 fold는 고정')
    ax.set_ylabel('held-out F1')
    ax.set_ylim(0.6, 0.85)
    ax.legend(frameon=False, loc='lower right', fontsize=9)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIG / 'learning_curve.svg')
    plt.close(fig)


def main(best, tags):
    FIG.mkdir(parents=True, exist_ok=True)
    m, meta = load_runs(tags)
    clips = bench.load('primary')
    minutes = sum(c['labeled_s'] for c in clips) / 60
    ref_rate = sum(len(c['refs']) for c in clips) / minutes
    names = [n for n in LABEL if n in m]
    fig_tolerance(m, names, best)
    fig_timeline('resume:r5', 230)
    fig_learning_curve(m[best])

    # budget figure
    dist = int(np.median([p['min_distance'] for p in m[best]['fold_params']]))
    curve = budget_curve(clips, m[best]['scores'], dist, 1)
    grid = []
    for k in range(1, 9):
        preds = {c['id']: [float(i) for i in np.flatnonzero(c['cand']) if i % k == 0] for c in clips}
        s = bench.score_set(clips, preds, 1)
        grid.append((sum(len(v) for v in preds.values()) / minutes, s['f1']))
    grid = np.array(grid)
    fz = m['B0_frozen_native_union']
    fz_rate = fz['n_pred'] / minutes
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(curve[:, 0], curve[:, 3], color=BLUE, lw=2, label=LABEL[best].replace('\n', ' ') + ' (임계값 변화)', zorder=3)
    ax.plot(grid[:, 0], grid[:, 1], color=GRAY, lw=2, marker='o', ms=5, label='균일 격자 k=1..8초', zorder=2)
    ax.scatter([fz_rate], [fz['metrics']['1']['f1']], s=70, color=ORANGE, edgecolor=SURF, lw=2, zorder=4, label='기존 frozen union')
    chosen = m[best]['n_pred'] / minutes
    ax.scatter([chosen], [m[best]['metrics']['1']['f1']], s=70, color=BLUE, edgecolor=SURF, lw=2, zorder=4)
    ax.annotate('학습 fold에서 고른 운영점', (chosen, m[best]['metrics']['1']['f1']), xytext=(6, 10), textcoords='offset points', fontsize=8.5, color=INK2)
    ax.axvline(ref_rate, color=MUTED, ls='--', lw=1)
    ax.text(ref_rate + 0.4, 0.05, f'참조 경계 밀도 {ref_rate:.1f}/분', fontsize=8.5, color=INK2)
    ax.set_xlabel('출력 경계 수 (라벨 영상 1분당)')
    ax.set_ylabel('F1 ±1초')
    ax.set_ylim(0, 0.85)
    ax.set_xlim(0, max(62, curve[:, 0].max() + 1))
    ax.legend(frameon=False, loc='lower right', fontsize=9)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIG / 'budget_curve.svg')
    plt.close(fig)

    # precision/recall trade at +-3 s
    c3 = budget_curve(clips, m[best]['scores'], dist, 3)
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(c3[:, 0], c3[:, 1], color=BLUE, lw=2, label='Precision ±3초')
    ax.plot(c3[:, 0], c3[:, 2], color=ORANGE, lw=2, label='Recall ±3초')
    ax.plot(c3[:, 0], np.minimum(1, c3[:, 0] / ref_rate), color=MUTED, lw=1, ls=':', label='출력 수만으로 가능한 recall 상한')
    for v, col in ((fz['metrics']['3']['precision'], BLUE), (fz['metrics']['3']['recall'], ORANGE)):
        ax.scatter([fz_rate], [v], s=60, marker='s', color=col, edgecolor=SURF, lw=1.5, zorder=4)
    ax.annotate('기존 frozen (■)', (fz_rate, fz['metrics']['3']['precision']), xytext=(8, -4), textcoords='offset points', fontsize=8.5, color=INK2)
    ax.axvline(chosen, color=MUTED, ls='--', lw=1)
    ax.text(chosen + 0.4, 0.05, '제안 운영점', fontsize=8.5, color=INK2)
    ax.set_xlabel('출력 경계 수 (라벨 영상 1분당)')
    ax.set_ylabel('비율')
    ax.set_ylim(0, 1.02)
    ax.set_xlim(0, max(62, c3[:, 0].max() + 1))
    ax.legend(frameon=False, loc='center right', fontsize=9)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIG / 'precision_recall_budget.svg')
    plt.close(fig)

    # per-fold paired comparison
    show = [n for n in ('B0_frozen_native_union', 'B1_uniform_grid', 'U1_step_change', 'S3_hgb_change_pca', best) if n in m]
    show = list(dict.fromkeys(show))
    fig, ax = plt.subplots(figsize=(8, 3.6))
    pf = np.array([m[n]['per_fold_f1_at1'] for n in show])
    for k in range(pf.shape[1]):
        ax.plot(range(len(show)), pf[:, k], color=GRID, lw=1.2, zorder=1)
    for j, n in enumerate(show):
        ax.scatter([j] * pf.shape[1], pf[j], s=44, color=BLUE if n == best else (ORANGE if n.startswith('B0') else GRAY),
                   edgecolor=SURF, lw=1.5, zorder=3)
    ax.set_xticks(range(len(show)), [LABEL[n] for n in show], fontsize=8.5)
    ax.set_ylabel('fold별 F1 ±1초')
    ax.set_ylim(0, 0.9)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIG / 'per_fold.svg')
    plt.close(fig)

    # same-budget comparison: does the new score rank better at the frozen budget?
    same = {}
    for name in [n for n in m if m[n].get('scores')]:
        d = int(np.median([p['min_distance'] for p in m[name]['fold_params']]))
        s3, n3 = top_budget(clips, m[name]['scores'], fz_rate, d, 3)
        s1, _ = top_budget(clips, m[name]['scores'], fz_rate, d, 1)
        same[name] = dict(n_pred=n3, at3=s3, at1=s1)
    summary = dict(reference_rate_per_min=ref_rate, labeled_minutes=minutes, frozen_rate_per_min=fz_rate,
                   frozen_recall_ceiling=fz['n_pred'] / sum(len(c['refs']) for c in clips),
                   positive_rate=sum(len(c['refs']) for c in clips) / sum(c['labeled_s'] for c in clips),
                   same_budget_as_frozen=same,
                   table={n: {t: {k: round(v[k], 4) for k in ('precision', 'recall', 'f1', 'tp', 'fp', 'fn')} for t, v in m[n]['metrics'].items()}
                          | {'n_pred': m[n]['n_pred'], 'pred_per_min': m[n]['n_pred'] / minutes,
                             'fold_f1_at1': [round(x, 4) for x in m[n]['per_fold_f1_at1']],
                             'per_source_at3': {s: round(v['f1'], 4) for s, v in m[n]['per_source_at3'].items()}}
                          for n in names})
    (HERE / 'report/summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), 'utf8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'table'}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2].split(','))
