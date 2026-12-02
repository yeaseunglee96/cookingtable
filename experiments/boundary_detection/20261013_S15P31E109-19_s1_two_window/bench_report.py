"""벤치 집계: 개발 5편에서 계열별 설정 선택 → 시험 5편 보고. 스테이크 정밀 기준은 별도 보고."""
import json
import numpy as np, pandas as pd
from pathlib import Path
from s1bench import DEV, TEST, SC, load
from s1eval import load_reference, rankpct, ROOT, FPS

HERE = Path(__file__).parent
R = pd.concat([pd.DataFrame(json.load(open(HERE / 'bench' / f'{v}.json', encoding='utf-8'))) for v in DEV + TEST])
R['split'] = np.where(R.video.isin(DEV), 'dev', 'test')
FIXED = ['M0 균등 간격', 'M1 흑백 차분 상위K', 'M2 임베딩 군집', 'M3 1+2 반반', 'E 제안1+제안2 결합 w5',
         'PELT RBF (저비용 특징)', 'PELT RBF (CLIP)']


def agg(df):
    g = df.groupby('method').agg(tp2=('tp2', 'sum'), tp5=('tp5', 'sum'), n_ref=('n_ref', 'sum'), ncz=('ncz', 'sum'),
                                 cap1=('cap1', 'sum'), frames=('frames', 'sum'))
    g['R2'] = g.tp2 / g.n_ref; g['R5'] = g.tp5 / g.n_ref; g['P2'] = g.tp2 / g.ncz; g['cap'] = g.cap1 / g.n_ref
    for c, nc in (('add', 'n_add'), ('tra', 'n_tra'), ('app', 'n_app')):
        x = df.assign(w=df[c] * df[nc]).groupby('method')[['w', nc]].sum(); g[c] = x.w / x[nc]
    g['mae5'] = df.groupby('method').apply(lambda d: np.average(d.mae5.fillna(0), weights=d.tp5) if d.tp5.sum() else np.nan)
    return g


# 1) 계열별 설정 선택(개발, 분당 3개, ±2초 재현율)
dev3 = agg(R[(R.split == 'dev') & (R.budget_pm == 3)])
fam = R.drop_duplicates('method').set_index('method').family
chosen = {}
for f, ms in fam.groupby(fam):
    names = list(ms.index)
    if f in ('기준', '팀 기존', 'PELT', '결합'):
        for m in names: chosen[m] = m
        continue
    if f == '제안1 단일특징':  # 특징별로 각각 선택(신호를 따로 측정)
        for g in ('lab', 'entropy', 'lbp', 'edge', 'hf', 'hsv', 'clip'):
            cand = [m for m in names if m.startswith(f'P1 {g} w')]
            chosen[f'P1 {g} (단일)'] = dev3.loc[cand].R2.idxmax()
        continue
    chosen[f] = dev3.loc[names].R2.idxmax()
print('개발에서 고른 설정:', json.dumps(chosen, ensure_ascii=False, indent=0))

# 2) 시험 보고
test = R[R.split == 'test']
rows = {}
for label, m in chosen.items():
    rows[label] = {int(b): agg(test[(test.budget_pm == b) & (test.method == m)]).iloc[0].to_dict() for b in sorted(R.budget_pm.unique())}
t3 = pd.DataFrame({k: v[3] for k, v in rows.items()}).T
print(t3[['R2', 'R5', 'P2', 'add', 'tra', 'app', 'mae5', 'cap', 'frames']].sort_values('R2', ascending=False).round(3).to_string())

# 3) 영상별 일관성(10편 전체, 분당 3개): 방법론 1 대비 우세 영상 수
all3 = R[R.budget_pm == 3].pivot_table(index='method', columns='video', values='tp2', aggfunc='sum') / \
       R[R.budget_pm == 3].pivot_table(index='method', columns='video', values='n_ref', aggfunc='sum')
wins = {lab: int((all3.loc[m] > all3.loc['M1 흑백 차분 상위K']).sum()) for lab, m in chosen.items()}
# 4) 볶기 구간 백분위(시험 5편): 신호가 동작량을 재는지 상태 전이를 재는지
diag = {}
for v in TEST:
    z = np.load(SC / 'bench_scores' / f'{v}.npz', allow_pickle=True); names = list(z['names'])
    refs, Z = load_reference(v); rt = np.array([r['t'] for r in refs])
    lab = {l['second']: l for l in json.load(open(ROOT / v / 'labels_corrected.json', encoding='utf-8'))}
    for label, m in chosen.items():
        if m not in names: continue
        x = rankpct(z[f's{names.index(m)}']); n = len(x)
        for s in range(1, len(Z) - 1):
            if not (Z[s] and Z[s - 1] and Z[s + 1]) or s * FPS >= n: continue
            val = x[s * FPS:min((s + 1) * FPS + 1, n)].max(); d = np.abs(rt - (s + .5)).min()
            dd = diag.setdefault(label, {'b': [], 's': []})
            if d <= 1: dd['b'].append(val)
            elif d >= 5 and set(lab.get(s, {}).get('actions', [])) & {'stir_mix', 'pan_toss'}: dd['s'].append(val)
diag = {k: {'boundary_pct': float(np.mean(v['b'])), 'stir_pct': float(np.mean(v['s']))} for k, v in diag.items()}

# 5) 스테이크 정밀 기준
st = json.load(open(HERE / 'steak_bench.json', encoding='utf-8')); S = pd.DataFrame(st['rows'])
steak = {}
for label, m in chosen.items():
    q = S[S.method == m].set_index('k')
    steak[label] = {int(k): dict(F1=r.F1, R1=r.R1, P1=r.P1, F2=r.F2, add=r.R1_addition, lid=r.R1_lid) for k, r in q.iterrows()}
for m in [x for x in S.method.unique() if 'nms1' in x]:
    q = S[S.method == m].set_index('k')
    steak[m] = {int(k): dict(F1=r.F1, R1=r.R1, P1=r.P1, F2=r.F2, add=r.R1_addition, lid=r.R1_lid) for k, r in q.iterrows()}
json.dump({'dev': DEV, 'test': TEST, 'chosen': chosen, 'test_by_budget': rows, 'wins_vs_M1_10videos': wins,
           'stir_diag_test': diag, 'steak': steak, 'steak_n_ref': st['n_ref']},
          open(HERE / 'bench_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
print('wins', wins); print('diag', json.dumps(diag, ensure_ascii=False)[:1500])
k = st['n_ref']
print('steak F1@±1s', {lab: (round(v[15]['F1'], 2), round(v[k]['F1'], 2)) for lab, v in steak.items()})
