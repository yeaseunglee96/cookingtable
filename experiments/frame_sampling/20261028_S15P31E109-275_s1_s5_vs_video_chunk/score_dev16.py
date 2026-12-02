"""!167 S5를 16편 사람 정답으로 채점하고 -253 방법들과 같은 표로 비교한다. 모델 호출 없음.
정답·경계 변환·매칭은 -253의 unify.bounds(U0)와 -180 C.match를 그대로 쓴다.
예측 시점 i(1초 표본)는 '이전 표본과 현재 표본 사이' 변화이므로 기본은 두 표본의 중간 시각, 민감도로 현재 표본 시각을 함께 본다.
운영점 C: AI 라벨로 학습한 점수는 그대로 두고, 임계값·억제 간격만 16편에서 영상 단위 4-fold로 고른다(평가 영상은 선택에 안 씀).
"""
import json, random, sys
import numpy as np
import paths
sys.path.insert(0, str(paths.E253))  # unify.py가 'from run import …'로 -253 run.py를 읽는다. 이 폴더의 run.py보다 앞에 둔다
sys.modules.pop('run', None)
from run import C, E180
from unify import bounds, pred_segments
E253 = paths.E253

vids = C.load_videos(); ids = [v['video_id'] for v in vids]
dur = {v['video_id']: float(v['duration_s']) for v in vids}
G = {v['video_id']: bounds([[s, e, l] for s, e, l in C.gt_segments(v)], 'U0') for v in vids}
TOT = sum(dur.values()) / 60
TOLS = (1, 2, 3, 5)
R = json.loads((paths.RUN / 'apply_dev16.json').read_text('utf-8'))


def prf(P, tol, vs=ids):
    t = fp = fn = 0
    for v in vs:
        m = len(C.match(sorted(P[v]), G[v], tol)); t += m; fp += len(P[v]) - m; fn += len(G[v]) - m
    return C.prf(t, fp, fn)


def rand_f1(P, tol, reps=50):
    out = []
    for s in range(reps):
        r = random.Random(s)
        out.append(prf({v: [r.uniform(0, dur[v]) for _ in P[v]] for v in ids}, tol)[2])
    return sum(out) / reps


def to_time(key, idx, mode):
    t = R[key]['times']
    return {v: [((t[v][int(i) - 1] + t[v][int(i)]) / 2 if mode == 'mid' else t[v][int(i)]) for i in idx[v]] for v in ids}


def peaks(score, thr, dist):
    s = np.array(score, float); s[0] = -np.inf
    taken = np.zeros(len(s), bool); out = []
    for i in np.argsort(-s):
        if not np.isfinite(s[i]) or s[i] < thr: break
        if taken[max(0, i - dist + 1):i + dist].any(): continue
        taken[i] = True; out.append(int(i))
    return sorted(out)


def op_c(key):
    sc, t = R[key]['scores'], R[key]['times']
    rng = random.Random(7); order = ids[:]; rng.shuffle(order)
    fold = {v: i % 4 for i, v in enumerate(order)}
    preds, chosen = {}, []
    for k in range(4):
        tr = [v for v in ids if fold[v] != k]; te = [v for v in ids if fold[v] == k]
        allv = np.concatenate([np.array(sc[v][1:]) for v in tr])
        best = (-1, None)
        for dist in range(1, 13):
            for thr in np.unique(np.quantile(allv, np.linspace(0.50, 0.995, 100))):
                P = {v: [(t[v][i - 1] + t[v][i]) / 2 for i in peaks(sc[v], thr, dist)] for v in tr}
                f = prf(P, 3, tr)[2]
                if f > best[0]: best = (f, (thr, dist))
        thr, dist = best[1]; chosen.append(dict(fold=k, thr=round(float(thr), 4), dist=dist, train_f1_3=round(best[0], 4)))
        for v in te:
            preds[v] = [(t[v][i - 1] + t[v][i]) / 2 for i in peaks(sc[v], thr, dist)]
    return preds, chosen


rows, per_video = [], {}
def add(name, P, kind):
    n = sum(len(P[v]) for v in ids)
    cells = {tol: (*prf(P, tol), rand_f1(P, tol)) for tol in TOLS}
    rows.append((name, kind, n, n / TOT, cells))
    per_video[name] = {v: dict(n_pred=len(P[v]), n_gt=len(G[v]), tp3=len(C.match(sorted(P[v]), G[v], 3)),
                               tp1=len(C.match(sorted(P[v]), G[v], 1))) for v in ids}

for name, (d, k) in {'control (팀 방식)': (E180 / 'reads/20261027_v1/control', 'segments'),
                     'vc_f1_c60': (E253 / 'reads/full16/vc_f1_c60', 'segments'),
                     'vc_f05_c120': (E253 / 'reads/full16/vc_f05_c120', 'segments'),
                     'p2_f05_c120': (E253 / 'reads/full16/p2_f05_c120', 'segments')}.items():
    add(name, {v: bounds(pred_segments(d / f'{v}.csv', k), 'U0') for v in ids}, 'Gemini 판독')
info = {}
for key in ('R0_A', 'R0_B', 'R3_A', 'R3_B'):
    if 'failed' in R[key]:
        info[key] = R[key]['failed']; continue
    add(f'!167 S5 {key}', to_time(key, R[key]['pred_idx'], 'mid'), 'S1 HGB')
    info[key] = R[key]['info']
for key in ('R0_A', 'R3_A'):
    P, ch = op_c(key); add(f'!167 S5 {key[:2]}_C (사람 CV 운영점)', P, 'S1 HGB'); info[key[:2] + '_C'] = ch
sens = {key: [round(prf(to_time(key, R[key]['pred_idx'], 'cur'), tol)[2], 3) for tol in TOLS] for key in ('R0_A', 'R0_B')}


def boot(a, b, tp, reps=2000):
    """영상 단위 짝지은 부트스트랩 ΔF1(a − b), 95% 구간. F1은 뽑힌 영상들의 micro 합계로 계산한다."""
    def f1(name, vs):
        pv = per_video[name]; t = sum(pv[v][tp] for v in vs)
        return 2 * t / max(1, sum(pv[v]['n_pred'] + pv[v]['n_gt'] for v in vs))
    r = random.Random(0); ds = []
    for _ in range(reps):
        vs = [r.choice(ids) for _ in ids]
        ds.append(f1(a, vs) - f1(b, vs))
    ds.sort()
    return dict(delta=round(f1(a, ids) - f1(b, ids), 4), ci95=[round(ds[int(0.025 * reps)], 4), round(ds[int(0.975 * reps) - 1], 4)])


PAIRS = [('!167 S5 R3_C (사람 CV 운영점)', 'control (팀 방식)'), ('!167 S5 R0_C (사람 CV 운영점)', 'control (팀 방식)'),
         ('!167 S5 R3_C (사람 CV 운영점)', 'p2_f05_c120'), ('!167 S5 R3_C (사람 CV 운영점)', 'vc_f1_c60')]
bootstrap = {f'{a} − {b}': {tp: boot(a, b, tp) for tp in ('tp3', 'tp1')} for a, b in PAIRS}

lines = [f'정답: 사람 검수 16편, 경계 {sum(len(G[v]) for v in ids)}개, {TOT:.1f}분, 분당 {sum(len(G[v]) for v in ids) / TOT:.2f}',
         f"{'방법':<30}{'출력':>6}{'/분':>6} | " + ' | '.join(f'±{t}: P / R / F1 (무작위, 차이)' for t in TOLS)]
for name, kind, n, rate, c in rows:
    lines.append(f'{name:<30}{n:>6}{rate:>6.1f} | ' + ' | '.join(f'{p:.3f}/{r:.3f}/{f:.3f} ({rf:.3f}, {f - rf:+.3f})' for p, r, f, rf in (c[t] for t in TOLS)))
lines.append('운영점 정보 ' + json.dumps(info, ensure_ascii=False))
lines.append(f'민감도(예측 시각=현재 표본) F1 ±1/2/3/5 {sens}')
lines += [f'부트스트랩 {k}: ±3 {v["tp3"]} · ±1 {v["tp1"]}' for k, v in bootstrap.items()]
print('\n'.join(lines))
(paths.RUN / 'score.txt').write_text('\n'.join(lines) + '\n', 'utf-8')
json.dump(dict(rows=[dict(name=a, kind=b, n=n, per_min=r, metrics={str(t): dict(zip(('p', 'r', 'f1', 'random_f1'), c[t])) for t in TOLS})
                     for a, b, n, r, c in rows], op_info=info, sensitivity_cur_time=sens, bootstrap=bootstrap, per_video=per_video,
               gt_per_video={v: dict(n=len(G[v]), duration_s=dur[v]) for v in ids}),
          open(paths.RUN / 'score_dev16.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
