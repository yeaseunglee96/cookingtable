"""VLM 구간 + 고전 움직임 HMM 결합 (임베딩·추가 모델 호출 없음).

  python motion_hmm.py --src full16/vc_f05_c120 [--grid]

VLM(영상 조각 판독)은 사건과 큰 단계를 맡고, 단계 구간 안의 "젓기 ↔ 그대로 두기"는 거친 해상도 움직임(cv_features.coarse)
으로 2상태 비터비 디코딩을 해서 나눈다. 상태 평균은 영상마다 단계 구간의 움직임을 2-군집해서 정한다(정답 미사용).
그대로 두는 구간은 "Leaving <내용물> to cook" 라벨을 붙인다. 결과는 reads/<run>/<조건>+mh/에 대조군 형식 CSV로 쓴다.
"""
import argparse
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import COLS, C  # noqa: E402
from cv_features import features  # noqa: E402
from unify import kind, merge_same, pred_segments  # noqa: E402


def per_second(video, feat='coarse'):
    f = features(video)[feat]
    n = len(f) // 4
    x = np.log(np.array([f[4 * t:4 * t + 4].mean() for t in range(n)]) + 0.1)
    return (x - np.median(x)) / (np.percentile(x, 75) - np.percentile(x, 25) + 1e-6)


def two_means(z):
    lo, hi = np.percentile(z, 25), np.percentile(z, 75)
    for _ in range(30):
        m = z > (lo + hi) / 2
        if m.all() or not m.any():
            break
        lo, hi = z[~m].mean(), z[m].mean()
    sd = np.sqrt(((np.where(z > (lo + hi) / 2, z - hi, z - lo)) ** 2).mean()) + 1e-3
    return lo, hi, sd


def viterbi(z, lo, hi, sd, switch):
    """상태 0=그대로, 1=젓기. 가우스 로그우도 + 전환마다 switch만큼 벌점."""
    ll = np.stack([-0.5 * ((z - lo) / sd) ** 2, -0.5 * ((z - hi) / sd) ** 2], axis=1)
    n = len(z)
    score = ll[0].copy()
    back = np.zeros((n, 2), dtype=int)
    for t in range(1, n):
        new = np.empty(2)
        for s in range(2):
            stay, move = score[s], score[1 - s] - switch
            back[t, s] = s if stay >= move else 1 - s
            new[s] = max(stay, move) + ll[t, s]
        score = new
    path = np.zeros(n, dtype=int)
    path[-1] = int(np.argmax(score))
    for t in range(n - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return path


def runs_of(path):
    out, s = [], 0
    for t in range(1, len(path) + 1):
        if t == len(path) or path[t] != path[s]:
            out.append([s, t, int(path[s])])
            s = t
    return out


def min_duration(runs, d):
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for i, (s, e, st) in enumerate(runs):
            if e - s < d:
                j = i - 1 if i > 0 else i + 1
                if i > 0 and i + 1 < len(runs) and runs[i + 1][1] - runs[i + 1][0] > runs[i - 1][1] - runs[i - 1][0]:
                    j = i + 1
                runs[j][0], runs[j][1] = min(runs[j][0], s), max(runs[j][1], e)
                del runs[i]
                merged = []
                for r in runs:
                    if merged and merged[-1][2] == r[2]:
                        merged[-1][1] = r[1]
                    else:
                        merged.append(r)
                runs[:] = merged
                changed = True
                break
    return runs


def still_label(label):
    m = re.match(r'(?i)^(cooking|stir-frying|frying|stirring|sauteing|sautéing|mixing|tossing|simmering|boiling)\s+(.*)$', label.strip())
    obj = m.group(2) if m else 'food'
    return f'Leaving {obj} to cook'


def refine(segs, z, switch=4.0, dmin=5, lmin=8):
    stage_secs = np.concatenate([z[int(s):int(min(e, len(z)))] for s, e, l in segs if kind(l) == 'stage' and e - s >= lmin] or [z])
    lo, hi, sd = two_means(stage_secs)
    out = []
    for s, e, l in segs:
        a, b = int(np.ceil(s)), int(min(np.floor(e), len(z)))
        if kind(l) == 'event' or e - s < lmin or b - a < lmin or l.lower().startswith('leaving'):
            out.append([s, e, l])
            continue
        rs = min_duration(runs_of(viterbi(z[a:b], lo, hi, sd, switch)), dmin)
        for k, (rs_, re_, st) in enumerate(rs):
            st_s = s if k == 0 else a + rs_
            en_s = e if k == len(rs) - 1 else a + re_
            out.append([st_s, en_s, l if st == 1 else still_label(l)])
    return merge_same(out)


def snap_events(segs, video, win):
    """사건 구간의 시작을 ±win초 안에서 거친 움직임(4Hz)이 가장 크게 뛰는 시각으로 옮긴다. 순서가 뒤집히면 옮기지 않는다."""
    f = features(video)['coarse']
    out = [list(x) for x in segs]
    for i in range(1, len(out)):
        if kind(out[i][2]) != 'event':
            continue
        t = out[i][0]
        lo, hi = max(0, int((t - win) * 4)), min(len(f) - 1, int((t + win) * 4))
        if hi <= lo:
            continue
        rise = f[lo + 1:hi + 1] - f[lo:hi]
        nt = (lo + 1 + int(np.argmax(rise))) / 4
        if out[i - 1][0] < nt < out[i][1]:
            out[i - 1][1] = nt
            out[i][0] = nt
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default='full16/vc_f05_c120')
    ap.add_argument('--switch', type=float, default=4.0)
    ap.add_argument('--dmin', type=int, default=5)
    ap.add_argument('--feat', default='coarse')
    ap.add_argument('--snap', type=float, default=0, help='사건 시작 경계를 ±snap초 안의 움직임 봉우리로 옮김(0이면 안 함)')
    ap.add_argument('--no-hmm', action='store_true')
    a = ap.parse_args()
    run, cond = a.src.split('/')
    name = cond + ('' if a.no_hmm else '+mh' + ('' if (a.switch, a.dmin) == (4.0, 5) else f'_s{a.switch:g}_d{a.dmin}')
                   + ('' if a.feat == 'coarse' else f'_{a.feat}')) + (f'+snap{a.snap:g}' if a.snap else '')
    for v in C.load_videos():
        vid = v['video_id']
        segs = merge_same(pred_segments(HERE / 'reads' / run / cond / f'{vid}.csv', 'segments'))
        segs[-1][1] = min(segs[-1][1], float(v['duration_s']))
        new = segs if a.no_hmm else refine(segs, per_second(v, a.feat), a.switch, a.dmin)
        if a.snap:
            new = snap_events(new, v, a.snap)
        rows = [dict(video_id=vid, window_id=0, start_s=round(s, 3), end_s=round(e, 3), label=l, status='ok', prompt_version=name)
                for s, e, l in new]
        old = C.read_csv(HERE / 'reads' / run / cond / f'{vid}.csv')
        ptok = sum(int(r['prompt_tokens'] or 0) for r in old)
        otok = sum(int(r['output_tokens'] or 0) for r in old)
        rows[0].update(prompt_tokens=ptok, output_tokens=otok)  # 토큰은 원 판독 그대로(후처리는 무료)
        C.write_csv(HERE / 'reads' / run / name / f'{vid}.csv', COLS, [[r.get(c, '') for c in COLS] for r in rows])
    print('written', name)


if __name__ == '__main__':
    main()
