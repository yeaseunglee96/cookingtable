"""Shared matplotlib style for benchmark and methodology reports.

Usage:
    from benchmark_style import apply, COLORS, bar_compare, line_trend, scatter_cost, save
    apply()

Report-wide palettes and chart helpers (S15P31E109-131):
    FAMILY_COLORS, EVENT_COLORS   fixed colours so a family or event type looks the same in every report
    timeline, heatmap, stacked_share, rank_bars, fig_height
    save() warns when any text is smaller than MIN_FONT_PT
"""
import warnings
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

FONT = 'Malgun Gothic'
COLORS = {
    'primary': '#08715b',   # proposed / highlighted method
    'baseline': '#9aa3a8',  # baselines and every other method
    'accent': '#d9822b',    # one secondary series when needed
    'ink': '#242b2f',
    'grid': '#d9e1e4',
}
SERIES = ['#08715b', '#d9822b', '#3a6ea5', '#8a5a9e', '#9aa3a8']
FIGSIZE = {'full': (6.3, 3.6), 'half': (3.1, 2.6)}  # inches; full = A4 text width
MIN_FONT_PT = 7  # smallest text that stays legible in a printed A4 report

# S1 feature families, as used by the S1 method benchmark report (fig8). Keys are the method_catalog
# "features" values; label() gives the Korean report name.
FAMILY_COLORS = {
    'Gemma embedding': '#08715b',
    'CLIP embedding': '#3a6ea5',
    'Colour/texture statistics': '#d9822b',
    'Pixel motion': '#8a5a9e',
    'Baseline/control': '#9aa3a8',
}
FAMILY_KO = {
    'Gemma embedding': 'Gemma 임베딩', 'CLIP embedding': 'CLIP 임베딩', 'Colour/texture statistics': '색·질감 통계',
    'Pixel motion': '픽셀 움직임', 'Baseline/control': '기준선',
}
# Cooking event types; no blue or red, which timelines reserve for candidates and misses.
EVENT_COLORS = {
    'add solid': '#6250d6', 'add liquid': '#eb6834', 'add seasoning': '#1baf7a', 'stir/mix': '#eda100',
    'flip/shake': '#e87ba4', 'leave to cook': '#008300', 'heat/prep': '#888780', 'serve/clear': '#242b2f',
    'other': '#b4b2a9',
}
EVENT_KO = {
    'add solid': '재료 투입', 'add liquid': '액체 투입', 'add seasoning': '양념·소량 투입', 'stir/mix': '젓기·섞기 시작',
    'flip/shake': '뒤집기·흔들기', 'leave to cook': '그대로 익히기', 'heat/prep': '불·예열', 'serve/clear': '담기·웍 정리',
    'other': '기타',
}
TIMELINE = {'truth': 'black', 'candidate': '#2a78d6', 'miss': '#eb6834', 'guide': '#c3c2b7', 'row': '#e1e0d9'}


def apply():
    mpl.rcParams.update({
        'font.family': FONT, 'font.size': 9, 'axes.unicode_minus': False,
        'axes.titlesize': 10, 'axes.titleweight': 'bold', 'axes.titlelocation': 'left',
        'axes.labelsize': 9, 'axes.labelcolor': COLORS['ink'], 'axes.edgecolor': COLORS['ink'],
        'axes.linewidth': 0.6, 'axes.spines.top': False, 'axes.spines.right': False,
        'axes.grid': True, 'grid.color': COLORS['grid'], 'grid.linewidth': 0.6,
        'axes.prop_cycle': mpl.cycler(color=SERIES),
        'xtick.color': COLORS['ink'], 'ytick.color': COLORS['ink'],
        'xtick.labelsize': 8, 'ytick.labelsize': 8,
        'legend.frameon': False, 'legend.fontsize': 8,
        'figure.dpi': 100, 'savefig.dpi': 200, 'savefig.bbox': 'tight',
        'lines.linewidth': 1.8, 'lines.markersize': 5,
    })


def label(key):
    """Korean report name for a family or event key; unknown keys pass through."""
    return FAMILY_KO.get(key) or EVENT_KO.get(key) or key


def fig_height(n_rows, per_row=0.24, extra=1.0, size='full'):
    """Figure size whose height grows with the number of rows, so labels stay at the default size."""
    return (FIGSIZE[size][0], max(FIGSIZE[size][1] * 0.6, per_row * n_rows + extra))


def bar_compare(labels, values, highlight=(), xlabel='', title='', size='full'):
    """Method comparison: horizontal bars, best on top, highlighted methods in primary."""
    order = sorted(range(len(values)), key=values.__getitem__)
    fig, ax = plt.subplots(figsize=FIGSIZE[size])
    colors = [COLORS['primary'] if labels[i] in highlight else COLORS['baseline'] for i in order]
    ax.barh([labels[i] for i in order], [values[i] for i in order], color=colors, height=0.6)
    for y, i in enumerate(order):
        ax.text(values[i], y, f' {values[i]:.3f}', va='center', fontsize=7.5, color=COLORS['ink'])
    ax.grid(axis='y', visible=False)
    ax.set_xlabel(xlabel); ax.set_title(title)
    return fig, ax


def line_trend(x, series, xlabel='', ylabel='', title='', size='full'):
    """Change over a setting (FPS, resolution, frames): one line per method."""
    fig, ax = plt.subplots(figsize=FIGSIZE[size])
    for name, ys in series.items():
        ax.plot(x, ys, marker='o', label=name)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel); ax.set_title(title)
    ax.legend(loc='best')
    return fig, ax


def scatter_cost(cost, score, labels, highlight=(), xlabel='', ylabel='', title='', size='full'):
    """Cost vs accuracy: up-left is better."""
    fig, ax = plt.subplots(figsize=FIGSIZE[size])
    for c, s, name in zip(cost, score, labels):
        hot = name in highlight
        ax.scatter(c, s, s=36 if hot else 18, color=COLORS['primary'] if hot else COLORS['baseline'], zorder=3)
        if hot:
            ax.annotate(name, (c, s), xytext=(4, 4), textcoords='offset points', fontsize=7.5)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel); ax.set_title(title)
    return fig, ax


def rank_bars(labels, values, groups, top=None, xlabel='', value_fmt='{:.3f}'):
    """Ranking coloured by family. With top=N only the best N rows are drawn; put the full list in a table.

    groups: family key per label (FAMILY_COLORS keys, unknown keys fall back to baseline grey).
    Height grows with the rows, so labels stay at 7.5 pt instead of shrinking.
    """
    order = sorted(range(len(values)), key=lambda i: -values[i])[: top or len(values)]
    fig, ax = plt.subplots(figsize=fig_height(len(order)))
    y = np.arange(len(order))[::-1]
    ax.barh(y, [values[i] for i in order], color=[FAMILY_COLORS.get(groups[i], COLORS['baseline']) for i in order], height=0.68)
    for yy, i in zip(y, order):
        ax.text(values[i], yy, ' ' + value_fmt.format(values[i]), va='center', fontsize=7.5, color=COLORS['ink'])
    ax.set_yticks(y, [labels[i] for i in order], fontsize=7.5)
    ax.set_xlabel(xlabel)
    ax.grid(axis='y', visible=False)
    seen = [g for g in FAMILY_COLORS if g in {groups[i] for i in order}]
    ax.legend(handles=[Patch(color=FAMILY_COLORS[g], label=label(g)) for g in seen], loc='upper center',
              bbox_to_anchor=(0.5, -0.5 / fig.get_size_inches()[1]), ncol=len(seen), fontsize=7.5)
    return fig, ax


def stacked_share(labels, parts, colors=None, xlabel='비율', percent=True):
    """One horizontal bar per label, split into parts that sum to the bar (e.g. share by event type).

    parts: {part name: [value per label]}. colors: {part name: colour}; EVENT_COLORS keys are used when present.
    """
    fig, ax = plt.subplots(figsize=fig_height(len(labels), per_row=0.42, extra=1.4))
    y = np.arange(len(labels))[::-1]
    left = np.zeros(len(labels))
    for name, vals in parts.items():
        c = (colors or {}).get(name) or EVENT_COLORS.get(name)
        ax.barh(y, vals, left=left, height=0.6, color=c, label=label(name))
        left += np.asarray(vals, dtype=float)
    for yy, total in zip(y, left):
        ax.text(total, yy, f' {total:.0%}' if percent else f' {total:.2f}', va='center', fontsize=7.5)
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis='y', visible=False)
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.18), ncol=3, fontsize=7.5)
    return fig, ax


def heatmap(values, row_labels, col_labels, vmin=0, vmax=1, fmt='{:.2f}', cmap='Blues', note=''):
    """Rows x columns grid with the value written in each cell. NaN cells show '–'.

    Size follows the grid so cell text stays at 7.5 pt; for two answer sets draw two heatmaps one above the
    other rather than side by side.
    """
    m = np.asarray(values, dtype=float)
    fig, ax = plt.subplots(figsize=(FIGSIZE['full'][0], max(1.8, 0.3 * m.shape[0] + 1.1)))
    ax.imshow(np.ma.masked_invalid(m), cmap=cmap, vmin=vmin, vmax=vmax, aspect='auto')
    mid = vmin + 0.6 * (vmax - vmin)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            v = m[i, j]
            ax.text(j, i, '–' if np.isnan(v) else fmt.format(v), ha='center', va='center', fontsize=7.5,
                    color=COLORS['baseline'] if np.isnan(v) else ('white' if v > mid else COLORS['ink']))
    ax.set_xticks(range(m.shape[1]), col_labels, fontsize=7.5)
    ax.xaxis.tick_top()
    ax.set_yticks(range(m.shape[0]), row_labels, fontsize=7.5)
    ax.grid(False)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    if note:
        fig.text(0.01, 0.0, note, fontsize=7.5, color=COLORS['ink'])
    return fig, ax


def match_one_to_one(truth, cand, tol):
    """Greedy one-to-one matching, closest pairs first. Returns (matched candidate set, missed truth list)."""
    pairs = sorted((abs(t - c), i, j) for i, t in enumerate(truth) for j, c in enumerate(cand) if abs(t - c) <= tol)
    used_t, used_c = set(), set()
    for _, i, j in pairs:
        if i not in used_t and j not in used_c:
            used_t.add(i); used_c.add(j)
    return {cand[j] for j in used_c}, [t for i, t in enumerate(truth) if i not in used_t]


def timeline(truth, rows, duration, tol=5.0, truth_label='정답', score=True):
    """Boundary timeline in the team review format.

    truth: answer boundary times (s). rows: [(name, candidate times)], drawn top to bottom under the answers.
    Black ticks = answers, blue solid = candidate matched one-to-one within tol, blue dashed = not matched,
    orange x = missed answer. Keep rows to about four; for long videos crop with ax.set_xlim(a, b).
    """
    n = len(rows) + 1
    fig, ax = plt.subplots(figsize=(FIGSIZE['full'][0], 0.55 * n + 0.9))
    c = TIMELINE
    for t in truth:
        ax.plot([t, t], [0.15, n - 1.05], color=c['guide'], lw=0.6, alpha=0.7, zorder=0)
        ax.plot([t, t], [n - 1 + 0.18, n - 1 + 0.82], color=c['truth'], lw=1.8, solid_capstyle='butt', zorder=2)
    labels = [f'{truth_label} ({len(truth)})']
    for k, (name, cand) in enumerate(rows):
        y = n - 2 - k
        hit, missed = match_one_to_one(list(truth), list(cand), tol)
        ax.plot([0, duration], [y + 0.02, y + 0.02], color=c['row'], lw=0.6, zorder=0)
        for u in cand:
            ok = u in hit
            ax.plot([u, u], [y + 0.2, y + 0.8], color=c['candidate'], lw=1.5, ls='-' if ok else (0, (1.6, 1.4)),
                    alpha=1 if ok else 0.65, zorder=2)
        ax.scatter(missed, [y + 0.5] * len(missed), marker='x', s=22, color=c['miss'], linewidths=1.3, zorder=3)
        if score and (truth or cand):
            tp = len(hit)
            p = tp / len(cand) if cand else 0
            r = tp / len(truth) if truth else 0
            labels.append(f'{name}\nP {p:.2f} · R {r:.2f} · F1 {2 * tp / (len(truth) + len(cand)):.2f}')
        else:
            labels.append(name)
    ax.set_yticks([n - 0.5 - k for k in range(n)], labels, fontsize=7.5)
    ax.set_xlim(0, duration)
    ax.set_ylim(0, n)
    step = 60 if duration > 240 else 30 if duration > 90 else 10
    ticks = np.arange(0, duration + 1, step)
    ax.set_xticks(ticks, [f'{int(t // 60)}:{int(t % 60):02d}' for t in ticks])
    ax.set_xlabel('영상 시각 (분:초)')
    ax.tick_params(axis='y', length=0)
    ax.grid(False)
    for sp in ('left', 'right', 'top'):
        ax.spines[sp].set_visible(False)
    handles = [Line2D([], [], color=c['truth'], lw=1.8, label='정답 경계'),
               Line2D([], [], color=c['candidate'], lw=1.5, label=f'후보 (±{tol:g}초 매칭)'),
               Line2D([], [], color=c['candidate'], lw=1.5, ls=(0, (1.6, 1.4)), alpha=0.65, label='후보 (매칭 안 됨)'),
               Line2D([], [], marker='x', ls='', color=c['miss'], label='놓친 정답')]
    ax.legend(handles=handles, loc='upper center', bbox_to_anchor=(0.5, -0.32 if n <= 3 else -0.2), ncol=4, fontsize=7.5)
    return fig, ax


def small_text(fig, min_pt=MIN_FONT_PT):
    """Texts in the figure smaller than min_pt, as [(size, text)]."""
    out = []
    for t in fig.findobj(mpl.text.Text):
        if t.get_visible() and t.get_text().strip() and t.get_fontsize() < min_pt - 1e-6:
            out.append((round(t.get_fontsize(), 1), t.get_text()[:40]))
    return out


def save(fig, path):
    """Save PNG for Word and SVG for HTML with the same name. Warns about text below MIN_FONT_PT."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    small = small_text(fig)
    if small:
        warnings.warn(f'{path.name}: {len(small)} text(s) below {MIN_FONT_PT} pt, e.g. {small[:3]}', stacklevel=2)
    fig.savefig(path.with_suffix('.png'))
    fig.savefig(path.with_suffix('.svg'))
    plt.close(fig)
