"""ROI 의존성 확인: Lab 특징을 웍 ROI 대신 전체 화면에서 뽑았을 때 성능. 저장 특징만 사용, 새 추출·API 없음."""
import json, numpy as np
from s1bench import load, pelt_candidates, p1_signal, select_peaks, DEV, TEST, SEC, NMS
from s1eval import load_reference, evaluate
from steak_bench import refs_from_timeline, match

VAR = {
    'Lab 앞뒤 5초 · 웍 ROI': lambda F, k: select_peaks(p1_signal(F, 'lab', 5 * SEC, view='roi'), k, NMS),
    'Lab 앞뒤 5초 · 전체 화면': lambda F, k: select_peaks(p1_signal(F, 'lab', 5 * SEC, view='full'), k, NMS),
    'PELT · Lab · 웍 ROI': lambda F, k: pelt_candidates(F['roi_scalar'][:, :6], k),
    'PELT · Lab · 전체 화면': lambda F, k: pelt_candidates(F['full_scalar'][:, :6], k),
    '방법론 1 (전체 화면)': None,
}
from s1eval import select_global
VAR['방법론 1 (전체 화면)'] = lambda F, k: select_global(F['gray_diff'], k, 6 * SEC)
out = {}
for name, fn in VAR.items():
    res = {}
    for split, vids in (('dev', DEV), ('test', TEST)):
        tp = nr = nc = 0; wins = []
        for v in vids:
            F, n = load(v); refs, Z = load_reference(v); k = int(round(n / SEC / 60 * 3))
            r = evaluate((np.asarray(fn(F, k)) - 0.5) / SEC, refs, Z, 2); tp += r['tp']; nr += r['n_ref']; nc += r['n_cand_Z']
        res[split] = {'R2': tp / nr, 'P2': tp / max(nc, 1)}
    a = json.load(open('mr_U84grB8u_-k_annotations.json', encoding='utf-8')); refs = refs_from_timeline(a); rt = np.array([r['t'] for r in refs])
    F, n = load('U84grB8u_-k'); ct = (np.asarray(fn(F, len(rt))) - 0.5) / SEC; ur, _ = match(ct, rt, 1)
    R = len(ur) / len(rt); P = len(ur) / max(len(ct), 1); res['steak_F1'] = 2 * R * P / max(R + P, 1e-9)
    out[name] = res
    print(f"{name:22s} 볶음밥 개발 {res['dev']['R2']:.3f} 시험 {res['test']['R2']:.3f} (정밀도 {res['test']['P2']:.3f}) | 스테이크 F1 {res['steak_F1']:.2f}")
json.dump(out, open('check_fullframe_lab.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
