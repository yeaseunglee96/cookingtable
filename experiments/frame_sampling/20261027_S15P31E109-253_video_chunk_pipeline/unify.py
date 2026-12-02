"""정답 기준 통일 채점 (이 실험 안에서만 쓰는 기준. 원본 라벨은 바꾸지 않는다). 모델 호출 없음.

  python unify.py [--runs full16,repeat1] [--boot]

정답 작성자마다 경계를 찍는 방식이 달라(투입 시작만 / 시작·끝 모두, 젓기↔그대로 두기 분리 여부) 같은 변환을
정답과 모든 예측에 똑같이 적용한 뒤 채점한다.
  U0  원래 기준 (같은 라벨 이웃만 합침)
  U1  투입 끝 무시: 사건 구간 바로 뒤에 단계 구간이 오면 그 사이 경계를 지운다
  U2  사건 시작만: 사건(투입·덜기·담기·불 조절·뚜껑) 구간의 시작만 경계로 본다
사건/단계는 라벨 첫 동사로 나눈다(EVENT_VERBS). 예측의 프레임별 라벨(-180 묶음 조건)은 이웃 판독 가운데를 경계로 한 구간으로 바꾼다.
"""
import argparse
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import C, CFG, E180  # noqa: E402

EVENT_VERBS = {
    # 넣기
    'add', 'adding', 'season', 'seasoning', 'pour', 'pouring', 'put', 'putting', 'crack', 'cracking', 'sprinkle', 'sprinkling',
    'garnish', 'garnishing', 'drizzle', 'drizzling',
    # 빼기·옮기기·담기
    'remove', 'removing', 'transfer', 'transferring', 'drain', 'draining', 'set', 'setting', 'serve', 'serving', 'plate',
    'plating', 'take', 'taking',
    # 조건 변화
    'adjust', 'adjusting', 'cover', 'covering', 'uncover', 'uncovering', 'place', 'placing',
}
STOVE = re.compile(r'\b(stove|heat|burner|flame|gas)\b')


def kind(label):
    words = (label or '').lower().split()
    if not words:
        return 'stage'
    w = re.sub(r'[^\w-]', '', words[0])
    if w in EVENT_VERBS:
        return 'event'
    if w in ('turn', 'turning') and STOVE.search(label.lower()):
        return 'event'
    return 'stage'


def merge_same(segs):
    out = []
    for s, e, lab in segs:
        n = C.label_norm(lab)
        if out and C.label_norm(out[-1][2]) == n:
            out[-1][1] = e
        else:
            out.append([s, e, lab])
    return out


def bounds(segs, mode):
    segs = merge_same(segs)
    ks = [kind(l) for _, _, l in segs]
    out = []
    for i in range(1, len(segs)):
        if mode == 'U0':
            out.append(segs[i][0])
        elif mode == 'U1':
            if not (ks[i - 1] == 'event' and ks[i] == 'stage'):
                out.append(segs[i][0])
        elif mode == 'U2':
            if ks[i] == 'event':
                out.append(segs[i][0])
    return out


def pred_segments(path, kind_):
    rows = C.read_csv(path)
    if kind_ == 'segments':
        return [[float(r['start_s']), float(r['end_s']), r['label']] for r in rows if r.get('status') == 'ok']
    pts = sorted((float(r['t_s']), r['label']) for r in rows if r.get('status') == 'ok' and r.get('label'))
    segs = []
    for i, (t, lab) in enumerate(pts):
        s = 0.0 if i == 0 else (pts[i - 1][0] + t) / 2
        if segs and C.label_norm(segs[-1][2]) == C.label_norm(lab):
            continue
        if segs:
            segs[-1][1] = s
        segs.append([s, None, lab])
    if segs:
        segs[-1][1] = 1e9
    return segs


def sources(runs):
    src = {'control': (E180 / 'reads/20261027_v1/control', 'segments')}
    for c in ('full_s1batch', 'm2_n8_b0', 'm5_nnone_b0', 'm0_n15_b0'):
        src[c] = (E180 / 'reads/20261027_v1' / c, 'frames')
    for run in runs:
        for d in sorted((HERE / 'reads' / run).iterdir()):
            if d.is_dir() and len(list(d.glob('*.csv'))) == 16:
                src[f'{d.name}' + ('' if run == 'full16' else f'@{run}')] = (d, 'segments')
    return src


def table(runs, boot):
    videos = C.load_videos()
    src = sources(runs)
    gts = {v['video_id']: [[s, e, l] for s, e, l in C.gt_segments(v)] for v in videos}
    counts = {}
    for name, (d, k) in src.items():
        for mode in ('U0', 'U1', 'U2'):
            for v in videos:
                vid = v['video_id']
                p = bounds(pred_segments(d / f'{vid}.csv', k), mode)
                g = bounds(gts[vid], mode)
                for tol in (2, 5):
                    t = len(C.match(p, g, tol))
                    counts[(name, mode, tol, vid)] = (t, len(p) - t, len(g) - t)
    vids = [v['video_id'] for v in videos]

    def f1(name, mode, tol, vs):
        tp, fp, fn = (sum(counts[(name, mode, tol, v)][i] for v in vs) for i in range(3))
        return C.prf(tp, fp, fn)

    ngt = {m: sum(len(bounds(gts[v], m)) for v in vids) for m in ('U0', 'U1', 'U2')}
    print(f"정답 경계 수: U0 {ngt['U0']}, U1 {ngt['U1']}, U2 {ngt['U2']}")
    rows = []
    for name in src:
        row = [name]
        for mode in ('U0', 'U1', 'U2'):
            p, r, f = f1(name, mode, 5, vids)
            row += [round(f, 4), round(p, 4), round(r, 4), round(f1(name, mode, 2, vids)[2], 4)]
        rows.append(row)
    hdr = ['cond'] + [f'{m}_{k}' for m in ('U0', 'U1', 'U2') for k in ('f1_5', 'p_5', 'r_5', 'f1_2')]
    out = HERE / 'runs' / 'unified'
    C.write_csv(out / 'summary.csv', hdr, rows)
    w = max(len(r[0]) for r in rows)
    print(f"{'cond':<{w}}   U0 F1±5 (P/R)          U1 F1±5 (P/R)          U2 F1±5 (P/R)          | F1±2 U0/U1/U2")
    for r in rows:
        print(f"{r[0]:<{w}}   " + '   '.join(f"{r[1+4*i]:.3f} ({r[2+4*i]:.2f}/{r[3+4*i]:.2f})" for i in range(3))
              + f"   | {r[4]:.3f}/{r[8]:.3f}/{r[12]:.3f}")
    if boot:
        rng = random.Random(20261027)
        samples = [[rng.choice(vids) for _ in vids] for _ in range(2000)]
        lines = []
        for name in src:
            if name == 'control':
                continue
            for mode in ('U1', 'U2'):
                ds = sorted(f1(name, mode, 5, s)[2] - f1('control', mode, 5, s)[2] for s in samples)
                d = f1(name, mode, 5, vids)[2] - f1('control', mode, 5, vids)[2]
                lines.append([name, mode, round(d, 4), round(ds[50], 4), round(ds[1949], 4)])
        C.write_csv(out / 'delta_vs_control.csv', ['cond', 'mode', 'df1_5', 'ci_low', 'ci_high'], lines)
        for l in lines:
            print(f"{l[0]:<{w}} {l[1]} ΔF1 vs control {l[2]:+.3f} [{l[3]:+.3f}, {l[4]:+.3f}]")


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', default='full16,repeat1')
    ap.add_argument('--boot', action='store_true')
    a = ap.parse_args()
    table(a.runs.split(','), a.boot)
