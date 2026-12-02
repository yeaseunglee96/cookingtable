"""기여 분리(점수 × 선택 규칙) + 놓친 경계 원인 분석. 저장된 특징·신호만 사용, 새 모델 호출 없음."""
import json
import numpy as np
from pathlib import Path
from s1eval import *

HERE = Path(__file__).parent
SC = Path(r'C:/Users/SSAFY/AppData/Local/Temp/claude/C--Users-SSAFY-Desktop---------S15P31E109/16749c24-bb9d-4951-ab85-2f9e510d1e72/scratchpad')
SEC = FPS; B = 3; TOL = 2; NMS = 3 * SEC

SCORES = ['gray_adj', 'hsv_adj', 'clip_adj', 'hsv_pa5', 'clip_pa5']
SELECT = {'global6': lambda s, n: select_global(s, n, 6 * SEC), 'peaks': lambda s, n: select_peaks(s, n, NMS)}

ab = {(s, k): {'tp': 0, 'n_ref': 0, 'n_cand_Z': 0, 'add_hit': 0, 'add_n': 0} for s in SCORES for k in SELECT}
miss = {'clip_pa5': {}, 'hsv_pa5': {}}
miss_rows = []
for v in VIDS:
    S = dict(np.load(SC / 'signals' / f'{v}.npz'))
    S['clip_adj'] = adj_cos(np.load(SC / 'feat' / f'{v}.npz')['clip'])
    refs, Z = load_reference(v)
    n = len(S['gray_adj']); k = int(round(n / SEC / 60 * B))
    for s in SCORES:
        for name, fn in SELECT.items():
            ct = (fn(S[s], k) - 0.5) / SEC
            r = evaluate(ct, refs, Z, TOL)
            a = ab[(s, name)]; a['tp'] += r['tp']; a['n_ref'] += r['n_ref']; a['n_cand_Z'] += r['n_cand_Z']
            m = np.array(['addition' in x['groups'] for x in refs])
            if m.any(): a['add_hit'] += r['recall_addition'] * m.sum(); a['add_n'] += int(m.sum())
    # 놓친 경계 원인: 제안 방식(peaks) 기준
    rt = np.array([r['t'] for r in refs])
    for s in miss:
        sc = S[s]; pk = peaks(sc, NMS); order = pk[np.argsort(-sc[pk], kind='stable')]
        rank = {int(p): i for i, p in enumerate(order)}
        chosen = np.sort(order[:k]); ctimes = (chosen - 0.5) / SEC
        pct = rankpct(sc)
        for j, r in enumerate(refs):
            if np.any(np.abs(ctimes - r['t']) <= TOL): continue  # 단순 근접 기준(일대일 매칭 아님)
            near_pk = [p for p in pk if abs((p - 0.5) / SEC - r['t']) <= TOL]
            other = np.sort(np.abs(np.delete(rt, j) - r['t']))[:1]
            dense = bool(len(other) and other[0] <= 6)
            ci = int(round(r['t'] * SEC)); lo, hi = max(0, ci - TOL * SEC), min(n, ci + TOL * SEC + 1)
            local = float(pct[lo:hi].max()) if hi > lo else 0.0
            if near_pk:
                best = min(rank[int(p)] for p in near_pk)
                cause = 'budget' if best >= k else 'other'
            else:
                # 국소 최대가 없다 = 근처 더 큰 봉우리(±3초 NMS)에 흡수됐거나 신호가 평평
                cause = 'suppressed' if local >= 0.5 else 'flat'
            miss[s][cause] = miss[s].get(cause, 0) + 1
            if s == 'clip_pa5':
                miss_rows.append({'video': v, 't': r['t'], 'groups': sorted(r['groups']), 'cause': cause,
                                  'dense_neighbor_6s': dense, 'local_pct': round(local, 3)})

out = {'ablation': {f'{s}|{k}': {'recall': a['tp'] / a['n_ref'], 'precision': a['tp'] / max(a['n_cand_Z'], 1),
                                 'recall_addition': a['add_hit'] / max(a['add_n'], 1)} for (s, k), a in ab.items()},
       'miss_causes': miss}
mr = miss_rows
out['miss_clip'] = {
    'n': len(mr),
    'dense_neighbor_share': float(np.mean([m['dense_neighbor_6s'] for m in mr])),
    'by_cause_dense_share': {c: float(np.mean([m['dense_neighbor_6s'] for m in mr if m['cause'] == c]))
                             for c in set(m['cause'] for m in mr)},
    'by_group': {g: {c: sum(1 for m in mr if g in m['groups'] and m['cause'] == c) for c in set(x['cause'] for x in mr)}
                 for g in GROUPS},
}
# 전체 기준 경계 중 6초 안에 다른 경계가 있는 비율(밀집도 기준선)
dn = []
for v in VIDS:
    refs, _ = load_reference(v); rt = np.array([r['t'] for r in refs])
    for j in range(len(rt)):
        o = np.abs(np.delete(rt, j) - rt[j]); dn.append(bool(len(o) and o.min() <= 6))
out['all_refs_dense_share'] = float(np.mean(dn))
json.dump(out, open(HERE / 'ablation.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
json.dump(miss_rows, open(HERE / 'missed_clip_pa5.json', 'w', encoding='utf-8'), indent=0, ensure_ascii=False)

print('== 점수 × 선택 (recall / precision / addition recall) ==')
for s in SCORES:
    print(f'{s:10s}', '  '.join(f"{k}: {out['ablation'][f'{s}|{k}']['recall']:.3f}/{out['ablation'][f'{s}|{k}']['precision']:.3f}/{out['ablation'][f'{s}|{k}']['recall_addition']:.3f}" for k in SELECT))
print('== 놓친 원인 ==', miss)
print(json.dumps(out['miss_clip'], ensure_ascii=False)); print('all refs dense share', out['all_refs_dense_share'])
