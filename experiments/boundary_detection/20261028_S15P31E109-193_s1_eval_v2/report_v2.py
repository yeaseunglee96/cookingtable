"""Figures + summary for the eval-v2 write-up, from runs/*.json and cached features (no new fitting except the
embedding separability probe, which is a k-NN on cached embeddings with original-level folds).
Output: report/figures/*.svg, report/summary.json
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))
sys.path.insert(0, str(HERE.parents[2] / 'tools/reports'))
import bench  # noqa: E402
import benchmark_style as bs  # noqa: E402
import label_audit as la  # noqa: E402

FIG = HERE / 'report/figures'
bs.apply()
INK, INK2, MUTED, GRID = bs.COLORS['ink'], bs.COLORS['ink'], '#8a8984', bs.COLORS['grid']
# primary = current S5, accent = methods new in this run, baseline = everything else (team rule: same family, same colour)
BLUE, ORANGE, GRAY, GREEN, PURPLE = bs.COLORS['primary'], bs.COLORS['accent'], bs.COLORS['baseline'], bs.SERIES[2], bs.SERIES[3]
CLS_COL = {'cook': '#b5543c', 'manip': '#5b8fc7', 'idle': '#c8ccce', 'aux': '#8a5a9e', 'other': '#e6e7e3'}  # action classes, kept apart from method colours
CLS_KO = {'cook': '조리', 'manip': '손 이동', 'idle': '대기', 'aux': '정리·확인', 'other': '미분류'}

NAME = {('B1_uniform_grid', 'R4'): '균일 격자 (R4)', ('B1_uniform_grid', 'R0'): '균일 격자 (R0)', ('U1_step_change', 'R4'): '임베딩 변화 (R4)',
        ('U1_step_change', 'R0'): '임베딩 변화 (R0)', ('U3_pixel_difference', 'R4'): '픽셀 차분 (R4)', ('B0_frozen_native_union', '-'): '기존 frozen',
        ('S5_hgb_pca_motion', 'R4'): 'S5 (R4 학습)', ('S5_hgb_pca_motion', 'R3'): 'S5 (R3 학습)', ('S5_hgb_pca_motion', 'R0'): 'S5 (R0 학습)',
        ('S5p90_hgb_motion_precision90', 'R0'): 'S5 P≥0.9 (R0)', ('S11_state_stack', 'R4'): 'S11 조리상태 (R4)',
        ('S11_state_stack', 'R0'): 'S11 조리상태 (R0)', ('S12_tcn', 'R4'): 'S12 TCN (R4)', ('S12_tcn', 'R0'): 'S12 TCN (R0)',
        ('S13_hgb_motion_mphand', 'R4'): 'S13 손 특징 (R4)', ('S13_hgb_motion_mphand', 'R0'): 'S13 손 특징 (R0)',
        ('S14_clip', 'R4'): 'S14 CLIP (R4)', ('S14_clip', 'R0'): 'S14 CLIP (R0)',
        ('K1_kcpd_rbf_emb', 'R4'): 'KernelCPD (R4)', ('K1_kcpd_rbf_emb', 'R0'): 'KernelCPD (R0)',
        ('A1_abd', 'R4'): 'ABD (R4)', ('A1_abd', 'R0'): 'ABD (R0)'}


def style(ax, grid='y'):
    ax.grid(axis=grid, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)


def read(p):
    return json.loads(Path(p).read_text('utf-8'))


def save(fig, name):
    bs.save(fig, FIG / f'{name}.svg')  # SVG for the report; the PNG beside it is ignored by Git under experiments/


def fig_tracks(ev):
    """Chance-corrected F1 (+-1 s) per method on both purposes."""
    rows = [r for r in ev['results'] if (r['method'], r['trained_on']) in NAME and r['method'] != 'S5p90_hgb_motion_precision90']
    fig, axes = plt.subplots(2, 1, figsize=(bs.FIGSIZE['full'][0], 7.6))
    for ax, tk, title in zip(axes, ('A_cook', 'B_hand'), ('(가) 조리 단계 경계 (R4, 분당 4.9개)', '(나) 손 동작 경계 (R0, 분당 23.4개)')):
        vals = sorted(((r['tracks'][tk]['tol1']['kappa'], NAME[(r['method'], r['trained_on'])], r) for r in rows), key=lambda x: x[0])
        y = np.arange(len(vals))
        col = [ORANGE if any(k in n for k in ('S11', 'S12', 'S13', 'S14')) else BLUE if 'S5' in n else GRAY for _, n, _ in vals]
        ax.barh(y, [v for v, _, _ in vals], color=col, zorder=2)
        for yi, (v, _, r) in zip(y, vals):
            t = r['tracks'][tk]['tol1']
            ax.text(max(v, 0) + 0.005, yi, f"{v:.2f}  (F1 {t['f1']:.2f} / 무작위 {t['random_f1']:.2f})", va='center', fontsize=7, color=INK2)
        ax.set_yticks(y, [n for _, n, _ in vals], fontsize=8)
        ax.axvline(0, color=INK2, lw=0.8)
        ax.set_title(title, fontsize=8.5, loc='left', fontweight='normal')
        ax.set_xlabel('무작위 보정 F1 ±1초  (0 = 같은 개수 무작위와 같음)')
        style(ax, 'x')
        ax.set_xlim(min(-0.02, min(v for v, _, _ in vals) - 0.02), 0.5)
    fig.subplots_adjust(hspace=0.32)
    save(fig, 'tracks_kappa')


def fig_budget(ev):
    want = [('U1_step_change', 'R4'), ('S5_hgb_pca_motion', 'R4'), ('S5_hgb_pca_motion', 'R0'), ('S11_state_stack', 'R4'), ('S12_tcn', 'R4')]
    cols = [GRAY, BLUE, '#8fb7ea', ORANGE, GREEN]
    fig, axes = plt.subplots(1, 2, figsize=(bs.FIGSIZE['full'][0], 3.0))
    for ax, key, title in zip(axes, ('tol3', 'recurrence_tol3'), ('(가) 조리 단계 경계 recall ±3초', '(나) 반복 회차 시작 recall ±3초')):
        rnd = None
        for (m, tr), c in zip(want, cols):
            r = next((r for r in ev['results'] if r['method'] == m and r['trained_on'] == tr), None)
            if not r or 'budget' not in r['tracks']['A_cook']:
                continue
            b = r['tracks']['A_cook']['budget']
            xs = [float(k) for k in b]
            v = [b[k][key]['recall'] for k in b]
            rv = [b[k][key]['random_recall'] for k in b]
            ax.plot(xs, v, '-o', color=c, ms=4, lw=1.8, label=NAME[(m, tr)], zorder=3)
            rnd = (xs, rv)
        if rnd:
            ax.plot(*rnd, '--', color=MUTED, lw=1.2, label='같은 개수 무작위')
        ax.set_xlabel('S1 출력 예산 (경계 / 분)')
        ax.set_title(title, fontsize=8.5, loc='left', fontweight='normal')
        ax.set_ylim(0, 1)
        style(ax)
    axes[0].legend(fontsize=7, frameon=False)
    save(fig, 'budget_cook')


def fig_latency():
    pc = {k: read(HERE / f'runs/latency/{k}.json') for k in ('pc_720p', 'pc_1080p')}
    dec = read(HERE / 'runs/latency/decode_pc.json')['results']
    rows = []
    for tag, res in pc.items():
        res_name = '720p' if '720' in tag else '1080p'
        for cfg, r in res['results'].items():
            rows.append((f'{res_name} · {cfg.replace(":", " ")}스레드 (현재 2회 디코드)', r['stages_s']))
        for th in ('1', '4', '0'):
            d = dec[f'v{res_name[:-1]}|threads={th}|cpu']['one_pass_split_s']
            rest = res['results'][f'cpu:{th}' if th != '0' else 'cpu:4']['stages_s']
            rows.append((f'{res_name} · cpu {"전체" if th == "0" else th}스레드 (1회 디코드)',
                         {'decode_1pass': d, **{k: v for k, v in rest.items() if not k.startswith('decode')}}))
    stages = [('decode_1fps', '디코드 1fps', '#6fa5e6'), ('decode_4fps', '디코드 4fps', '#b9d3f2'), ('decode_1pass', '디코드 1회(분기)', '#2a78d6'),
              ('embed', 'MobileNet 임베딩', ORANGE), ('diff45', '차분45', PURPLE), ('motion', '움직임·HSV', GREEN), ('score', 'HGB+피크', INK2)]
    fig, ax = plt.subplots(figsize=(bs.FIGSIZE['full'][0], 0.3 * len(rows) + 1.4))
    y = np.arange(len(rows))[::-1]
    for yi, (lab, st) in zip(y, rows):
        left = 0
        for k, _, c in stages:
            if k in st:
                ax.barh(yi, st[k], left=left, color=c, zorder=2, height=0.7)
                left += st[k]
        ax.text(left + 1, yi, f'{left:.0f}초', va='center', fontsize=8, color=INK2)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=7)
    ax.set_xlabel('10분 영상 1편 S1 처리 시간 (초, 이 PC 실측)')
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=n) for _, n, c in stages], fontsize=7, frameon=False, ncol=4, loc='upper center', bbox_to_anchor=(0.4, -0.12))
    style(ax, 'x')
    save(fig, 'latency_10min')
    return rows


def classes_per_second():
    lab = read(PREV / 'data/context_labels.json')
    bad = {c['original_sha256'] for c in lab['clips'] if not c['protocol_compliant']}
    vocab = {p.replace(' ', '_') for c in lab['clips'] for p in c['phases'] if p}
    out = {}
    for c in lab['clips']:
        if c['original_sha256'] in bad:
            continue
        out[c['clip_sha256']] = {i: la.cls(la.stem(p or 'none', vocab)) for i, p in zip(c['labeled_samples'], c['phases'])}
    return out


def fig_embedding(cls):
    """Where do per-second MobileNet embeddings put cooking vs hand-moving vs idle? t-SNE (display) + k-NN probe (number)."""
    from sklearn.manifold import TSNE
    from sklearn.neighbors import KNeighborsClassifier
    clips = {c['id']: c for c in bench.load('primary')}
    X, y, g = [], [], []
    for cid, d in cls.items():
        e = clips[cid]['emb']
        for i, k in d.items():
            if i < len(e) and k != 'other':
                X.append(e[i]); y.append(k); g.append(clips[cid]['original'])
    X, y, g = np.array(X), np.array(y), np.array(g)
    Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-8)
    origs = sorted(set(g)); rng = np.random.default_rng(20261028); rng.shuffle(origs)
    fold = {o: i % 5 for i, o in enumerate(origs)}
    f = np.array([fold[o] for o in g])
    acc, base = [], []
    for k in range(5):
        knn = KNeighborsClassifier(15).fit(Xn[f != k], y[f != k])
        acc.append((knn.predict(Xn[f == k]) == y[f == k]).mean())
        vals, cnt = np.unique(y[f != k], return_counts=True)
        base.append((y[f == k] == vals[cnt.argmax()]).mean())
    cook = (y == 'cook')
    accb = []
    for k in range(5):
        knn = KNeighborsClassifier(15).fit(Xn[f != k], cook[f != k])
        accb.append((knn.predict(Xn[f == k]) == cook[f == k]).mean())
    idx = rng.choice(len(X), min(4000, len(X)), replace=False)
    Z = TSNE(2, perplexity=40, init='pca', random_state=0).fit_transform(Xn[idx])
    fig, axes = plt.subplots(1, 2, figsize=(bs.FIGSIZE['full'][0], 3.2))
    for k in ('idle', 'aux', 'manip', 'cook'):
        m = y[idx] == k
        axes[0].scatter(Z[m, 0], Z[m, 1], s=3, color=CLS_COL[k], label=f'{CLS_KO[k]} ({m.sum()})', alpha=0.6, lw=0)
    axes[0].set_title('(가) 동작 부류별 색', fontsize=8.5, loc='left', fontweight='normal')
    axes[0].legend(fontsize=7, frameon=False, markerscale=4)
    axes[0].set_xticks([]); axes[0].set_yticks([])
    orig_codes = {o: i for i, o in enumerate(sorted(set(g[idx])))}
    axes[1].scatter(Z[:, 0], Z[:, 1], s=3, c=[orig_codes[o] for o in g[idx]], cmap='tab20', alpha=0.6, lw=0)
    axes[1].set_title('(나) 같은 점, 원본 영상별 색', fontsize=8.5, loc='left', fontweight='normal')
    axes[1].set_xticks([]); axes[1].set_yticks([])
    save(fig, 'embedding_tsne')
    return dict(n=int(len(X)), knn4_acc=float(np.mean(acc)), majority=float(np.mean(base)), knn_cook_acc=float(np.mean(accb)),
                cook_share=float(cook.mean()))


def fig_timeline(cls):
    """One real window: references of both tracks, cooking state, and how each method's score moves."""
    r4 = read(HERE / 'data/context_labels_R4.json')
    runs = {('S5', 'R4'): ('R4_core', 'S5_hgb_pca_motion'), ('S11', 'R4'): ('R4_v2', 'S11_state_stack'), ('S12', 'R4'): ('R4_v2', 'S12_tcn'),
            ('S5', 'R0'): (PREV / 'runs/v4_motion.json', 'S5_hgb_pca_motion')}
    sc = {}
    for k, (f, m) in runs.items():
        p = Path(f) if isinstance(f, Path) else HERE / 'runs' / f'{f}.json'
        if p.exists():
            sc[k] = read(p)['methods'][m]['scores']
    clip = max((c for c in r4['clips'] if c['clip_sha256'] in cls and c['clip_sha256'] in sc.get(('S5', 'R4'), {})),
               key=lambda c: len(c['boundary_samples']) / max(1, c['n_labeled']) * min(c['n_labeled'], 150))
    cid = clip['clip_sha256']
    lab = sorted(clip['labeled_samples'])
    t0 = lab[0]; t1 = min(lab[-1], t0 + 150)
    c = next(x for x in bench.load('primary') if x['id'] == cid)
    step = bench.change_curves(c)['step']
    r0 = next(x for x in read(PREV / 'data/context_labels.json')['clips'] if x['clip_sha256'] == cid)['boundary_samples']
    fig, axes = plt.subplots(3, 1, figsize=(bs.FIGSIZE['full'][0], 5.6), sharex=True, gridspec_kw=dict(height_ratios=[1, 2.2, 2.2]))
    ax = axes[0]
    for i, k in cls[cid].items():
        if t0 <= i <= t1:
            ax.axvspan(i - 0.5, i + 0.5, color=CLS_COL[k], lw=0)
    ax.set_yticks([]); ax.set_title('(가) 초당 동작 부류', fontsize=8.5, loc='left', fontweight='normal')
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=CLS_COL[k], label=CLS_KO[k]) for k in ('cook', 'manip', 'idle', 'aux')], fontsize=7, frameon=False, ncol=4, loc='upper right', bbox_to_anchor=(1, 1.6))
    xs = np.arange(t0, t1 + 1)
    for ax, track, refs, keys in ((axes[1], '(나) 조리 단계 (R4), 세로선 = 정답 경계', clip['boundary_samples'], [('S5', 'R4', BLUE), ('S11', 'R4', ORANGE), ('S12', 'R4', GREEN)]),
                                  (axes[2], '(다) 손 동작 (R0), 세로선 = 정답 경계', r0, [('S5', 'R0', BLUE)])):
        for r in refs:
            if t0 <= r <= t1:
                ax.axvline(r, color=INK, lw=0.8, alpha=0.35)
        for m, tr, col in keys:
            if (m, tr) in sc and cid in sc[(m, tr)]:
                s = np.array(sc[(m, tr)][cid])[t0:t1 + 1]
                ax.plot(xs, s / (s.max() + 1e-8), color=col, lw=1.5, label=f'{m} 점수')  # per-method max = 1: scales differ
        st = step[t0:t1 + 1]
        ax.plot(xs, st / (st.max() + 1e-8), color=MUTED, lw=1, ls=':', label='임베딩 코사인 변화 (정규화)')
        ax.set_ylabel('경계 점수 (구간 최대=1)'); ax.set_title(track, fontsize=8.5, loc='left', fontweight='normal')
        ax.legend(fontsize=7, frameon=False, ncol=4, loc='upper right')
        ax.set_ylim(0, 1.15)
        style(ax)
    axes[2].set_xlabel('초')
    save(fig, 'timeline_scores')
    return dict(clip=cid, source_key=clip['source_key'], window=[t0, t1])


def main():
    ev = read(HERE / 'runs/eval_v2.json')
    fig_tracks(ev)
    fig_budget(ev)
    lat = fig_latency()
    cls = classes_per_second()
    emb = fig_embedding(cls)
    tl = fig_timeline(cls)
    summary = dict(tracks=ev['tracks'], embedding_probe=emb, timeline=tl, latency_rows=[(n, sum(s.values())) for n, s in lat],
                   table=[dict(method=r['method'], trained_on=r['trained_on'],
                               A_f1_1=r['tracks']['A_cook']['tol1']['f1'], A_rand_1=r['tracks']['A_cook']['tol1']['random_f1'],
                               A_kappa_1=r['tracks']['A_cook']['tol1']['kappa'], A_kappa_3=r['tracks']['A_cook']['tol3']['kappa'],
                               B_f1_1=r['tracks']['B_hand']['tol1']['f1'], B_rand_1=r['tracks']['B_hand']['tol1']['random_f1'],
                               B_kappa_1=r['tracks']['B_hand']['tol1']['kappa'], B_seg50=r['tracks']['B_hand']['segments']['0.5']['f1'],
                               B_overseg=r['tracks']['B_hand']['over_segmentation'],
                               A_budget4=r['tracks']['A_cook'].get('budget', {}).get('4'),
                               A_rep=r['tracks']['A_cook']['repetition']) for r in ev['results']])
    (HERE / 'report').mkdir(exist_ok=True)
    (HERE / 'report/summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(emb), tl)


if __name__ == '__main__':
    main()
