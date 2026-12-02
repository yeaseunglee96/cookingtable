"""사후 확인(시험 결과를 본 뒤 추가): Lab 특징 + PELT, Lab 좁은 창. 개발·시험을 따로 보고한다."""
import json, numpy as np
from s1bench import load, pelt_candidates, p1_signal, select_peaks, DEV, TEST, SEC, NMS
from s1eval import load_reference, evaluate
from steak_bench import refs_from_timeline, match

def lab(F): return F['roi_scalar'][:, :6]
VAR = {
    'PELT RBF (Lab)': lambda F, k: pelt_candidates(lab(F), k),
    'P1 lab w5 (기본)': lambda F, k: select_peaks(p1_signal(F, 'lab', 5 * SEC), k, NMS),
    'P1 lab w3 nms1': lambda F, k: select_peaks(p1_signal(F, 'lab', 3 * SEC), k, 1 * SEC),
    'P1 lab w2 nms1': lambda F, k: select_peaks(p1_signal(F, 'lab', 2 * SEC), k, 1 * SEC),
    'PELT RBF (CLIP)': lambda F, k: pelt_candidates(F['clip'], k),
}
out = {'fried': {}, 'steak': {}}
for split, vids in (('dev', DEV), ('test', TEST)):
    for name, fn in VAR.items():
        tp = nr = nc = 0; per = {}
        for v in vids:
            F, n = load(v); refs, Z = load_reference(v); k = int(round(n / SEC / 60 * 3))
            r = evaluate((fn(F, k) - 0.5) / SEC, refs, Z, 2); tp += r['tp']; nr += r['n_ref']; nc += r['n_cand_Z']
            per[v] = r['recall']
        out['fried'].setdefault(name, {})[split] = {'R2': tp / nr, 'P2': tp / max(nc, 1), 'per_video': per}
a = json.load(open('mr_U84grB8u_-k_annotations.json', encoding='utf-8')); refs = refs_from_timeline(a); rt = np.array([r['t'] for r in refs])
F, n = load('U84grB8u_-k')
for name, fn in VAR.items():
    for k in (15, len(rt)):
        ct = (np.asarray(fn(F, k)) - 0.5) / SEC; ur, _ = match(ct, rt, 1); R = len(ur) / len(rt); P = len(ur) / max(len(ct), 1)
        out['steak'].setdefault(name, {})[k] = {'F1': 2 * R * P / max(R + P, 1e-9), 'R': R, 'P': P}
json.dump(out, open('posthoc_lab_pelt.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for name in VAR:
    f = out['fried'][name]; s = out['steak'][name]
    print(f"{name:18s} fried dev {f['dev']['R2']:.3f} test {f['test']['R2']:.3f} (P {f['test']['P2']:.3f}) | steak F1@15 {s[15]['F1']:.2f} @{len(rt)} {s[len(rt)]['F1']:.2f}")
