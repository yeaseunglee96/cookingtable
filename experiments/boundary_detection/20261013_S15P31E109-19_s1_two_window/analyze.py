"""예산 무관 분석: 신호별 AUC(경계 초 vs 비경계 초), 볶기 구간 평균 백분위."""
import json
import numpy as np
from pathlib import Path
from s1eval import load_reference, rankpct, VIDS, ROOT, FPS

OUT = Path(__file__).parent
SIGS = ['gray_adj', 'hsv_adj', 'dino_adj', 'dino_kmeans', 'dino_abd', 'dino_pa3', 'dino_pa5', 'dino_pa10',
        'dino_foote5', 'roi_pa5', 'clip_pa5', 'clipstate_pa5', 'hsv_pa5', 'hsv_pa_ms', 'dino_pa_ms',
        'fuse_dinoPA_hsvPA', 'fuse_dinoPA_gray']


def auc(pos, neg):
    x = np.concatenate([pos, neg]); r = np.argsort(np.argsort(x, kind='stable'), kind='stable') + 1
    return (r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


res = {s: {'pos': [], 'neg': [], 'stir': []} for s in SIGS}
per_video = {}
for v in VIDS:
    S = dict(np.load(OUT / 'signals' / f'{v}.npz'))
    refs, Z = load_reference(v)
    lab = {l['second']: l for l in json.load(open(ROOT / v / 'labels_corrected.json', encoding='utf-8'))}
    rt = np.array([r['t'] for r in refs])
    secs = [s for s in range(1, len(Z) - 1) if Z[s] and Z[s - 1] and Z[s + 1]]
    for sig in SIGS:
        x = rankpct(S[sig])  # 영상 내 백분위
        n = len(x)
        for s in secs:
            i0, i1 = s * FPS, min((s + 1) * FPS + 1, n)
            if i0 >= n: continue
            val = x[i0:i1].max()
            d = np.abs(rt - (s + .5)).min() if len(rt) else 99
            if d <= 1: res[sig]['pos'].append(val)
            elif d >= 5:
                res[sig]['neg'].append(val)
                acts = set(lab.get(s, {}).get('actions', []))
                if acts & {'stir_mix', 'pan_toss'}: res[sig]['stir'].append(val)
out = {s: {'auc': float(auc(np.array(r['pos']), np.array(r['neg']))),
           'stir_pct': float(np.mean(r['stir'])), 'boundary_pct': float(np.mean(r['pos'])),
           'n_pos': len(r['pos']), 'n_neg': len(r['neg']), 'n_stir': len(r['stir'])} for s, r in res.items()}
json.dump(out, open(OUT / 'auc.json', 'w'), indent=1)
for s, r in sorted(out.items(), key=lambda kv: -kv[1]['auc']):
    print(f"{s:20s} AUC {r['auc']:.3f}  boundary pct {r['boundary_pct']:.3f}  stir pct {r['stir_pct']:.3f}")
print({k: out['gray_adj'][k] for k in ('n_pos', 'n_neg', 'n_stir')})
