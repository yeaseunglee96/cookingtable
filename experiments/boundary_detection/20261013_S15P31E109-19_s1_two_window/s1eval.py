"""S1 전이 후보 검출 방식 비교. 기준(reference)은 팀의 1fps VLM(Luna) 보정 라벨이며 사람 정답이 아님.
정답 시각은 검출 함수에 전달하지 않는다. 평가는 1fps 조밀 판독이 존재하는 구간(Z)에서만 한다."""
import json, sys
import numpy as np
from pathlib import Path
from scipy.ndimage import uniform_filter1d, gaussian_filter1d, maximum_filter1d

ROOT = Path(r'C:/Users/SSAFY/Desktop/자율 프로젝트/S15P31E109/experiments/lfs_transition_windows_20261012')
FEAT = Path(__file__).parent / 'feat'
VIDS = ['v1YPMTSLHr4', 'MpesAnPF4R8', '4FBVjxG6X48', 'OsF1iIOmOUU', 'U13KS54MEGM', 'f1n3Zd_7jDo', 'db3XAh7dIDw', 'xokD75rCBT0', '8jWUHMSqRaw', 'U84grB8u_-k']
FPS = 2
GROUPS = {
    'addition': {'ingredient_addition', 'liquid_addition', 'season_sprinkle'},
    'transfer': {'transfer_out', 'scrape_clean'},
    'appearance': {'appearance_change'},
}
STATE_TERMS = set().union(*GROUPS.values())


def load_reference(v, merge_s=3):
    ev = json.load(open(ROOT / v / 'transition_events_corrected.json', encoding='utf-8'))
    lab = json.load(open(ROOT / v / 'labels_corrected.json', encoding='utf-8'))
    Z = np.zeros(int(max(l['second'] for l in lab)) + 10, bool)
    for l in lab: Z[l['second']] = True
    ev = sorted((e for e in ev if e['term'] in STATE_TERMS and Z[e['before_second']] and Z[e['second']]),
                key=lambda e: e['second'])
    # 경계 시각 = before_second와 second 사이(0.5초). merge_s 이내 연속 사건은 하나의 경계로 묶는다.
    refs = []
    for e in ev:
        t = (e['before_second'] + e['second']) / 2
        g = next(k for k, s in GROUPS.items() if e['term'] in s)
        if refs and t - refs[-1]['t'] <= merge_s:
            refs[-1]['groups'].add(g); continue
        refs.append({'t': t, 'groups': {g}})
    return refs, Z


# ---------------- 신호 ----------------
def l2n(x):
    x = x.astype(np.float32); return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-8)


def adj_cos(x):
    x = l2n(x); d = 1 - (x[1:] * x[:-1]).sum(1)
    return np.concatenate([[0], d])  # 점수 i = (i-1, i) 사이 경계


def bhatt(a, b):
    return np.sqrt(np.clip(1 - np.sqrt(a * b).sum(1), 0, None))


def rankpct(s):
    r = np.argsort(np.argsort(s, kind='stable'), kind='stable'); return r / max(len(s) - 1, 1)


def two_window(x, w, metric='cos'):
    """GEBD PA: t 직전 w개 평균과 직후 w개 평균의 거리. 점수 i = 샘플 i-1|i 경계."""
    x = x.astype(np.float32)
    if metric == 'cos': x = l2n(x)
    c = np.concatenate([np.zeros((1, x.shape[1]), np.float32), np.cumsum(x, 0)])
    n = len(x); s = np.zeros(n, np.float32)
    i = np.arange(n); lo = np.maximum(i - w, 0); hi = np.minimum(i + w, n)
    ok = (i - lo > 0) & (hi - i > 0)
    pre = (c[i[ok]] - c[lo[ok]]) / (i[ok] - lo[ok])[:, None]
    post = (c[hi[ok]] - c[i[ok]]) / (hi[ok] - i[ok])[:, None]
    if metric == 'cos':
        s[ok] = 1 - (l2n(pre) * l2n(post)).sum(1)
    elif metric == 'bhatt':
        s[ok] = bhatt(pre / pre.sum(1, keepdims=True), post / post.sum(1, keepdims=True))
    return s


def foote(x, w):
    """Foote(2000) 체커보드 노벨티를 블록 합으로 계산(가우시안 대신 박스 커널)."""
    x = l2n(x); n = len(x); s = np.zeros(n, np.float32)
    for i in range(w, n - w):
        A = x[i - w:i]; B = x[i:i + w]
        s[i] = (A @ A.T).mean() + (B @ B.T).mean() - 2 * (A @ B.T).mean()
    return s


def abd(x, k):
    """ABD(Du+ CVPR22): 평균 평활 후 인접 코사인 거리."""
    xs = uniform_filter1d(x.astype(np.float32), size=2 * k + 1, axis=0, mode='nearest')
    return adj_cos(xs)


def kmeans_boundaries(x, K, seed=0, iters=30):
    """방법론 2 근사: 임베딩 k-means 후 시간순 라벨 변화 지점을 경계로, 점수는 앞뒤 구간 평균 거리."""
    x = l2n(x); rng = np.random.default_rng(seed)
    C = x[rng.choice(len(x), K, replace=False)]
    for _ in range(iters):
        lab = np.argmax(x @ C.T, 1)
        for k in range(K):
            m = lab == k
            if m.any(): C[k] = x[m].mean(0)
        C = l2n(C)
    s = np.zeros(len(x), np.float32)
    b = np.where(lab[1:] != lab[:-1])[0] + 1
    edges = np.concatenate([[0], b, [len(x)]])
    for j, bi in enumerate(b):
        pre = x[edges[j]:bi].mean(0); post = x[bi:edges[j + 2]].mean(0)
        s[bi] = 1 - float((l2n(pre[None]) * l2n(post[None])).sum())
    return s


# ---------------- 후보 선택 ----------------
def peaks(s, nms):
    """국소 최대(±nms 샘플) 지점."""
    m = maximum_filter1d(s, size=2 * nms + 1, mode='nearest')
    return np.where((s == m) & (s > 0))[0]


def select_global(s, n, min_gap):
    """전역 상위 n개, 후보 간 최소 간격(샘플)."""
    order = np.argsort(-s, kind='stable'); chosen = []
    taken = np.zeros(len(s), bool)
    for i in order:
        if len(chosen) >= n: break
        if s[i] <= 0: break
        if taken[max(0, i - min_gap):i + min_gap + 1].any(): continue
        chosen.append(i); taken[i] = True
    return np.array(sorted(chosen), int)


def select_peaks(s, n, nms):
    """ABD식: 국소 NMS로 피크만 남긴 뒤 점수 상위 n개."""
    p = peaks(s, nms); p = p[np.argsort(-s[p], kind='stable')][:n]
    return np.sort(p)


def select_local(s, n, nms, chunk):
    """국소 정규화 할당: chunk(샘플) 단위로 같은 수의 피크를 고른다(전역 순위 경쟁 제거)."""
    p = peaks(s, nms); nchunk = int(np.ceil(len(s) / chunk)); per = n / nchunk
    out = []; carry = 0.0
    for c in range(nchunk):
        carry += per; q = int(np.floor(carry)); carry -= q
        pc = p[(p >= c * chunk) & (p < (c + 1) * chunk)]
        out.extend(pc[np.argsort(-s[pc], kind='stable')][:q])
    return np.sort(np.array(out, int))


def uniform(nsamp, n):
    return np.linspace(0, nsamp - 1, n + 2)[1:-1].round().astype(int)


# ---------------- 평가 ----------------
def evaluate(cand_t, refs, Z, tol):
    # 후보 시각의 앞·뒤 1초 라벨이 모두 조밀 판독 구간 안에 있을 때만 정밀도 계산에 포함
    zc = [t for t in cand_t if 0 <= int(np.floor(t)) and int(np.floor(t)) + 1 < len(Z)
          and Z[int(np.floor(t))] and Z[int(np.floor(t)) + 1]]
    rt = np.array([r['t'] for r in refs])
    pairs = sorted(((abs(c - r), i, j) for i, c in enumerate(zc) for j, r in enumerate(rt) if abs(c - r) <= tol))
    uc, ur, err = set(), set(), []
    for d, i, j in pairs:
        if i in uc or j in ur: continue
        uc.add(i); ur.add(j); err.append(d)
    hit = np.zeros(len(rt), bool); hit[list(ur)] = True
    res = {'n_ref': len(rt), 'n_cand_Z': len(zc), 'tp': len(ur),
           'recall': len(ur) / max(len(rt), 1), 'precision': len(uc) / max(len(zc), 1),
           'mae': float(np.mean(err)) if err else None}
    for g in GROUPS:
        m = np.array([g in r['groups'] for r in refs], bool)
        res['recall_' + g] = float(hit[m].mean()) if m.any() else None
    return res
