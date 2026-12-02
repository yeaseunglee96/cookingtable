"""카톡 공유 영상 5편(편집된 레시피 숏폼, 어시스턴트 검토 행동표)으로 S1 방식 평가.
설정은 이 영상들로 고르지 않았다(볶음밥 개발 5편 또는 사전 고정값). 후보 수: 영상당 기준 경계 수의 0.5배·1배."""
import json, numpy as np
from s1bench import load, pelt_candidates, p1_signal, select_peaks, select_global, uniform, kmeans_boundaries, SEC, NMS
from steak_bench import refs_from_timeline, match

VIDS = ['K1', 'K2', 'K3', 'K4', 'K5']
def M(F, n):
    return {
        '균등 간격': lambda k: uniform(n, k),
        '방법론 1 · 흑백 차분 상위 K': lambda k: select_global(F['gray_diff'], k, 6 * SEC),
        '방법론 1 · 흑백 차분(간격 1초)': lambda k: select_global(F['gray_diff'], k, 1 * SEC),
        '방법론 2 · 임베딩 군집': lambda k: select_global(kmeans_boundaries(F['dino_mean'], max(2, k)), k, 1 * SEC),
        'Lab 앞뒤 5초 · ±3초 NMS': lambda k: select_peaks(p1_signal(F, 'lab', 5 * SEC, view='full'), k, NMS),
        'Lab 앞뒤 2초 · ±1초 NMS': lambda k: select_peaks(p1_signal(F, 'lab', 2 * SEC, view='full'), k, 1 * SEC),
        'CLIP 앞뒤 2초 · ±1초 NMS': lambda k: select_peaks(p1_signal(F, 'clip', 2 * SEC), k, 1 * SEC),
        'PELT · Lab (전체 화면)': lambda k: pelt_candidates(F['full_scalar'][:, :6], k),
        'PELT · CLIP': lambda k: pelt_candidates(F['clip'], k),
        'PELT · DINOv2 (중앙 영역)': lambda k: pelt_candidates(F['dino_roi'], k),
    }
agg = {}; per = {}
for v in VIDS:
    a = json.load(open(f'kakao_review/{v}/annotations.json', encoding='utf-8'))
    refs = refs_from_timeline(a); rt = np.array([r['t'] for r in refs]); F, n = load(v)
    for name, fn in M(F, n).items():
        for frac in (0.5, 1.0):
            k = max(1, int(round(len(rt) * frac))); ct = (np.asarray(fn(k)) - 0.5) / SEC
            for tol in (1, 2):
                ur, err = match(ct, rt, tol)
                d = agg.setdefault((name, frac, tol), {'tp': 0, 'nr': 0, 'nc': 0, 'err': []})
                d['tp'] += len(ur); d['nr'] += len(rt); d['nc'] += len(ct); d['err'] += err
                per.setdefault(name, {}).setdefault(f'{v}_{frac}_{tol}', len(ur) / len(rt))
out = {}
for (name, frac, tol), d in agg.items():
    R = d['tp'] / d['nr']; P = d['tp'] / max(d['nc'], 1)
    out.setdefault(name, {})[f'k{frac}_tol{tol}'] = {'R': R, 'P': P, 'F1': 2 * R * P / max(R + P, 1e-9), 'mae': float(np.mean(d['err'])) if d['err'] else None}
json.dump({'n_ref_total': agg[next(iter(agg))]['nr'], 'results': out, 'per_video_recall': per}, open('kakao_bench.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('기준 경계 합계', agg[next(iter(agg))]['nr'])
for name, r in sorted(out.items(), key=lambda kv: -kv[1]['k1.0_tol1']['F1']):
    print(f"{name:26s} F1 ±1초: K=0.5배 {r['k0.5_tol1']['F1']:.3f} · K=1배 {r['k1.0_tol1']['F1']:.3f} | ±2초 K=1배 {r['k1.0_tol2']['F1']:.3f} | 오차 {r['k1.0_tol1']['mae']:.2f}s")
