"""실험 결과로 HTML 장표 생성."""
import json, base64, sys
import pandas as pd
from pathlib import Path

HERE = Path(__file__).parent
OUT = Path(sys.argv[1])
d = json.load(open(HERE / 'results.json'))
auc = json.load(open(HERE / 'auc.json'))
ex = json.load(open(HERE / 'example.json', encoding='utf-8'))
strip = base64.b64encode(open(HERE / 'thumbs' / 'strip.jpg', 'rb').read()).decode()
R = pd.DataFrame(d['rows']); S2 = pd.DataFrame(d['s2'])

SHOW = [  # (key, 표시명, 계열)
    ('M0_uniform', '균등 간격', 'base'),
    ('M1_gray_top', '방법론1 흑백 차분 상위', 'team'),
    ('M1_hsv_top', '방법론1 HS+V 상위', 'team'),
    ('M2_dino_kmeans', '방법론2 임베딩 군집', 'team'),
    ('M3_union', '방법론3 결합(반반)', 'team'),
    ('P_abd', 'ABD 평활 인접 비교', 'lit'),
    ('P_hsv_pa5', '제안 A: HSV 앞뒤 5초 비교', 'prop'),
    ('P_pa5', 'DINOv2 앞뒤 5초 비교', 'lit'),
    ('P_clip_pa5', '제안 B: CLIP 앞뒤 5초 비교', 'prop'),
    ('P_fuse_dino_hsv', 'DINOv2+HSV 순위 결합', 'lit'),
    ('P_hsv_pa5_local60', 'HSV 앞뒤 비교 + 분당 할당', 'lit'),
]
NAME = {k: n for k, n, _ in SHOW}
KIND = {k: c for k, _, c in SHOW}


def micro(df, tol, b):
    g = df[(df.tol == tol) & (df.budget_pm == b)].groupby('method')[['tp', 'n_ref', 'n_cand_Z']].sum()
    return (g.tp / g.n_ref), (g.tp / g.n_cand_Z)


rec2, pre2 = micro(R, 2, 3); rec5, pre5 = micro(R, 5, 3)
grp = R[(R.tol == 2) & (R.budget_pm == 3)].groupby('method')[['recall_addition', 'recall_transfer', 'recall_appearance']].mean()
pv = R[(R.tol == 2) & (R.budget_pm == 3)].pivot_table(index='method', columns='video', values='recall')
wins = {m: int((pv.loc[m] > pv.loc['M1_gray_top']).sum()) for m in pv.index}
SIGOF = {'M1_gray_top': 'gray_adj', 'M1_hsv_top': 'hsv_adj', 'M2_dino_kmeans': 'dino_kmeans', 'P_abd': 'dino_abd',
         'P_hsv_pa5': 'hsv_pa5', 'P_pa5': 'dino_pa5', 'P_clip_pa5': 'clip_pa5', 'P_fuse_dino_hsv': 'fuse_dinoPA_hsvPA',
         'P_hsv_pa5_local60': 'hsv_pa5'}


# ---------- SVG 차트 ----------
COL = {'base': 'var(--muted)', 'team': 'var(--coral)', 'lit': 'var(--mint)', 'prop': 'var(--blue)'}


def line_chart(series, xs, xlab, ylab, ymax, w=760, h=380, xfmt=str):
    L, Rr, T, B = 64, 210, 18, 50
    pw, ph = w - L - Rr, h - T - B
    xmin, xmax = min(xs[0] for _, xs, _ in series), max(xs[-1] for _, xs, _ in series)
    X = lambda x: L + (x - xmin) / (xmax - xmin) * pw
    Y = lambda y: T + ph - y / ymax * ph
    o = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    step = 0.1 if ymax <= 0.6 else 0.2
    yv = 0.0
    while yv <= ymax + 1e-9:
        o.append(f'<line x1="{L}" x2="{L+pw}" y1="{Y(yv):.1f}" y2="{Y(yv):.1f}" class="grid"/>'
                 f'<text x="{L-10}" y="{Y(yv)+5:.1f}" class="tick" text-anchor="end">{yv:.1f}</text>')
        yv += step
    for x in xs_ticks:
        if xmin <= x <= xmax:
            o.append(f'<text x="{X(x):.1f}" y="{T+ph+24}" class="tick" text-anchor="middle">{xfmt(x)}</text>')
    o.append(f'<text x="{L+pw/2}" y="{h-6}" class="axis" text-anchor="middle">{xlab}</text>')
    o.append(f'<text x="16" y="{T+ph/2}" class="axis" text-anchor="middle" transform="rotate(-90 16 {T+ph/2})">{ylab}</text>')
    labels = []
    for (key, xv, yvv) in series:
        c = COL[KIND[key]]; wd = 3.2 if KIND[key] == 'prop' else 1.8
        dash = ' stroke-dasharray="5 4"' if KIND[key] == 'base' else ''
        pts = ' '.join(f'{X(a):.1f},{Y(b):.1f}' for a, b in zip(xv, yvv))
        o.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="{wd}"{dash}/>')
        for a, b in zip(xv, yvv):
            o.append(f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="{3.6 if KIND[key]=="prop" else 2.6}" fill="{c}"/>')
        labels.append([Y(yvv[-1]), key, c, X(xv[-1])])
    labels.sort()
    for i in range(1, len(labels)):  # 라벨 겹침 방지
        if labels[i][0] - labels[i - 1][0] < 15: labels[i][0] = labels[i - 1][0] + 15
    for y, key, c, x in labels:
        o.append(f'<text x="{L+pw+10}" y="{y+4:.1f}" class="lab" fill="{c}">{NAME[key]}</text>')
    o.append('</svg>')
    return '\n'.join(o)


BUD = [1, 2, 3, 4, 6]
CURVE = ['M0_uniform', 'M1_gray_top', 'M2_dino_kmeans', 'M3_union', 'P_hsv_pa5', 'P_clip_pa5']
ser = []
for m in CURVE:
    ys = [micro(R, 2, b)[0][m] for b in BUD]; ser.append((m, BUD, ys))
xs_ticks = BUD
chart_recall = line_chart(ser, BUD, '분당 후보 수 (S1 예산)', '재현율 (±2초)', 0.6)

g = S2.groupby(['method', 'budget_pm'])[['frames', 'captured_1s', 'n_ref']].sum().reset_index()
g['cap'] = g.captured_1s / g.n_ref
ser2 = []
for m in CURVE:
    q = g[(g.method == m) & (g.budget_pm.isin(BUD))].sort_values('budget_pm')
    ser2.append((m, list(q.frames / 1000), list(q.cap)))
xs_ticks = [10, 15, 20, 25, 30, 35]
chart_cost = line_chart(ser2, None or [8, 29], '판독 프레임 수 (천 장, 10편 합계)', '경계 포착률 (전후 관측 폭 ≤1초)', 0.6,
                        xfmt=lambda x: f'{x}k')
TOTAL2FPS = 88003
cap = {m: g[(g.method == m) & (g.budget_pm == 3)].iloc[0] for m in CURVE}


def example_chart(w=900, h=300):
    L, Rr, T, B = 120, 20, 14, 40
    pw = w - L - Rr; rows = [('gray_adj', '흑백 인접 차분'), ('hsv_pa5', 'HSV 앞뒤 5초'), ('clip_pa5', 'CLIP 앞뒤 5초')]
    rh = (h - T - B) / len(rows); t0, t1 = ex['t'][0], ex['t'][-1]
    X = lambda t: L + (t - t0) / (t1 - t0) * pw
    o = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    for r in ex['refs']:
        o.append(f'<rect x="{X(r)-2:.1f}" y="{T}" width="4" height="{h-T-B}" fill="var(--amber)" opacity=".55"/>')
    sel = {'gray_adj': ex['M1_gray_top'], 'hsv_pa5': ex['P_hsv_pa5'], 'clip_pa5': ex['P_clip_pa5']}
    for i, (k, nm) in enumerate(rows):
        y0 = T + i * rh; base = y0 + rh - 8
        c = 'var(--coral)' if k == 'gray_adj' else 'var(--blue)'
        pts = ' '.join(f'{X(t):.1f},{base - v*(rh-16):.1f}' for t, v in zip(ex['t'], ex[k]))
        o.append(f'<line x1="{L}" x2="{L+pw}" y1="{base}" y2="{base}" class="grid"/>')
        o.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="1.6"/>')
        o.append(f'<text x="{L-10}" y="{y0+rh/2+4}" class="tick" text-anchor="end">{nm}</text>')
        for t in sel[k]:
            o.append(f'<path d="M{X(t):.1f},{y0+4} l-6,-0 l6,10 l6,-10 z" fill="{c}"/>')
        if not sel[k]:
            o.append(f'<text x="{L+pw-6}" y="{y0+16}" class="tick" text-anchor="end">이 60초에 선택 후보 없음</text>')
    for t in range(int(t0) + 3, int(t1) + 1, 10):
        o.append(f'<text x="{X(t):.1f}" y="{h-14}" class="tick" text-anchor="middle">{t}s</text>')
    o.append('</svg>')
    return '\n'.join(o)


chart_ex = example_chart()

# ---------- 표 ----------
rows_html = []
for k, nm, kind in SHOW:
    a = auc.get(SIGOF.get(k, ''), None)
    rows_html.append(
        f'<tr class="{kind}"><th scope="row">{nm}</th><td>{rec2[k]:.3f}</td><td>{rec5[k]:.3f}</td><td>{pre2[k]:.3f}</td>'
        f'<td>{grp.loc[k,"recall_addition"]:.3f}</td><td>{grp.loc[k,"recall_transfer"]:.3f}</td><td>{grp.loc[k,"recall_appearance"]:.3f}</td>'
        f'<td>{"–" if a is None else f"{a["auc"]:.3f}"}</td><td>{"–" if k=="M1_gray_top" else f"{wins[k]}/10"}</td></tr>')
table = '\n'.join(rows_html)

stir = [(SIGOF[k], NAME[k], KIND[k]) for k in ['M1_gray_top', 'M1_hsv_top', 'M2_dino_kmeans', 'P_hsv_pa5', 'P_pa5', 'P_clip_pa5']]


def stir_chart(w=760, h=270):
    L, T = 230, 30; pw = w - L - 70; bh = 26; gap = 12
    X = lambda v: L + v * pw
    o = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    for v in (0, .25, .5, .75, 1):
        o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T-6}" y2="{h-30}" class="grid"/>'
                 f'<text x="{X(v):.1f}" y="{h-12}" class="tick" text-anchor="middle">{int(v*100)}</text>')
    o.append(f'<text x="{X(.5):.1f}" y="{T-12}" class="tick" text-anchor="middle">무작위 기대값 50</text>')
    for i, (s, nm, kind) in enumerate(stir):
        y = T + i * (bh + gap); a = auc[s]
        o.append(f'<text x="{L-10}" y="{y+bh/2+5}" class="tick" text-anchor="end">{nm}</text>')
        o.append(f'<rect x="{L}" y="{y}" width="{X(a["stir_pct"])-L:.1f}" height="{bh/2-1}" fill="{COL[kind]}" opacity=".45"/>')
        o.append(f'<rect x="{L}" y="{y+bh/2}" width="{X(a["boundary_pct"])-L:.1f}" height="{bh/2-1}" fill="{COL[kind]}"/>')
        o.append(f'<text x="{X(max(a["stir_pct"],a["boundary_pct"]))+6:.1f}" y="{y+bh/2+5}" class="tick">{a["stir_pct"]*100:.0f} / {a["boundary_pct"]*100:.0f}</text>')
    o.append('</svg>')
    return '\n'.join(o)


chart_stir = stir_chart()
n_ref = int(R[(R.tol == 2) & (R.budget_pm == 3) & (R.method == 'M0_uniform')].n_ref.sum())

html = open(HERE / 'deck_template.html', encoding='utf-8').read()
for k, v in {
    '{{CHART_RECALL}}': chart_recall, '{{CHART_COST}}': chart_cost, '{{CHART_EX}}': chart_ex, '{{CHART_STIR}}': chart_stir,
    '{{TABLE}}': table, '{{STRIP}}': strip, '{{NREF}}': f'{n_ref:,}',
    '{{R_M1}}': f'{rec2["M1_gray_top"]:.3f}', '{{R_M2}}': f'{rec2["M2_dino_kmeans"]:.3f}', '{{R_M3}}': f'{rec2["M3_union"]:.3f}',
    '{{R_U}}': f'{rec2["M0_uniform"]:.3f}', '{{R_HSV}}': f'{rec2["P_hsv_pa5"]:.3f}', '{{R_CLIP}}': f'{rec2["P_clip_pa5"]:.3f}',
    '{{UP_HSV}}': f'{(rec2["P_hsv_pa5"]/rec2["M1_gray_top"]-1)*100:.0f}', '{{UP_CLIP}}': f'{(rec2["P_clip_pa5"]/rec2["M1_gray_top"]-1)*100:.0f}',
    '{{ADD_M1}}': f'{grp.loc["M1_gray_top","recall_addition"]:.3f}', '{{ADD_CLIP}}': f'{grp.loc["P_clip_pa5","recall_addition"]:.3f}',
    '{{CAP_M1}}': f'{cap["M1_gray_top"].cap:.3f}', '{{CAP_CLIP}}': f'{cap["P_clip_pa5"].cap:.3f}', '{{CAP_HSV}}': f'{cap["P_hsv_pa5"].cap:.3f}',
    '{{FR3}}': f'{int(cap["P_clip_pa5"].frames):,}', '{{FR3PCT}}': f'{cap["P_clip_pa5"].frames/TOTAL2FPS*100:.0f}',
}.items():
    html = html.replace(k, v)
assert '{{' not in html, html[html.index('{{'):html.index('{{') + 40]
OUT.write_text(html, encoding='utf-8')
print('wrote', OUT, len(html))
