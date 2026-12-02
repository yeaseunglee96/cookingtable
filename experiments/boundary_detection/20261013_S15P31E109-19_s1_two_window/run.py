"""S1 방식 비교 실행. 결과: results.json (영상×방식×예산×허용오차)."""
import json, time, sys
import numpy as np, torch, open_clip
from pathlib import Path
from s1eval import *

OUT = Path(__file__).parent
SEC = FPS  # 1초 = 2샘플

# CLIP 상태 프로브용 텍스트(볶음밥 어휘 초안). 회사 어휘 목록이 오면 교체.
PROMPTS = ['an empty wok', 'oil heating in an empty wok', 'raw beaten egg in a wok', 'scrambled egg in a wok',
           'white rice in a wok', 'fried rice with egg and vegetables in a wok', 'dark sauce being poured into a wok',
           'chopped vegetables being added to a wok', 'fried rice being scooped out of the wok', 'a hand holding a ladle over a wok',
           'water being poured into a wok to clean it', 'flames under a wok']
_txt = None
def text_emb():
    global _txt
    if _txt is None:
        m, _, _ = open_clip.create_model_and_transforms('ViT-B-16', pretrained='laion2b_s34b_b88k')
        tok = open_clip.get_tokenizer('ViT-B-16')
        with torch.no_grad():
            e = m.encode_text(tok(['a photo of ' + p for p in PROMPTS])).float()
        _txt = torch.nn.functional.normalize(e, dim=-1).numpy()
    return _txt


def clip_state(clipf):
    logits = 100 * l2n(clipf) @ text_emb().T
    p = np.exp(logits - logits.max(1, keepdims=True)); return p / p.sum(1, keepdims=True)


def signals(d):
    n = len(d['t']); S = {}
    gd = d['gray_diff'].astype(np.float32)
    hs = d['hs'].astype(np.float32); v = d['v'].astype(np.float32)
    S['gray_adj'] = gd
    hsd = np.concatenate([[0], bhatt(hs[1:], hs[:-1])]); vd = np.concatenate([[0], bhatt(v[1:], v[:-1])])
    S['hsv_adj'] = (rankpct(hsd) + rankpct(vd)) / 2
    dino = d['dino_mean']; roi = d['dino_roi']; clp = d['clip']
    S['dino_adj'] = adj_cos(dino)
    S['dino_kmeans'] = kmeans_boundaries(dino, K=max(2, int(n / SEC / 30)))
    S['dino_abd'] = abd(dino, k=2 * SEC)  # 5초 평균 평활
    for w in (3, 5, 10):
        S[f'dino_pa{w}'] = two_window(dino, w * SEC)
    S['roi_pa5'] = two_window(roi, 5 * SEC)
    S['clip_pa5'] = two_window(clp, 5 * SEC)
    S['dino_foote5'] = foote(dino, 5 * SEC)
    hsv = np.concatenate([hs, v], 1)
    S['hsv_pa5'] = two_window(hsv, 5 * SEC, 'bhatt')
    S['clipstate_pa5'] = two_window(clip_state(clp), 5 * SEC, 'bhatt')
    # 결합: 순위 평균(정규화 후)
    S['fuse_dinoPA_hsvPA'] = (rankpct(S['dino_pa5']) + rankpct(S['hsv_pa5'])) / 2
    S['fuse_dinoPA_gray'] = (rankpct(S['dino_pa5']) + rankpct(S['gray_adj'])) / 2
    S['dino_pa_ms'] = (rankpct(S['dino_pa3']) + rankpct(S['dino_pa5']) + rankpct(S['dino_pa10'])) / 3
    S['hsv_pa_ms'] = (rankpct(two_window(hsv, 3 * SEC, 'bhatt')) + rankpct(S['hsv_pa5']) + rankpct(two_window(hsv, 10 * SEC, 'bhatt'))) / 3
    return S


# 방식 = (신호, 선택기). 팀 방법론 재현은 전역 상위·6초 간격.
METHODS = {
    'M0_uniform': ('-', 'uniform'),
    'M1_gray_top': ('gray_adj', 'global6'),
    'M1_hsv_top': ('hsv_adj', 'global6'),
    'M2_dino_kmeans': ('dino_kmeans', 'global6'),
    'M2_dino_adj': ('dino_adj', 'global6'),
    'M3_union': ('hsv_adj+dino_kmeans', 'union'),
    'P_abd': ('dino_abd', 'peaks'),
    'P_pa3': ('dino_pa3', 'peaks'),
    'P_pa5': ('dino_pa5', 'peaks'),
    'P_pa10': ('dino_pa10', 'peaks'),
    'P_foote5': ('dino_foote5', 'peaks'),
    'P_roi_pa5': ('roi_pa5', 'peaks'),
    'P_clip_pa5': ('clip_pa5', 'peaks'),
    'P_clipstate_pa5': ('clipstate_pa5', 'peaks'),
    'P_hsv_pa5': ('hsv_pa5', 'peaks'),
    'P_gray_peaks': ('gray_adj', 'peaks'),
    'P_pa5_local60': ('dino_pa5', 'local60'),
    'P_hsv_pa5_local60': ('hsv_pa5', 'local60'),
    'P_fuse_dino_hsv': ('fuse_dinoPA_hsvPA', 'peaks'),
    'P_fuse_dino_hsv_local60': ('fuse_dinoPA_hsvPA', 'local60'),
    'P_fuse_dino_gray': ('fuse_dinoPA_gray', 'peaks'),
    'P_pa_ms': ('dino_pa_ms', 'peaks'),
    'P_hsv_pa_ms': ('hsv_pa_ms', 'peaks'),
}
BUDGETS = [1, 2, 3, 4, 6, 8, 12]  # 분당 후보 수
TOLS = [2, 5]
NMS = 3 * SEC  # 국소 NMS ±3초


def choose(S, sig, sel, n, nsamp):
    if sel == 'uniform': return uniform(nsamp, n)
    if sel == 'union':
        a, b = sig.split('+')
        x = select_global(S[a], n - n // 2, 6 * SEC); y = select_global(S[b], n // 2, 6 * SEC)
        return np.unique(np.concatenate([x, y]))
    s = S[sig]
    if sel == 'global6': return select_global(s, n, 6 * SEC)
    if sel == 'peaks': return select_peaks(s, n, NMS)
    if sel == 'local60': return select_local(s, n, NMS, 60 * SEC)


def s2_eval(idx, nsamp, refs, Z, base_s=10, rad_s=2):
    """S2: 10초 균등 + 후보 ±2초를 0.5초 간격으로 조밀 판독한다고 가정.
    경계 포착 = 경계 직전·직후 가장 가까운 판독 프레임 간격(관측 폭)이 1초 이하."""
    sel = np.zeros(nsamp, bool); sel[::base_s * SEC] = True
    for i in idx: sel[max(0, i - rad_s * SEC):i + rad_s * SEC] = True
    tt = np.where(sel)[0] / SEC
    gaps = []
    for r in refs:
        k = np.searchsorted(tt, r['t'])
        if 0 < k < len(tt): gaps.append(tt[k] - tt[k - 1])
    gaps = np.array(gaps)
    zf = int(sum(1 for i in np.where(sel)[0] if int(i / SEC) < len(Z) and Z[int(i / SEC)]))
    return {'frames': int(sel.sum()), 'frames_Z': zf, 'n_ref': len(refs),
            'captured_1s': int((gaps <= 1.0).sum()), 'mean_gap': float(gaps.mean())}


if __name__ == '__main__':
    vids = sys.argv[1:] or VIDS
    rows = []; s2rows = []; timing = {}
    for v in vids:
        d = dict(np.load(FEAT / f'{v}.npz'))
        refs, Z = load_reference(v)
        t0 = time.time(); S = signals(d); timing[v] = time.time() - t0
        nsamp = len(d['t']); dur = nsamp / SEC
        for m, (sig, sel) in METHODS.items():
            for b in BUDGETS:
                n = int(round(dur / 60 * b))
                idx = choose(S, sig, sel, n, nsamp)
                ct = (idx - 0.5) / SEC  # 샘플 i-1|i 사이 시각
                for tol in TOLS:
                    r = evaluate(ct, refs, Z, tol)
                    rows.append({'video': v, 'method': m, 'budget_pm': b, 'n_cand': int(len(idx)), 'tol': tol, **r})
        for m, (sig, sel) in METHODS.items():
            for b in BUDGETS:
                n = int(round(dur / 60 * b))
                idx = choose(S, sig, sel, n, nsamp)
                r = s2_eval(idx, nsamp, refs, Z)
                s2rows.append({'video': v, 'method': m, 'budget_pm': b, **r})
        np.savez_compressed(OUT / 'signals' / f'{v}.npz', **S)
        print(v, 'refs', len(refs), 'Zsec', int(Z.sum()), f'signals {timing[v]:.1f}s', flush=True)
    json.dump({'rows': rows, 's2': s2rows, 'timing': timing}, open(OUT / 'results.json', 'w'), indent=0)
