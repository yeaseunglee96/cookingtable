"""최종 보고서용 그림과 표를 만든다. 모델 호출 없음.

먼저 16편 영상별 지표와 합산이 있어야 한다.
  python <이 폴더>/evaluate.py per-video --run 20261027_v1 --runner 진미리     (진미리 8편)
  python <이 폴더>/evaluate.py summary --run 20261027_v1                       (16편 합산·짝지은 신뢰구간)
그다음 저장소 루트에서
  python <이 폴더>/report/make_report_assets.py --run 20261027_v1
출력: report/figures/*.svg(+png, Git에는 SVG만) · report/tables.md (보고서에 붙여 넣을 표와 사례 후보)
작성 순서와 절별 내용은 report/작성안내.md (S15P31E109-212).
"""
import argparse
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP))
sys.path.insert(0, str(EXP.parents[2] / 'tools' / 'reports'))
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import benchmark_style as bs  # noqa: E402
from common import CFG, gt_boundaries, gt_segments, load_videos, match, read_csv, s1_candidates  # noqa: E402

CONDS = ['control', 'full_s1batch', 'm0_n15_b0', 'm2_nnone_b0', 'm2_n8_b0', 'm5_nnone_b0', 'm3_n5_b0']
ROLE = {'control': '대조군', 'full_s1batch': '상한'}
MAIN = CFG['main_condition']


def role(c):
    return ROLE.get(c, '실험군')


def f(x, nd=3):
    return '–' if x in ('', None) else f'{float(x):.{nd}f}'


def color(c):
    if c == MAIN:
        return bs.COLORS['primary']
    if c == 'full_s1batch':
        return bs.COLORS['accent']
    return bs.COLORS['baseline']


def miss_causes(run, videos, conds):
    """놓친 정답 경계를 원인별로 센다. 경계 ±5초 안에서 양쪽을 모두 읽지 않았으면 '관측 안 함',
    읽었고 양쪽 판독 라벨이 같으면 '판독 오류', 다르면 '구간화'(경계는 생겼지만 5초 밖)."""
    counts = {c: {'관측 안 함': 0, '판독 오류': 0, '구간화': 0} for c in conds}
    cases = []
    for v in videos:
        vid = v['video_id']
        gt, segs = gt_boundaries(vid), gt_segments(v)
        s1 = s1_candidates(vid)
        for c in conds:
            bpath = EXP / 'runs' / run / 'boundaries' / 'gemini' / c / f'{vid}.csv'
            if not bpath.is_file():
                continue
            pred = [float(r['t_s']) for r in read_csv(bpath)]
            hit = {g for _, g in match(pred, gt, CFG['main_tolerance'])}
            if c == 'control':
                read_t, labels = set(range(v['n_seconds'])), {}
            else:
                read_t = {int(r['t_s']) for r in read_csv(EXP / 'runs' / run / 'selections' / c / f'{vid}.csv')}
                labels = {int(float(r['t_s'])): r['label'] for r in read_csv(EXP / 'reads' / run / c / f'{vid}.csv')}
            for g in gt:
                if g in hit:
                    continue
                near = [t for t in read_t if abs(t - g) <= CFG['main_tolerance']]
                left, right = [t for t in near if t < g], [t for t in near if t >= g]
                if not left or not right:
                    kind = '관측 안 함'
                elif c == 'control' or labels.get(max(left)) == labels.get(min(right)):
                    kind = '판독 오류'
                else:
                    kind = '구간화'
                counts[c][kind] += 1
                if c == MAIN:
                    before = [s for s in segs if s[1] <= g + 1e-9][-1]
                    after = [s for s in segs if s[0] >= g - 1e-9][0]
                    cases.append(dict(video=vid, owner=v['owner'], t=g, before=before[2], after=after[2], seg=after[1] - after[0],
                                      kind=kind, s1=min(abs(g - x) for x in s1),
                                      l=labels.get(max(left)) if left else '', r=labels.get(min(right)) if right else ''))
    return counts, cases


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', default=CFG['run_id'])
    ap.add_argument('--out', default=str(HERE))
    ap.add_argument('--timeline-video', default='dccab305e722')
    a = ap.parse_args()
    out = Path(a.out); figs = out / 'figures'
    bs.apply()
    # 웹 문서 표준(P): SVG 글자는 path가 아닌 <text>, 글꼴은 Pretendard(HTML에 내장). 로컬 계산용 대체 글꼴은 맑은 고딕
    plt.rcParams.update({'svg.fonttype': 'none', 'font.family': ['Pretendard', bs.FONT, 'sans-serif']})
    import logging
    logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)

    summ = {r['cond']: r for r in read_csv(EXP / 'runs' / a.run / 'metrics' / 'summary.csv') if r['reader'] == 'gemini'}
    per = {}
    for p in sorted((EXP / 'runs' / a.run / 'metrics' / 'per_video').glob('*.csv')):
        for r in read_csv(p):
            if r['reader'] == 'gemini':
                per.setdefault(p.stem, {})[r['cond']] = r
    vids = sorted(v for v, d in per.items() if all(c in d for c in CONDS))
    videos = load_videos(ids=vids)
    n = len(vids)

    # 그림 1: 비용 대비 F1
    fig, ax = plt.subplots(figsize=bs.FIGSIZE['full'])
    pts = sorted(((float(summ[c]['token_ratio_vs_control']), float(summ[c]['f1_5']), c) for c in CONDS), key=lambda p: -p[1])
    placed = []
    for x, y, c in pts:
        ax.scatter(x, y, s=46 if c in (MAIN, 'control', 'full_s1batch') else 26, color=color(c), zorder=3,
                   marker='s' if c == 'control' else 'o')
        dy = 4
        # 바로 오른쪽에 다른 점이 있으면 라벨을 점의 왼쪽 아래에 둔다(라벨이 이웃 점에 붙어 보이지 않게)
        left = any(0 < qx - x < 0.05 and abs(qy - y) < 0.01 for qx, qy, _ in pts)
        # 가까운 점의 라벨과 겹치면 아래로 내린다(축 범위 대비 대략 판정)
        while not left and any(abs(px - x) < 0.12 and abs(py - (y + dy * 0.0012)) < 0.008 for px, py in placed):
            dy -= 11
        if not left:
            placed.append((x, y + dy * 0.0012))
        ax.annotate(f'{c} {y:.3f}', (x, y), xytext=(-5, -12) if left else (5, dy), textcoords='offset points', fontsize=7.5,
                    color=bs.COLORS['ink'], ha='right' if left else 'left')
    ax.axvline(1, color=bs.COLORS['baseline'], lw=0.8, ls=(0, (3, 3)))
    ax.set_xlabel('토큰 (대조군 = 1.0)'); ax.set_ylabel('경계 F1 (±5초)')
    bs.save(fig, figs / 'fig1_cost_f1')

    # 그림 2: ΔF1과 95% 신뢰구간 (대조군 기준, 상한 기준)
    fig, axes = plt.subplots(1, 2, figsize=bs.FIGSIZE['full'], sharey=True)
    rows = CONDS  # 두 패널이 같은 행을 쓴다. 기준 자신(대조군·상한)은 빈칸
    y = np.arange(len(rows))[::-1]
    for ax, key, ref in ((axes[0], 'df1_vs_control', '대조군'), (axes[1], 'df1_vs_full', '상한')):
        for yy, c in zip(y, rows):
            s = summ[c]
            if s.get(key) in ('', None):
                ax.text(0, yy, '기준', ha='center', va='center', fontsize=7.5, color=bs.COLORS['baseline'])
                continue
            d, lo, hi = float(s[key]), float(s[key + '_ci_low']), float(s[key + '_ci_high'])
            ax.plot([lo, hi], [yy, yy], color=color(c), lw=2, solid_capstyle='round')
            ax.scatter(d, yy, color=color(c), s=28, zorder=3)
        ax.axvline(0, color=bs.COLORS['ink'], lw=0.8)
        ax.axvline(CFG['decision']['min_df1_ci_low'], color=bs.COLORS['accent'], lw=0.8, ls=(0, (3, 3)))
        ax.set_yticks(y, rows, fontsize=7.5)
        ax.set_xlabel(f'ΔF1 대 {ref} (±5초)')
        ax.grid(axis='y', visible=False)
    bs.save(fig, figs / 'fig2_delta_ci')

    # 그림 3: 정밀도·재현율·짧은 구간 재현율
    fig, ax = plt.subplots(figsize=bs.FIGSIZE['full'])
    x = np.arange(len(CONDS)); w = 0.26
    for k, (key, name) in enumerate((('precision_5', '정밀도'), ('recall_5', '재현율'), ('short_recall', '짧은 구간 재현율'))):
        vals = [float(summ[c][key] or 0) for c in CONDS]
        ax.bar(x + (k - 1) * w, vals, w, color=bs.SERIES[k], label=name)
    ax.set_xticks(x, CONDS, fontsize=7.5, rotation=20, ha='right')
    ax.set_ylim(0, 1.05); ax.set_ylabel('비율 (±5초)')
    ax.grid(axis='x', visible=False)
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, 1.12), ncol=3)
    bs.save(fig, figs / 'fig3_precision_recall_short')

    # 그림 4: 영상별 F1 히트맵
    m = [[float(per[v][c]['f1_5']) for c in CONDS] for v in vids]
    rl = [f"{v} ({next(x['owner'] for x in videos if x['video_id'] == v)})" for v in vids]
    fig, ax = bs.heatmap(m, rl, CONDS, vmin=0.3, vmax=1.0, fmt='{:.2f}')
    bs.save(fig, figs / 'fig4_per_video_f1')

    # 그림 5: 놓친 경계 원인
    counts, cases = miss_causes(a.run, videos, CONDS)
    names = ['관측 안 함', '판독 오류', '구간화']
    tot = [max(1, sum(counts[c].values())) for c in CONDS]
    parts = {k: [counts[c][k] / t for c, t in zip(CONDS, tot)] for k in names}
    fig, ax = bs.stacked_share(CONDS, parts, colors={'관측 안 함': bs.SERIES[1], '판독 오류': bs.SERIES[0], '구간화': bs.SERIES[2]},
                               xlabel='놓친 정답 경계 중 비율')
    bs.save(fig, figs / 'fig5_miss_causes')

    # 그림 6: 타임라인 한 편 (4줄 이내)
    v = next(x for x in videos if x['video_id'] == a.timeline_video) if a.timeline_video in vids else videos[0]
    rows = [(c, [float(r['t_s']) for r in read_csv(EXP / 'runs' / a.run / 'boundaries' / 'gemini' / c / f"{v['video_id']}.csv")])
            for c in ('control', 'full_s1batch', MAIN, 'm0_n15_b0')]
    fig, ax = bs.timeline(gt_boundaries(v['video_id']), rows, v['duration_s'], tol=CFG['main_tolerance'])
    bs.save(fig, figs / 'fig6_timeline')

    # 표
    L = [f'# 보고서용 표 ({n}편, 실행 {a.run})', '', '자동 생성. 보고서 5·6절에 옮겨 쓴다.', '']
    L += ['## 5절 결과 표', '', '| 조건 | 역할 | 분당 판독 프레임 | 토큰 (대조군 대비) | F1 ±5초 | F1 ±1초 | 정밀도 | 재현율 | 짧은 구간 재현율 | ΔF1 대 대조군 [95%] | ΔF1 대 상한 [95%] | 라벨 유사도 개선율 | 반복 수 · 범위 |',
          '|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|']
    for c in CONDS:
        s = summ[c]
        dc = '–' if s.get('df1_vs_control') in ('', None) else f"{float(s['df1_vs_control']):+.3f} [{float(s['df1_vs_control_ci_low']):+.3f}, {float(s['df1_vs_control_ci_high']):+.3f}]"
        du = '–' if s.get('df1_vs_full') in ('', None) else f"{float(s['df1_vs_full']):+.3f} [{float(s['df1_vs_full_ci_low']):+.3f}, {float(s['df1_vs_full_ci_high']):+.3f}]"
        L.append(f"| {c} | {role(c)} | {f(s['frames_per_min'], 1)} | {f(s['token_ratio_vs_control'], 2)} | {f(s['f1_5'])} | {f(s['f1_1'])} | "
                 f"{f(s['precision_5'])} | {f(s['recall_5'])} | {f(s['short_recall'])} | {dc} | {du} | {f(s['label_gain'])} | 1회 · 영상 {n}편 |")
    rep = {c: s for c, s in summ.items() if '@repeat' in c}
    if rep:
        L += ['', '재현성 점검 (같은 영상 다시 판독):', '']
        for c, s in rep.items():
            base = c.split('@')[0]
            L.append(f"- {c}: F1 ±5초 {f(s['f1_5'])} (영상 {s['videos']}편 · 같은 영상 본 판독과 비교는 영상별 표 참고)")
    L += ['', '## 판정 기준 적용 (설계 4절, 잠정치)', '']
    lo_lim, save_lim = CFG['decision']['min_df1_ci_low'], CFG['decision']['min_token_saving']
    passing = [c for c in CONDS if c not in ('control', 'full_s1batch') and summ[c].get('df1_vs_full_ci_low') not in ('', None)
               and float(summ[c]['df1_vs_full_ci_low']) >= lo_lim]
    pick = min(passing, key=lambda c: float(summ[c]['token_ratio_vs_control'])) if passing else None
    L.append(f"- 마진·안전망 선택: 상한 대비 ΔF1 95% 하한 ≥ {lo_lim}인 조합 {passing or '없음'} → 토큰이 가장 적은 조합 **{pick or '없음'}**")
    s = summ[MAIN]
    ok = float(s['df1_vs_control_ci_low']) >= lo_lim and (1 - float(s['token_ratio_vs_control'])) >= save_lim
    L.append(f"- 주 비교 {MAIN} 대 대조군: ΔF1 95% 하한 {float(s['df1_vs_control_ci_low']):+.3f} (기준 ≥ {lo_lim}), 토큰 절약 "
             f"{1 - float(s['token_ratio_vs_control']):.0%} (기준 ≥ {save_lim:.0%}) → **{'대신할 후보' if ok else '기준 미달'}**")
    L += ['', '## 영상별 F1 ±5초', '', '| video_id | 담당 | ' + ' | '.join(CONDS) + ' |', '|---|---|' + '---:|' * len(CONDS)]
    for v in vids:
        L.append(f"| {v} | {next(x['owner'] for x in videos if x['video_id'] == v)} | " + ' | '.join(f(per[v][c]['f1_5']) for c in CONDS) + ' |')
    L += ['', '## 놓친 정답 경계 원인 (그림 5)', '', '| 조건 | 관측 안 함 | 판독 오류 | 구간화 | 합계 |', '|---|---:|---:|---:|---:|']
    for c in CONDS:
        L.append(f"| {c} | {counts[c]['관측 안 함']} | {counts[c]['판독 오류']} | {counts[c]['구간화']} | {sum(counts[c].values())} |")
    L += ['', f'## 6절 사례 후보 ({MAIN}이 놓친 정답 경계 전체)', '',
          '| video_id | 담당 | 시각 | 정답 앞 → 뒤 | 뒤 구간 길이 | 원인 | S1 후보까지 | 판독 앞 / 뒤 |', '|---|---|---:|---|---:|---|---:|---|']
    for x in sorted(cases, key=lambda x: (x['kind'], x['video'], x['t'])):
        m_, s_ = divmod(int(x['t']), 60)
        L.append(f"| {x['video']} | {x['owner']} | {m_}:{s_:02d} | {x['before']} → {x['after']} | {x['seg']:.1f}초 | {x['kind']} | "
                 f"{x['s1']:.1f}초 | {x['l'] or '–'} / {x['r'] or '–'} |")
    (out / 'tables.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print(f'{n}편 · 그림 6개 → {figs} · 표 → {out / "tables.md"}')


if __name__ == '__main__':
    main()
