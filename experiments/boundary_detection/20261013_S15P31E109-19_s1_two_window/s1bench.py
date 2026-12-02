"""S1 전이 후보 검출 벤치마크 (교체 가능한 검출 모듈 + 공통 평가).

검출 모듈 = 점수 함수(features -> score[t]) + 선택 규칙(score, K -> 후보).
평가 = 명세서 지표: 재현율, 경계 평균 오차, 판독 프레임 수(S2 비용), 경계 유형별 재현율.
설정 선택은 개발 5편, 수치 보고는 시험 5편(설정 선택에 쓰지 않은 영상).
기준 경계: 팀 1fps Luna 보정 라벨(사람 정답 아님). 정답 시각은 검출 함수에 전달하지 않는다.
"""
import json, sys, time
import numpy as np
from pathlib import Path
from scipy.ndimage import median_filter, maximum_filter1d
import ruptures as rpt
from s1eval import (load_reference, evaluate, adj_cos, bhatt, rankpct, two_window, kmeans_boundaries,
                    select_global, select_peaks, uniform, l2n, GROUPS, FPS)

HERE = Path(__file__).parent
SC = Path(r'C:/Users/SSAFY/AppData/Local/Temp/claude/C--Users-SSAFY-Desktop---------S15P31E109/16749c24-bb9d-4951-ab85-2f9e510d1e72/scratchpad')
DEV = ['v1YPMTSLHr4', 'MpesAnPF4R8', '4FBVjxG6X48', 'OsF1iIOmOUU', 'U84grB8u_-k']
TEST = ['U13KS54MEGM', 'f1n3Zd_7jDo', 'db3XAh7dIDw', 'xokD75rCBT0', '8jWUHMSqRaw']
SEC = FPS
BUDGETS = [1, 2, 3, 4, 6]
NMS = 3 * SEC


# ---------------- 특징 ----------------
def load(v):
    land = (SC / 'feat_land' / f'{v}.npz').exists()  # 가로 영상은 원래 종횡비로 다시 추출한 특징 사용
    a = dict(np.load(SC / ('feat_land' if land else 'feat') / f'{v}.npz'))
    b = dict(np.load(SC / ('hfeat_land' if land else 'hfeat') / f'{v}.npz'))
    n = min(len(a['t']), len(b['roi_motion']))
    F = {k: x[:n].astype(np.float32) for k, x in {**a, **b}.items() if k != 't'}
    F['hsv'] = np.concatenate([F['hs'], F['v']], 1)
    return F, n


def robust_z(x):
    x = x.reshape(len(x), -1)
    med = np.median(x, 0); mad = np.median(np.abs(x - med), 0) * 1.4826 + 1e-6
    return (x - med) / mad


def tw_euclid(x, w, gap=0):
    """앞뒤 창 평균의 유클리드 거리(강건 표준화 후). gap: 경계 양옆 제외 샘플 수(일시적 가림 제외)."""
    z = robust_z(x); n = len(z)
    c = np.concatenate([np.zeros((1, z.shape[1]), np.float32), np.cumsum(z, 0)])
    i = np.arange(n); s = np.zeros(n, np.float32)
    a0 = np.maximum(i - gap - w, 0); a1 = np.maximum(i - gap, 0)
    b0 = np.minimum(i + gap, n); b1 = np.minimum(i + gap + w, n)
    ok = (a1 - a0 > 0) & (b1 - b0 > 0)
    pre = (c[a1[ok]] - c[a0[ok]]) / (a1[ok] - a0[ok])[:, None]
    post = (c[b1[ok]] - c[b0[ok]]) / (b1[ok] - b0[ok])[:, None]
    s[ok] = np.sqrt(((pre - post) ** 2).sum(1) / z.shape[1])
    return s


def tw_bhatt(h, w, gap=0):
    if gap == 0: return two_window(h, w, 'bhatt')
    n = len(h); c = np.concatenate([np.zeros((1, h.shape[1]), np.float32), np.cumsum(h, 0)])
    i = np.arange(n); s = np.zeros(n, np.float32)
    a0 = np.maximum(i - gap - w, 0); a1 = np.maximum(i - gap, 0); b0 = np.minimum(i + gap, n); b1 = np.minimum(i + gap + w, n)
    ok = (a1 - a0 > 0) & (b1 - b0 > 0)
    pre = (c[a1[ok]] - c[a0[ok]]); post = (c[b1[ok]] - c[b0[ok]])
    s[ok] = bhatt(pre / pre.sum(1, keepdims=True), post / post.sum(1, keepdims=True))
    return s


def med(x, k):
    return x if k <= 1 else median_filter(x, size=(k,) + (1,) * (x.ndim - 1), mode='nearest')


# 팀원 제안 1의 특징 그룹(ROI). scalar 열: Lab평균3, Lab표준편차3, 엔트로피, 에지, 고주파 변화
GROUP_COLS = {'lab': slice(0, 6), 'entropy': slice(6, 7), 'edge': slice(7, 8), 'hf': slice(8, 9)}


def p1_signal(F, group, w, medk=1, gap=0, view='roi'):
    if group == 'lbp': return tw_bhatt(med(F[f'{view}_lbp'], medk), w, gap)
    if group == 'hsv': return tw_bhatt(med(F['hsv'], medk), w, gap)
    if group == 'clip': return two_window(med(F['clip'], medk), w, 'cos') if gap == 0 else tw_euclid(l2n(med(F['clip'], medk)), w, gap)
    return tw_euclid(med(F[f'{view}_scalar'][:, GROUP_COLS[group]], medk), w, gap)


def combo(F, groups, w, medk=1, gap=0):
    return np.mean([rankpct(p1_signal(F, g, w, medk, gap)) for g in groups], 0)


def p2_entry_persist(F, base_groups, w, gap):
    """팀원 제안 2의 OpenCV 근사: (웍 영역 움직임 폭발) × (움직임 전후로 지속되는 상태 변화).
    진입 = 경계 ±gap 안의 ROI 움직임 최대(백분위), 지속 변화 = gap만큼 떨어진 앞뒤 창 비교."""
    m = F['roi_motion']; entry = rankpct(maximum_filter1d(m, size=2 * gap + 1, mode='nearest'))
    persist = combo(F, base_groups, w, medk=3, gap=gap)
    return entry * persist


def pelt_candidates(X, k, fps_keep=1):
    """RBF 커널 PELT(1fps). 벌점을 이분 탐색해 후보 수를 k에 맞춤. 반환: 2fps 샘플 인덱스."""
    step = SEC // fps_keep; Y = X[::step]
    Y = robust_z(Y); sub = Y[np.random.default_rng(0).choice(len(Y), min(len(Y), 800), replace=False)]
    d2 = ((sub[:, None] - sub[None]) ** 2).sum(-1); gamma = 1 / np.median(d2[d2 > 0])
    algo = rpt.KernelCPD(kernel='rbf', params={'gamma': gamma}, min_size=2).fit(Y)
    lo, hi = 1e-4, 50.0; best = None
    for _ in range(18):
        pen = np.sqrt(lo * hi); b = algo.predict(pen=pen)[:-1]
        if best is None or abs(len(b) - k) < abs(len(best) - k): best = b
        if abs(len(b) - k) <= max(1, k // 50): break
        if len(b) > k: lo = pen
        else: hi = pen
    return np.array(best, int) * step


# ---------------- 방식 레지스트리 ----------------
def methods():
    M = {}
    M['M0 균등 간격'] = dict(family='기준', score=None, sel='uniform')
    M['M1 흑백 차분 상위K'] = dict(family='팀 기존', score=lambda F: F['gray_diff'], sel='global6')
    M['M2 임베딩 군집'] = dict(family='팀 기존', score=lambda F: kmeans_boundaries(F['dino_mean'], max(2, int(len(F['gray_diff']) / SEC / 30))), sel='global6')
    M['M3 1+2 반반'] = dict(family='팀 기존', score='union', sel='union')
    for w in (3, 5, 8):
        for g in ('lab', 'entropy', 'lbp', 'edge', 'hf', 'hsv', 'clip'):
            M[f'P1 {g} w{w}'] = dict(family='제안1 단일특징', cfg=dict(w=w, g=g),
                                     score=(lambda g, w: lambda F: p1_signal(F, g, w * SEC))(g, w), sel='peaks')
        for name, gs in (('저비용 결합', ('lab', 'lbp', 'edge', 'hsv')), ('저비용+CLIP', ('lab', 'lbp', 'edge', 'hsv', 'clip'))):
            for mk in (1, 3):
                M[f'P1 {name} w{w} med{mk}'] = dict(family=f'제안1 {name}', cfg=dict(w=w, medk=mk),
                                                    score=(lambda gs, w, mk: lambda F: combo(F, gs, w * SEC, mk))(gs, w, mk), sel='peaks')
        for gap in (1, 2):
            M[f'P2 진입×지속 w{w} gap{gap}'] = dict(family='제안2 진입×지속', cfg=dict(w=w, gap=gap),
                                                 score=(lambda w, gap: lambda F: p2_entry_persist(F, ('lab', 'lbp', 'edge', 'hsv'), w * SEC, gap * SEC))(w, gap), sel='peaks')
    M['E 제안1+제안2 결합 w5'] = dict(family='결합', score=lambda F: (rankpct(combo(F, ('lab', 'lbp', 'edge', 'hsv'), 5 * SEC, 3))
                                                                  + rankpct(p2_entry_persist(F, ('lab', 'lbp', 'edge', 'hsv'), 5 * SEC, 1 * SEC))) / 2, sel='peaks')
    for g in ('hsv', 'clip'):
        for w in (2, 3):
            M[f'P1 {g} w{w} nms1'] = dict(family='제안1 좁은 창', cfg=dict(w=w, g=g, nms=1),
                                          score=(lambda g, w: lambda F: p1_signal(F, g, w * SEC))(g, w), sel='peaks1')
    M['PELT RBF (저비용 특징)'] = dict(family='PELT', score=None, sel='pelt_cheap')
    M['PELT RBF (CLIP)'] = dict(family='PELT', score=None, sel='pelt_clip')
    return M


def run_video(v, M, budgets):
    F, n = load(v); refs, Z = load_reference(v); dur = n / SEC
    cache = {}; rows = []; S = {}
    for name, m in M.items():
        t0 = time.time()
        if callable(m['score']): S[name] = m['score'](F)
        cache[name] = time.time() - t0
    for name, m in M.items():
        for b in budgets:
            k = int(round(dur / 60 * b))
            t0 = time.time()
            if m['sel'] == 'uniform': idx = uniform(n, k)
            elif m['sel'] == 'global6': idx = select_global(S[name], k, 6 * SEC)
            elif m['sel'] == 'peaks': idx = select_peaks(S[name], k, NMS)
            elif m['sel'] == 'peaks1': idx = select_peaks(S[name], k, 1 * SEC)
            elif m['sel'] == 'union':
                idx = np.unique(np.concatenate([select_global(S['M1 흑백 차분 상위K'], k - k // 2, 6 * SEC),
                                                select_global(S['M2 임베딩 군집'], k // 2, 6 * SEC)]))
            elif m['sel'] == 'pelt_cheap':
                X = np.concatenate([F['roi_scalar'][:, :8], F['roi_lbp'], F['hsv']], 1)
                idx = pelt_candidates(X, k)
            elif m['sel'] == 'pelt_clip':
                idx = pelt_candidates(F['clip'], k)
            sel_t = time.time() - t0
            ct = (idx - 0.5) / SEC
            r2 = evaluate(ct, refs, Z, 2); r5 = evaluate(ct, refs, Z, 5)
            # S2 비용: 10초 균등 + 후보 ±2초 0.5초 간격
            sel = np.zeros(n, bool); sel[::10 * SEC] = True
            for i in idx: sel[max(0, i - 2 * SEC):i + 2 * SEC] = True
            tt = np.where(sel)[0] / SEC; cap = 0
            for rr in refs:
                kk = np.searchsorted(tt, rr['t'])
                if 0 < kk < len(tt) and tt[kk] - tt[kk - 1] <= 1.0: cap += 1
            rows.append(dict(video=v, method=name, family=m['family'], cfg=m.get('cfg'), budget_pm=b, k=k, n_cand=int(len(idx)),
                             n_ref=r2['n_ref'], tp2=r2['tp'], tp5=r5['tp'], ncz=r2['n_cand_Z'], mae5=r5['mae'],
                             add=r2['recall_addition'], tra=r2['recall_transfer'], app=r2['recall_appearance'],
                             n_add=sum('addition' in x['groups'] for x in refs), n_tra=sum('transfer' in x['groups'] for x in refs),
                             n_app=sum('appearance' in x['groups'] for x in refs),
                             frames=int(sel.sum()), cap1=cap, score_s=cache[name], select_s=sel_t))
    return rows, S, F, refs, Z


if __name__ == '__main__':
    M = methods()
    vids = sys.argv[1:] or DEV + TEST
    out = HERE / 'bench'; out.mkdir(exist_ok=True)
    for v in vids:
        t0 = time.time()
        rows, S, F, refs, Z = run_video(v, M, BUDGETS)
        json.dump(rows, open(out / f'{v}.json', 'w', encoding='utf-8'), ensure_ascii=False)
        np.savez_compressed(SC / 'bench_scores' / f'{v}.npz', **{f's{i}': S[k] for i, k in enumerate(S)}, names=np.array(list(S)))
        print(v, len(rows), f'{time.time()-t0:.0f}s', flush=True)
