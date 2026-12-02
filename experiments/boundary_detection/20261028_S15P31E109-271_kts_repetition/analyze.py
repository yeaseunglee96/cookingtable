"""Figures and summary for a finished kts_repetition run. Reads result.json only,
plus 1fps frames decoded from the audit clips' local media for the case strips."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent
CASES = [('b518de8fd05f', 0), ('4f84fabb93bd', 8), ('72aee31d55be', 54), ('95baae1cfdfb', 89), ('72aee31d55be', 26)]
RATES_SHOWN = ('4', '20')


def font(repo):
    path = repo / 'experiments/boundary_detection/20261022_S15P31E109-134_ai50_best_embedding_signals/fonts/Pretendard-Regular.ttf'
    font_manager.fontManager.addfont(str(path))
    plt.rcParams['font.family'] = font_manager.FontProperties(fname=str(path)).get_name()
    plt.rcParams['axes.unicode_minus'] = False
    plt.rcParams['svg.fonttype'] = 'path'  # glyphs embedded as paths so the SVG keeps Pretendard
    return path


def curve_figure(r, out):
    rows = [c for c in r['curves'] if c['min_len'] == 1 and c['selector'] == 'rate']
    pen = [c for c in r['curves'] if c['min_len'] == 1 and c['selector'] == 'penalty' and c['human_per_min'] > 0]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    ax = axes[0]
    colors = {'1': '#08715b', '2': '#3a6ea5', '3': '#d9822b'}
    for k in ('1', '2', '3'):
        x = [c['human_per_min'] for c in rows]
        ax.plot(x, [c['stage_kts'][k]['f1'] for c in rows], '-o', color=colors[k], ms=4, label=f'KTS ±{k}초')
        ax.plot(x, [c['stage_random_f1'][k]['mean'] for c in rows], '--', color=colors[k], alpha=.55, label=f'같은 개수 무작위 ±{k}초')
    ax.scatter([c['human_per_min'] for c in pen], [c['stage_kts']['3']['f1'] for c in pen], marker='x', color='#242b2f', s=22, label='KTS 벌점 sweep ±3초', zorder=3)
    ax.axvline(3.89, color='#9aa3a8', lw=1); ax.text(3.95, .02, '사람 검수\n3.9/분', fontsize=8, color='#555')
    ax.axvline(r['relabel']['per_min'], color='#9aa3a8', lw=1, ls=':'); ax.text(r['relabel']['per_min'] - 4.2, .02, 'AI 재라벨\n밀도 19.4/분', fontsize=8, color='#555')
    ax.set_xlabel('분당 경계 수 (LLM 호출 수 대리 지표)'); ax.set_ylabel('micro F1')
    ax.set_title('단계 수준 — 정답: 사람 검수 16편 (reviewed:true)', fontsize=10)
    ax.set_ylim(0, .8); ax.grid(alpha=.3); ax.legend(fontsize=7, ncol=2, loc='upper right')
    ax = axes[1]
    x = [c['ai_per_min'] for c in rows]
    ax.plot(x, [c['action_kts']['1']['f1'] for c in rows], '-o', color='#08715b', ms=4, label='KTS ±1초')
    ax.plot(x, [c['action_random_f1']['1']['mean'] for c in rows], '--', color='#08715b', alpha=.55, label='같은 개수 무작위 ±1초')
    rule = r['repetition_rule']
    ax.scatter([rule['per_min']], [rule['action_f1_vs_relabel']['1']['f1']], marker='s', color='#8a5a9e', s=30, label='재라벨 + 반복 묶기 규칙', zorder=3)
    ax.scatter([r['relabel']['per_min']], [1.0], marker='*', color='#242b2f', s=60, label='재라벨 자체(정의상 1)', zorder=3)
    ax.set_xlabel('분당 경계 수'); ax.set_ylabel('micro F1')
    ax.set_title('동작 수준 — 정답: AI 재라벨 초안 10클립 (미검수)', fontsize=10)
    ax.set_ylim(0, 1.05); ax.grid(alpha=.3); ax.legend(fontsize=7, loc='lower right')
    fig.tight_layout()
    fig.savefig(out / 'curve.svg')
    plt.close(fig)


def case_strip(r, audit, clip, start, out):
    w = next(x for x in r['repetition_windows'] if x['clip'] == clip and x['start'] == start)
    c = next(x for x in audit['clips'] if x['clip'].startswith(clip))
    cap = cv2.VideoCapture(c['media'])
    lo, hi = max(0, int(w['start']) - 1), int(w['end']) + 1
    secs = [x for x in range(lo, hi + 1) if x < c['duration_s']][:16]
    frames = []
    for s in secs:
        cap.set(cv2.CAP_PROP_POS_MSEC, s * 1000.)
        ok, im = cap.read()
        # Downscale to 320px wide: experiments/ ignores PNG/JPG, so frames live inside the SVG.
        frames.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2RGB), (320, int(320 * im.shape[0] / im.shape[1])),
                                 interpolation=cv2.INTER_AREA) if ok else None)
    cap.release()
    label_at = {}
    for seg in c['segments']:
        for s in range(int(seg['start']), int(seg['end'])):
            label_at[s] = seg['label']
    ncol = min(8, len(secs)); nrow = -(-len(secs) // ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(2.0 * ncol, 1.75 * nrow + .5), squeeze=False)
    for ax in axes.flat[len(secs):]:
        ax.axis('off')
    cuts = {k: set(map(float, w['kts_interior_cuts'][k])) for k in RATES_SHOWN}
    allcuts = {}
    for k in RATES_SHOWN:
        row = next(x for x in r['curves'] if x['min_len'] == 1 and x['selector'] == 'rate' and str(x['value']) == k)
        allcuts[k] = set(row['ai_predictions_s'][clip])
    relabel = set(float(x['i']) for x in c['checks'])
    for ax, s, im in zip(axes.flat, secs, frames):
        if im is not None:
            ax.imshow(im)
        ax.set_xticks([]); ax.set_yticks([])
        inside = w['start'] <= s < w['end']
        for sp in ax.spines.values():
            sp.set_edgecolor('#8a5a9e' if inside else '#cccccc'); sp.set_linewidth(2 if inside else .5)
        marks = ''.join(['▲' if float(s) in allcuts['4'] else '', '△' if float(s) in allcuts['20'] else '', '|' if float(s) in relabel else ''])
        ax.set_title(f'{s}s {marks}', fontsize=8)
        ax.set_xlabel(label_at.get(s, '-')[:22], fontsize=7)
    fig.suptitle(f'{clip} {w["start"]:.0f}–{w["end"]:.0f}s 반복 교대 {w["segments"]}구간 ({" / ".join(w["labels"])}) — '
                 '\n보라 테두리=교대 구간 · |=AI 재라벨 경계(미검수) · ▲=KTS 4/분 경계 · △=KTS 20/분 경계', fontsize=8)
    fig.tight_layout()
    name = f'case_{clip}_{int(w["start"])}.svg'
    fig.savefig(out / name)
    plt.close(fig)
    return name


def summary(r):
    rows = [c for c in r['curves'] if c['min_len'] == 1 and c['selector'] == 'rate']
    best = {k: max(rows, key=lambda c: c['stage_kts'][k]['f1']) for k in ('1', '2', '3')}
    rep = {}
    for k in [str(c['value']) for c in rows]:
        kts = sum(len(w['kts_interior_cuts'][k]) for w in r['repetition_windows'])
        rnd = sum(w['random_interior_expected'][k] for w in r['repetition_windows'])
        zero = sum(not w['kts_interior_cuts'][k] for w in r['repetition_windows'])
        rep[k] = {'kts_interior_cuts': kts, 'random_expected': rnd, 'windows_without_cut': zero, 'windows': len(r['repetition_windows'])}
    return {'stage_best': {k: {'per_min': b['human_per_min'], 'f1': b['stage_kts'][k]['f1'],
                               'random_f1': b['stage_random_f1'][k]['mean'], 'random_p95': b['stage_random_f1'][k]['p95']}
                           for k, b in best.items()},
            'repetition_windows_by_rate': rep}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True)
    ap.add_argument('--repo', default=str(HERE.parents[2])); a = ap.parse_args()
    repo = Path(a.repo); run = HERE / 'runs' / a.run
    r = json.loads((run / 'result.json').read_text(encoding='utf-8'))
    audit = json.loads(Path(r['references']['action']['audit_data']).read_text(encoding='utf-8'))
    font(repo)
    figs = run / 'figures'; figs.mkdir(exist_ok=True)
    curve_figure(r, figs)
    names = [case_strip(r, audit, c, s, figs) for c, s in CASES]
    s = summary(r); s['case_figures'] = names
    (run / 'summary.json').write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(s, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
