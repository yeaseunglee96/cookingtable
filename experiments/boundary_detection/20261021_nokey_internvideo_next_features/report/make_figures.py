"""Figures and tables for report/report.md, rebuilt from the scored runs (no model calls, no new scoring
except the paired bootstraps and the boundary-distance breakdown, which re-use the s1bench matcher).

    python report/make_figures.py        (computer_vision env, from the experiment folder or repo root)

Uses the team chart module tools/reports/benchmark_style.py (S15P31E109-131). Set BENCHMARK_STYLE_DIR to
use another copy. Writes report/figures/*.png|svg and report/data/*.csv, and prints the key numbers.
"""
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2]
RUNS = HERE / 'runs'
HEADS = ROOT / 'experiments/boundary_detection/20261021_nokey_egemma_learned_head/runs'
OUT = HERE / 'report'
sys.path.insert(0, os.environ.get('BENCHMARK_STYLE_DIR', str(ROOT / 'tools/reports')))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(HERE))
import run as R  # noqa: E402  (repo s1bench copy, spreadsheet loader)
from s1bench.evaluate import match  # noqa: E402

bs.FAMILY_COLORS.update({'InternVideo-Next embedding': '#b5338a', 'Learned model': '#1f3b57'})
bs.FAMILY_KO.update({'InternVideo-Next embedding': 'InternVideo-Next 임베딩', 'Learned model': '학습 모델(라벨 학습)'})
NAMES = {
    'egemma_kts_1fps': 'KTS', 'egemma_local_similarity_1fps': '국소 유사도', 'egemma_window_change_1fps': '창 변화(3초)',
    'egemma_tree_1fps': 'VideoTree', 'egemma_grouping_1fps': '그룹화', 'ptt_rbf_pelt_budget': 'PELT (RBF)', 'ptt_l2_pelt_budget': 'PELT (L2)',
    'ptt_rbf_tree': '분할 트리 (RBF)', 'ptt_l2_tree': '분할 트리 (L2)', 'ptt_kmeans_tree': 'k-평균 트리', 'ptt_flat_kmeans_ranked': '평면 k-평균',
    'ptt_twfinch': 'TW-FINCH', 'ptt_visual_peaks': '시각 피크', 'clip_kts_1fps': 'KTS', 'clip_local_similarity_1fps': '국소 유사도',
    'clip_pelt_budget': 'PELT (L2, 최소 3)', 'clip_rbf_pelt_budget': 'PELT (RBF, 최소 3)', 'uniform': '균일 간격',
}


def disp(m):
    if m.startswith('ivn_head_'):
        return f'IVN · 학습 헤드 {m[9]} (Dataset 라벨)'
    if m.startswith('egemma_head_'):
        return f'Gemma · 학습 헤드 {m[12]} (Dataset 라벨)'
    for pre, lab in [('ivn_clip__', 'IVN 4초 클립 · '), ('ivn_centre__', 'IVN 중앙 프레임 · ')]:
        if m.startswith(pre):
            return lab + NAMES.get(m[len(pre):], m[len(pre):])
    if m.startswith(('egemma_', 'ptt_')):
        return 'Gemma · ' + NAMES.get(m, m)
    if m.startswith('clip_'):
        return 'CLIP · ' + NAMES.get(m, m)
    return NAMES.get(m, m)


def family(m):
    if m.startswith(('ivn_head', 'egemma_head', 'learn_')):
        return 'Learned model'
    if m.startswith(('ivn_', 'wc_ivn')):
        return 'InternVideo-Next embedding'
    if m.startswith(('egemma_', 'ptt_')):
        return 'Gemma embedding'
    if m.startswith('clip_'):
        return 'CLIP embedding'
    if m == 'uniform':
        return 'Baseline/control'
    if any(k in m for k in ['frame_difference', 'optical_flow', 'flowgebd', 'multiscale', 'motion', 'gray_adjacent', 'entry']):
        return 'Pixel motion'
    return 'Colour/texture statistics'


def sheet(run, ref='spreadsheet'):
    """{(method, budget, tol): f1} from run.py spreadsheet output."""
    d = {}
    with (RUNS / run / 'summary_spreadsheet.csv').open(encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['reference'] == ref:
                d[(r['method'], r['budget_per_min'], float(r['tolerance_s']))] = float(r['f1'])
    return d


def starts(path):
    d = {}
    with path.open(encoding='utf-8') as f:
        for r in csv.DictReader(f):
            d[(r['method'], r['budget_per_min'], float(r['tolerance_s']))] = float(r['f1'])
    return d


def write_csv(name, rows):
    (OUT / 'data').mkdir(parents=True, exist_ok=True)
    with (OUT / 'data' / name).open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def save(fig, name):
    bs.save(fig, OUT / 'figures' / name)


# --- paired bootstrap on candidates of one run (13 spreadsheet videos) ------------------------------------
def load_cands(run):
    out = {}
    for p in sorted((RUNS / run / 'candidates').glob('*.json')):
        r = json.loads(p.read_text(encoding='utf-8'))
        out[r['video_id']] = r['methods']
    return out


SHEETS = {}
with (R.SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
    for r in csv.DictReader(f):
        if r['in_dataset'] == 'True':
            SHEETS[r['video_id']] = r
SAMPLES = {s.video_id: s for s in R.load_manifest(ROOT)}
GT = {v: R.sheet_boundaries(R.SHEETS / SHEETS[v]['labels_csv']) for v in SHEETS}


def paired(cands, a, b, budget, tol, reps=5000, seed=1):
    vids = sorted(cands)
    st = {m: {v: (match(GT[v], cands[v][m][budget], tol)['found'], len(cands[v][m][budget]), len(GT[v])) for v in vids} for m in (a, b)}
    groups = {v: SAMPLES[v].source_group for v in vids}
    ug = sorted(set(groups.values()))
    rng = np.random.default_rng(seed)

    def f1(m, sel):
        f = sum(st[m][v][0] for v in sel); c = sum(st[m][v][1] for v in sel); l = sum(st[m][v][2] for v in sel)
        p, r = f / c, f / l
        return 2 * p * r / (p + r)
    draws = [sum(([v for v in vids if groups[v] == g] for g in rng.choice(ug, len(ug))), []) for _ in range(reps)]
    d = np.array([f1(a, s) - f1(b, s) for s in draws])
    return f1(a, vids) - f1(b, vids), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def main():
    bs.apply()
    key = {}
    # 1. Overall ranking, spreadsheet 13 videos, 4/min +-5 s (all runs share videos, labels and matcher)
    s13 = sheet('20261021_ivn_sheets13_all_v1')
    extra = {'wc_ivnclip_w2': (sheet('20261022_window_sweep_v1'), 'IVN 4초 클립 · 창 변화(2초)'),
             'learn_gbm': (sheet('20261022_learned_fusion_v1'), '학습 융합 · 부스팅 트리 (시트 라벨)'),
             'learn_tcn': (sheet('20261022_learned_fusion_v1'), '학습 융합 · TCN (시트 라벨)'),
             'learn_logreg': (sheet('20261022_learned_fusion_v1'), '학습 융합 · 로지스틱 (시트 라벨)')}
    rows = []
    dup = ('__clip_kts_1fps', '__clip_local_similarity_1fps')  # same algorithm as the egemma_* row on the same vectors
    for m in sorted({k[0] for k in s13}):
        if m.startswith('ivn_') and m.endswith(dup):
            continue
        rows.append(dict(method=m, label=disp(m), family=family(m), **{f'f1_{b}pm_{t:g}s': s13[(m, b, t)] for b in '248' for t in (1.0, 3.0, 5.0)}))
    for m, (d, lab) in extra.items():
        rows.append(dict(method=m, label=lab, family=family(m), **{f'f1_{b}pm_{t:g}s': d[(m, b, t)] for b in '248' for t in (1.0, 3.0, 5.0)}))
    rows.sort(key=lambda r: -r['f1_4pm_5s'])
    write_csv('ranking_spreadsheet13.csv', rows)
    shown = rows[:15]
    for fam in ['Gemma embedding', 'CLIP embedding', 'Colour/texture statistics', 'Pixel motion']:
        shown += [next(r for r in rows if r['family'] == fam)]
    shown += [r for r in rows if r['method'] in ('ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'egemma_head_D_tcn', 'uniform')]
    seen = set(); shown = [r for r in shown if not (r['method'] in seen or seen.add(r['method']))]
    fig, ax = bs.rank_bars([r['label'] for r in shown], [r['f1_4pm_5s'] for r in shown], [r['family'] for r in shown],
                           xlabel='F1 (분당 4개, ±5초, 스프레드시트 정답 13편)')
    ax.set_xlim(0.4, 0.78)
    save(fig, 'fig01_ranking_spreadsheet13')
    key['ranking_top5'] = [(r['label'], round(r['f1_4pm_5s'], 3)) for r in rows[:5]]
    key['n_methods_ranked'] = len(rows)

    # 2. Same detector, different encoder (spreadsheet 13 and Dataset 15)
    a15 = starts(RUNS / '20261021_ivn_allmethods_v1/summary_starts.csv')
    dets = [('KTS', 'egemma_kts_1fps', 'clip_kts_1fps'), ('PELT (RBF)', 'ptt_rbf_pelt_budget', 'clip_rbf_pelt_budget'),
            ('PELT (L2)', 'ptt_l2_pelt_budget', 'clip_pelt_budget'), ('국소 유사도', 'egemma_local_similarity_1fps', 'clip_local_similarity_1fps'),
            ('창 변화(3초)', 'egemma_window_change_1fps', None)]
    encs = [('Gemma 프레임', lambda g, c: g), ('CLIP 크롭', lambda g, c: c), ('IVN 중앙 프레임', lambda g, c: 'ivn_centre__' + g),
            ('IVN 4초 클립', lambda g, c: 'ivn_clip__' + g)]
    enc_rows = []
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.9), sharey=True)
    for ax, (lab, d) in zip(axes, [('스프레드시트 13편', s13), ('Dataset 15편', a15)]):
        x = np.arange(len(dets)); w = 0.2
        for k, (en, f) in enumerate(encs):
            vals = []
            for name, g, c in dets:
                m = f(g, c)
                vals.append(d.get((m, '4', 5.0), np.nan) if m else np.nan)
                enc_rows.append(dict(labels=lab, detector=name, encoder=en, method=m or '', f1_4pm_5s=vals[-1]))
            ax.bar(x + (k - 1.5) * w, vals, w, color=['#08715b', '#3a6ea5', '#e8a0c8', '#b5338a'][k], label=en)
        ax.set_xticks(x, [n for n, _, _ in dets], fontsize=7.5, rotation=20)
        ax.set_ylim(0.5, 0.78); ax.set_xlabel(lab); ax.grid(axis='x', visible=False)
    axes[0].set_ylabel('F1 (분당 4개, ±5초)')
    axes[1].legend(loc='upper right', fontsize=7.5)
    save(fig, 'fig02_encoder_compare')
    write_csv('encoder_compare.csv', enc_rows)

    # 3. Learned heads on Gemma, Dataset 32 videos
    h32 = starts(HEADS / '20261021_bcd_v1/summary_starts.csv')
    series = {disp(m): [h32[(m, b, 5.0)] for b in '248'] for m in ['egemma_head_B_tcn', 'egemma_head_C_tcn', 'egemma_head_D_tcn']}
    series.update({'Gemma · PELT (RBF)': [h32[('ptt_rbf_pelt_budget', b, 5.0)] for b in '248'], 'Gemma · KTS': [h32[('egemma_kts_1fps', b, 5.0)] for b in '248'],
                   '균일 간격': [h32[('uniform', b, 5.0)] for b in '248']})
    fig, ax = bs.line_trend([2, 4, 8], series, xlabel='분당 후보 수', ylabel='F1 (±5초, Dataset 32편)')
    ax.set_xticks([2, 4, 8])
    save(fig, 'fig03_gemma_heads_dataset32')
    write_csv('gemma_heads_dataset32.csv', [dict(method=k, f1_2pm=v[0], f1_4pm=v[1], f1_8pm=v[2]) for k, v in series.items()])

    # 4. IVN vs Gemma learned heads, Dataset labels 15 videos
    i15 = starts(RUNS / '20261021_ivn_large_v1/summary_starts.csv')
    ms = ['ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'egemma_head_D_tcn', 'ivn_head_B_tcn', 'ivn_head_D_tcn', 'ivn_clip_kts_1fps']
    labs = ['Gemma · PELT (RBF)', 'Gemma · KTS', 'Gemma · 학습 헤드 D', 'IVN · 학습 헤드 B', 'IVN · 학습 헤드 D', 'IVN 4초 클립 · KTS']
    fig, ax = plt.subplots(figsize=(6.3, 2.8))
    x = np.arange(3); w = 0.13
    cols = ['#08715b', '#5aa58f', '#1f3b57', '#d97bb0', '#b5338a', '#e8a0c8']
    rows4 = []
    for k, (m, lab) in enumerate(zip(ms, labs)):
        vals = [i15[(m, b, 5.0)] for b in '248']
        rows4.append(dict(method=m, label=lab, f1_2pm=vals[0], f1_4pm=vals[1], f1_8pm=vals[2]))
        ax.bar(x + (k - 2.5) * w, vals, w, color=cols[k], label=lab)
    ax.set_xticks(x, ['분당 2개', '분당 4개', '분당 8개']); ax.set_ylim(0.4, 0.72); ax.set_ylabel('F1 (±5초, Dataset 15편)')
    ax.grid(axis='x', visible=False); ax.legend(ncol=3, fontsize=7.5, loc='upper center', bbox_to_anchor=(0.5, -0.12))
    save(fig, 'fig04_heads_ivn_vs_gemma15')
    write_csv('heads_ivn_vs_gemma15.csv', rows4)

    # 5. Pre-pooling variants heatmap (spreadsheet 13, 4/min +-5 s)
    v = sheet('20261022_ivn_variants_all_v1')
    vm = ['egemma_window_change_1fps', 'egemma_local_similarity_1fps', 'egemma_kts_1fps', 'ptt_rbf_pelt_budget', 'ptt_l2_pelt_budget',
          'ptt_l2_tree', 'ptt_rbf_tree', 'egemma_tree_1fps', 'ptt_twfinch', 'ptt_visual_peaks']
    vr = [('layer8', '8층'), ('layer12', '12층'), ('layer16', '16층'), ('layer20', '20층'), ('layer24', '24층 (=중앙 프레임)'),
          ('grid2', '2×2 격자'), ('grid4', '4×4 격자'), ('clip', '4초 클립 평균'), ('pooled', '모델 자체 풀링')]
    grid, vrows = [], []
    for k, lab in vr:
        pre = 'ivn_clip__' if k == 'clip' else f'ivnv_{k}__'
        vals = [v[(pre + m, '4', 5.0)] for m in vm]
        grid.append(vals); vrows.append(dict(variant=lab, **{NAMES[m]: x for m, x in zip(vm, vals)}))
    for s, lab in [('pchg12_mean', '패치 변화 12층'), ('pchg24_top', '패치 변화 24층 상위 1/4')]:
        val = v[(f'ivnv_{s}__peaks', '4', 5.0)]
        grid.append([val] + [np.nan] * (len(vm) - 1)); vrows.append(dict(variant=lab, **{NAMES[vm[0]]: val}))
    fig, ax = bs.heatmap(grid, [r['variant'] for r in vrows], [NAMES[m] for m in vm], vmin=0.5, vmax=0.75, fmt='{:.3f}',
                         note=f"Gemma · PELT (RBF) = {s13[('ptt_rbf_pelt_budget', '4', 5.0)]:.3f}. 패치 변화 점수는 방법 없이 점수 피크만 씀(첫 열).")
    ax.tick_params(axis='x', labelrotation=30)
    save(fig, 'fig05_prepooling_variants')
    write_csv('prepooling_variants.csv', vrows)

    # 6. Window sweep (spreadsheet 13)
    ws = sheet('20261022_window_sweep_v1')
    W = [1, 2, 3, 4, 5, 6, 8, 10, 15]
    feats = [('ivnclip', 'IVN 4초 클립'), ('ivnpooled', 'IVN 모델 풀링'), ('ivncentre', 'IVN 중앙 프레임'), ('gemma', 'Gemma 프레임')]
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.7))
    wrows = []
    for ax, tol in zip(axes, [5.0, 1.0]):
        for (f, lab), c in zip(feats, ['#b5338a', '#d97bb0', '#e8a0c8', '#08715b']):
            vals = [ws[(f'wc_{f}_w{w}', '4', tol)] for w in W]
            ax.plot(W, vals, marker='o', color=c, label=lab, markersize=3.5)
            wrows += [dict(features=lab, window_s=w, tolerance_s=tol, f1_4pm=x) for w, x in zip(W, vals)]
        ax.axhline(ws[('ptt_rbf_pelt_budget', '4', tol)], color=bs.COLORS['baseline'], ls='--', lw=1)
        ax.set_xlabel('창 크기 w (초)'); ax.set_ylabel(f'F1 (분당 4개, ±{tol:g}초)')
    axes[0].legend(fontsize=7.5)
    save(fig, 'fig06_window_sweep')
    write_csv('window_sweep.csv', wrows)

    # 7. Window x peak-spacing heatmap, IVN clip
    gs = sheet('20261022_gap_sweep_v1')
    G = [1, 2, 3, 4, 5, 6, 8]; WW = [1, 2, 3, 4, 6]
    gridg = [[gs[(f'wc_ivnclip_w{w}_g{g}', '4', 5.0)] for g in G] for w in WW]
    fig, ax = bs.heatmap(gridg, [f'창 {w}초' for w in WW], [f'간격 {g}초' for g in G], vmin=0.6, vmax=0.75, fmt='{:.3f}')
    save(fig, 'fig07_gap_by_window')
    write_csv('gap_by_window_ivnclip.csv', [dict(window_s=w, **{f'gap_{g}s': x for g, x in zip(G, r)}) for w, r in zip(WW, gridg)])

    # 8. KTS / PELT parameter grid vs window change
    ps = sheet('20261022_param_sweep_v1')
    fams = {'KTS': [k for k in {m for m, _, _ in ps} if k.startswith('kts_')], 'PELT': [k for k in {m for m, _, _ in ps} if k.startswith('pelt_')],
            '창 변화': [k for k in {m for m, _, _ in ps} if k.startswith('wc_')]}
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.4), sharey=True)
    prow = []
    for ax, tol in zip(axes, [5.0, 1.0]):
        for y, (fam, ms_) in enumerate(fams.items()):
            vals = sorted(ps[(m, '4', tol)] for m in ms_)
            jit = np.linspace(-0.18, 0.18, len(vals))
            ax.scatter(vals, [2 - y + j for j in jit], s=12, color=['#3a6ea5', '#d9822b', '#b5338a'][y], alpha=0.8)
            ax.scatter([vals[-1]], [2 - y + jit[-1]], s=40, facecolor='none', edgecolor=bs.COLORS['ink'], lw=1)
            prow += [dict(detector=fam, setting=m, tolerance_s=tol, f1_4pm=ps[(m, '4', tol)]) for m in ms_]
        ax.axvline(ps[('ptt_rbf_pelt_budget', '4', tol)], color=bs.COLORS['baseline'], ls='--', lw=1)
        ax.set_yticks([2, 1, 0], list(fams)); ax.set_xlabel(f'F1 (분당 4개, ±{tol:g}초)'); ax.grid(axis='y', visible=False)
    save(fig, 'fig08_kts_pelt_vs_window')
    write_csv('kts_pelt_window_params.csv', prow)

    # 9. Score fusion
    fu = sheet('20261022_fusion_v1')
    frows = [m for m in sorted({m for m, _, _ in fu}) if m.startswith('fuse_')]
    flab = {'fuse_ivn': 'IVN 단독', 'fuse_gemma': 'Gemma 단독', 'fuse_clip': 'CLIP 단독', 'fuse_hist': '색 히스토그램 단독', 'fuse_motion': '움직임 단독',
            'fuse_ivn+gemma': 'IVN + Gemma', 'fuse_ivn+clip': 'IVN + CLIP', 'fuse_ivn+hist': 'IVN + 색', 'fuse_ivn+motion': 'IVN + 움직임',
            'fuse_ivn+hist+motion': 'IVN + 색 + 움직임', 'fuse_all5': '다섯 신호 모두', 'fuse_cv_weights': '교차검증 가중치'}
    fig, ax = bs.bar_compare([flab[m] for m in frows], [fu[(m, '4', 5.0)] for m in frows], highlight=('IVN 단독',), xlabel='F1 (분당 4개, ±5초, 스프레드시트 13편)')
    ax.set_xlim(0.55, 0.77)
    save(fig, 'fig09_score_fusion')
    write_csv('score_fusion.csv', [dict(row=flab[m], **{f'f1_{b}pm_{t:g}s': fu[(m, b, t)] for b in '248' for t in (1.0, 5.0)}) for m in frows])

    # 10. Learned fusion vs IVN alone, paired bootstrap
    lc = load_cands('20261022_learned_fusion_v1')
    lrows = []
    for m, lab in [('learn_gbm', '부스팅 트리'), ('learn_tcn', 'TCN'), ('learn_logreg', '로지스틱 회귀')]:
        for b, tol in [('4', 1.0), ('4', 5.0), ('8', 1.0), ('8', 5.0)]:
            d, lo, hi = paired(lc, m, 'fuse_ivn', b, tol)
            lrows.append(dict(model=lab, budget=b, tolerance_s=tol, diff_vs_ivn=d, ci_low=lo, ci_high=hi))
    write_csv('learned_vs_ivn_paired.csv', lrows)
    fig, ax = plt.subplots(figsize=(6.3, 2.6))
    conds = [('4', 1.0), ('4', 5.0), ('8', 1.0), ('8', 5.0)]
    for k, lab in enumerate(['부스팅 트리', 'TCN', '로지스틱 회귀']):
        rr = [r for r in lrows if r['model'] == lab]
        xs = np.arange(len(conds)) + (k - 1) * 0.22
        ax.errorbar(xs, [r['diff_vs_ivn'] for r in rr], yerr=[[r['diff_vs_ivn'] - r['ci_low'] for r in rr], [r['ci_high'] - r['diff_vs_ivn'] for r in rr]],
                    fmt='o', color=['#1f3b57', '#d9822b', '#9aa3a8'][k], capsize=2, label=lab, markersize=4)
    ax.axhline(0, color=bs.COLORS['ink'], lw=0.8)
    ax.set_xticks(range(len(conds)), [f'분당 {b}개 ±{t:g}초' for b, t in conds]); ax.set_ylabel('F1 차이 (학습 - IVN 단독)')
    ax.grid(axis='x', visible=False); ax.legend(fontsize=7.5, ncol=3, loc='upper center', bbox_to_anchor=(0.5, -0.14))
    save(fig, 'fig10_learned_vs_ivn')
    key['learned_vs_ivn'] = [(r['model'], r['budget'], r['tolerance_s'], round(r['diff_vs_ivn'], 3), round(r['ci_low'], 3), round(r['ci_high'], 3)) for r in lrows]

    # 11. Learning curve
    lcp = RUNS / '20261022_learning_curve_v1/learning_curve.csv'
    if lcp.exists():
        with lcp.open(encoding='utf-8') as f:
            lrc = list(csv.DictReader(f))
        fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.7), sharex=True)
        curve_rows = []
        for ax, col, tol in zip(axes, ['4/1', '4/5'], [1.0, 5.0]):
            for k, (m, lab) in enumerate([('gbm', '부스팅 트리'), ('tcn', 'TCN'), ('logreg', '로지스틱 회귀')]):
                pts = {}
                for r in lrc:
                    if r['model'] == m:
                        pts.setdefault(int(r['size']), []).append((float(r['mean_train_videos']), float(r[col])))
                xs = [np.mean([p[0] for p in pts[s]]) for s in sorted(pts)]
                ys = [np.mean([p[1] for p in pts[s]]) for s in sorted(pts)]
                sd = [np.std([p[1] for p in pts[s]]) for s in sorted(pts)]
                ax.errorbar(xs, ys, yerr=sd, marker='o', markersize=3.5, capsize=2, color=['#1f3b57', '#d9822b', '#9aa3a8'][k], label=lab)
                curve_rows += [dict(model=lab, tolerance_s=tol, mean_train_videos=a, f1_4pm=b_, sd_over_repeats=c) for a, b_, c in zip(xs, ys, sd)]
            ax.axhline(sheet('20261022_fusion_v1')[('fuse_ivn', '4', tol)], color='#b5338a', ls='--', lw=1, label='IVN 창 변화 (학습 없음)')
            ax.axhline(s13[('ptt_rbf_pelt_budget', '4', tol)], color=bs.COLORS['baseline'], ls=':', lw=1, label='Gemma · PELT')
            ax.set_xlabel('학습 영상 수 (폴드 평균)'); ax.set_ylabel(f'F1 (분당 4개, ±{tol:g}초)')
        h, l = axes[0].get_legend_handles_labels()
        fig.legend(h, l, loc='upper center', bbox_to_anchor=(0.5, 0.02), ncol=5, fontsize=7.5)
        save(fig, 'fig11_learning_curve')
        write_csv('learning_curve_summary.csv', curve_rows)
        key['learning_curve'] = [(r['model'], r['tolerance_s'], round(r['mean_train_videos'], 1), round(r['f1_4pm'], 3)) for r in curve_rows]

    # 12. Why window change wins: recall by distance to the nearest neighbouring boundary
    pc = load_cands('20261022_param_sweep_v1')
    mech = []
    bins = [('≤4초', 0, 4), ('4–8초', 4, 8), ('>8초', 8, 1e9)]
    for m, lab in [('wc_w2_g3', '창 변화 (2초)'), ('kts_linear_min3', 'KTS'), ('pelt_rbf0.5_min2', 'PELT (RBF)')]:
        hit = {b[0]: [0, 0] for b in bins}
        errs = []
        for vid, meth in pc.items():
            gt = GT[vid]
            mt = match(gt, meth[m]['4'], 5.0)
            got = {x['label_boundary_s'] for x in mt['matches']}
            errs += [x['error_s'] for x in mt['matches']]
            for i, t in enumerate(gt):
                nb = min([abs(t - o) for j, o in enumerate(gt) if j != i] or [1e9])
                name = next(b[0] for b in bins if b[1] < nb <= b[2] or (b[1] == 0 and nb <= b[2]))
                hit[name][1] += 1; hit[name][0] += t in got
        mech.append(dict(method=lab, **{f'recall_neighbour_{k}': h[0] / h[1] for k, h in hit.items()}, **{f'n_{k}': h[1] for k, h in hit.items()},
                         mean_abs_error_s=float(np.mean(errs)), share_within_1s=float(np.mean(np.array(errs) <= 1))))
    write_csv('mechanism_recall_by_neighbour.csv', mech)
    fig, ax = plt.subplots(figsize=(6.3, 2.5))
    x = np.arange(len(bins)); w = 0.26
    for k, r in enumerate(mech):
        ax.bar(x + (k - 1) * w, [r[f'recall_neighbour_{b[0]}'] for b in bins], w, color=['#b5338a', '#3a6ea5', '#d9822b'][k], label=r['method'])
    ax.set_xticks(x, [f'이웃 경계까지 {b[0]} (n={mech[0]["n_" + b[0]]})' for b in bins]); ax.set_ylabel('재현율 (분당 4개, ±5초)')
    ax.set_ylim(0, 1.05); ax.grid(axis='x', visible=False); ax.legend(fontsize=7.5)
    save(fig, 'fig12_recall_by_neighbour')
    key['mechanism'] = mech

    # 13. Example timeline (spreadsheet labels): IVN window change vs Gemma PELT vs boosted trees
    vid = 'sha256-237df28acd31'
    lf = load_cands('20261022_learned_fusion_v1')[vid]
    dur = json.loads((RUNS / '20261022_learned_fusion_v1/candidates' / f'{vid}.json').read_text(encoding='utf-8'))['duration_decoded_s']
    fig, ax = bs.timeline(GT[vid], [('IVN 창 변화 (2초)', lf['fuse_ivn']['4']), ('Gemma · PELT (RBF)', lf['ptt_rbf_pelt_budget']['4']),
                                    ('학습 융합 · 부스팅 트리', lf['learn_gbm']['4'])], duration=dur, tol=1.0, truth_label='스프레드시트 정답')
    save(fig, 'fig13_timeline_pasta2')
    key['timeline_video'] = (vid, SHEETS[vid]['sheet'], dur)

    (OUT / 'data' / 'key_numbers.json').write_text(json.dumps(key, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
    print(json.dumps(key, ensure_ascii=False, indent=1, default=float))


if __name__ == '__main__':
    main()
