"""팀원 MR의 정밀 검토 행동표(U84grB8u_-k, 0.4초 단위 경계, 전 구간)로 S1 방식 평가.
경계 = timeline 구간이 바뀌는 모든 시점(첫 구간 시작 제외). 0.6초 이내 연속 경계는 하나로 묶음.
후보 수를 5개부터 기준 경계 수까지 바꿔 가며 재현율·정밀도·F1(±1초, ±2초)을 잰다."""
import json, sys
import numpy as np
from pathlib import Path
from s1bench import methods, load, select_global, select_peaks, uniform, pelt_candidates, SEC, NMS

HERE = Path(__file__).parent
ANN = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'mr_U84grB8u_-k_annotations.json'
V = 'U84grB8u_-k'
ADD = {'oil_addition', 'steak_addition', 'salt_seasoning', 'pepper_seasoning'}
LID = {'lid_open', 'lid_close', 'closed_pan_turn'}


def refs_from_timeline(a, merge=0.6):
    out = []
    for seg in a['timeline'][1:]:
        t = seg['start_seconds']; code = seg['action_code']
        g = 'addition' if code in ADD else 'lid' if code in LID else 'other'
        prev = a['timeline'][a['timeline'].index(seg) - 1]['action_code']
        if prev in ADD and g == 'other': g = 'addition'  # 투입 동작의 끝도 투입 경계로 분류
        if prev in LID and g == 'other': g = 'lid'
        if out and t - out[-1]['t'] <= merge: out[-1]['groups'].add(g); continue
        out.append({'t': t, 'groups': {g}})
    return out


def match(ct, rt, tol):
    pairs = sorted((abs(c - r), i, j) for i, c in enumerate(ct) for j, r in enumerate(rt) if abs(c - r) <= tol)
    uc, ur, err = set(), set(), []
    for d, i, j in pairs:
        if i in uc or j in ur: continue
        uc.add(i); ur.add(j); err.append(d)
    return ur, err


a = json.load(open(ANN, encoding='utf-8'))
refs = refs_from_timeline(a); rt = np.array([r['t'] for r in refs])
F, n = load(V); M = methods()
S = {name: m['score'](F) for name, m in M.items() if callable(m['score'])}
KS = [5, 10, 15, 20, 25, 30, len(refs)]
rows = []
for name, m in M.items():
    for k in KS:
        if m['sel'] == 'uniform': idx = uniform(n, k)
        elif m['sel'] == 'global6': idx = select_global(S[name], k, 6 * SEC)
        elif m['sel'] == 'peaks': idx = select_peaks(S[name], k, NMS)
        elif m['sel'] == 'peaks1': idx = select_peaks(S[name], k, 1 * SEC)
        elif m['sel'] == 'union':
            idx = np.unique(np.concatenate([select_global(S['M1 흑백 차분 상위K'], k - k // 2, 6 * SEC),
                                            select_global(S['M2 임베딩 군집'], k // 2, 6 * SEC)]))
        elif m['sel'] == 'pelt_cheap':
            idx = pelt_candidates(np.concatenate([F['roi_scalar'][:, :8], F['roi_lbp'], F['hsv']], 1), k)
        elif m['sel'] == 'pelt_clip':
            idx = pelt_candidates(F['clip'], k)
        ct = (np.asarray(idx) - 0.5) / SEC
        r = dict(method=name, family=m['family'], cfg=m.get('cfg'), k=k, n_cand=int(len(ct)), n_ref=len(rt))
        for tol in (1, 2):
            ur, err = match(ct, rt, tol)
            rec = len(ur) / len(rt); pre = len(ur) / max(len(ct), 1)
            r[f'R{tol}'] = rec; r[f'P{tol}'] = pre; r[f'F{tol}'] = 2 * rec * pre / max(rec + pre, 1e-9)
            r[f'mae{tol}'] = float(np.mean(err)) if err else None
            for g in ('addition', 'lid', 'other'):
                mk = np.array([g in x['groups'] for x in refs])
                r[f'R{tol}_{g}'] = float(np.isin(np.where(mk)[0], list(ur)).mean()) if mk.any() else None
        rows.append(r)
json.dump({'n_ref': len(rt), 'refs': [{'t': x['t'], 'groups': sorted(x['groups'])} for x in refs], 'rows': rows},
          open(HERE / 'steak_bench.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('refs', len(rt))
