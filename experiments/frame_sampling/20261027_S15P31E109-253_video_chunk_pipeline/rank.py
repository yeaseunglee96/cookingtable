"""모든 방법을 같은 16편·같은 기준으로 채점해 순위를 낸다. 모델 호출 없음.

  python rank.py [--boot]

종합 점수 = (U0 F1±5 + U2 F1±5) / 2. U0은 원래 정답 기준, U2는 통일 기준(사건 시작만, unify.py).
토큰은 판독 CSV에 적힌 호출 사용량 합(후처리는 0). 앙상블은 구성 판독의 토큰을 더한다.
"""
import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import C, E180  # noqa: E402
from unify import bounds, pred_segments  # noqa: E402

ENSEMBLES = {}


def tokens(d, ids):
    t = 0
    for vid in ids:
        for r in C.read_csv(d / f'{vid}.csv'):
            t += int(float(r.get('prompt_tokens') or 0)) + int(float(r.get('output_tokens') or 0))
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boot', action='store_true')
    a = ap.parse_args()
    videos = C.load_videos()
    ids = [v['video_id'] for v in videos]
    gts = {v['video_id']: [[s, e, l] for s, e, l in C.gt_segments(v)] for v in videos}
    src = {'control (팀 방식)': (E180 / 'reads/20261027_v1/control', 'segments'),
           'm2_n8_b0 (기존 S2 제안)': (E180 / 'reads/20261027_v1/m2_n8_b0', 'frames'),
           'full_s1batch': (E180 / 'reads/20261027_v1/full_s1batch', 'frames')}
    for d in sorted((HERE / 'reads' / 'full16').iterdir()):
        if d.is_dir() and len(list(d.glob('*.csv'))) == 16:
            src[d.name] = (d, 'segments')
    for d in sorted((HERE / 'reads' / 'repeat1').iterdir()):
        if d.is_dir() and len(list(d.glob('*.csv'))) == 16:
            src[d.name + '@재실행'] = (d, 'segments')
    cnt, tok = {}, {}
    for name, (d, k) in src.items():
        tok[name] = tokens(d, ids)
        for vid in ids:
            ps = pred_segments(d / f'{vid}.csv', k)
            for m in ('U0', 'U2'):
                g = bounds(gts[vid], m)
                p = bounds(ps, m)
                for tol in (2, 5):
                    t = len(C.match(p, g, tol))
                    cnt[(name, m, tol, vid)] = (t, len(p) - t, len(g) - t)

    def f(name, m, tol, vs):
        return C.prf(*(sum(cnt[(name, m, tol, v)][i] for v in vs) for i in range(3)))

    rows = []
    for name in src:
        u0, u2 = f(name, 'U0', 5, ids), f(name, 'U2', 5, ids)
        rows.append(dict(cond=name, tokens=tok[name], ratio=tok[name] / tok['control (팀 방식)'], score=(u0[2] + u2[2]) / 2,
                         u0=u0, u2=u2, u0_2=f(name, 'U0', 2, ids)[2], u2_2=f(name, 'U2', 2, ids)[2]))
    rows.sort(key=lambda r: (-round(r['score'], 4), r['tokens']))
    out = HERE / 'runs' / 'ranking'
    C.write_csv(out / 'ranking.csv', ['rank', 'cond', 'tokens', 'token_ratio', 'score', 'u0_f1_5', 'u0_p_5', 'u0_r_5', 'u0_f1_2',
                                      'u2_f1_5', 'u2_p_5', 'u2_r_5', 'u2_f1_2'],
                [[i + 1, r['cond'], r['tokens'], round(r['ratio'], 4), round(r['score'], 4), *[round(x, 4) for x in r['u0']], round(r['u0_2'], 4),
                  *[round(x, 4) for x in r['u2']], round(r['u2_2'], 4)] for i, r in enumerate(rows)])
    w = max(len(r['cond']) for r in rows)
    print(f"{'#':>2} {'cond':<{w}} {'tokens':>9} {'ratio':>6}  score   U0 F1±5 (P/R)       U2 F1±5 (P/R)       F1±2 U0/U2")
    for i, r in enumerate(rows):
        print(f"{i + 1:>2} {r['cond']:<{w}} {r['tokens']:>9} {r['ratio']:>6.1%}  {r['score']:.3f}   "
              f"{r['u0'][2]:.3f} ({r['u0'][0]:.2f}/{r['u0'][1]:.2f})   {r['u2'][2]:.3f} ({r['u2'][0]:.2f}/{r['u2'][1]:.2f})   "
              f"{r['u0_2']:.3f}/{r['u2_2']:.3f}")
    if a.boot:
        rng = random.Random(11)
        S = [[rng.choice(ids) for _ in ids] for _ in range(2000)]
        best = rows[0]['cond']
        lines = []
        for r in rows[1:]:
            ds = sorted(((f(best, 'U0', 5, s)[2] + f(best, 'U2', 5, s)[2]) - (f(r['cond'], 'U0', 5, s)[2] + f(r['cond'], 'U2', 5, s)[2])) / 2
                        for s in S)
            lines.append([best, r['cond'], round(rows[0]['score'] - r['score'], 4), round(ds[50], 4), round(ds[1949], 4)])
            print(f"1위 − {r['cond']}: {lines[-1][2]:+.3f} [{lines[-1][3]:+.3f}, {lines[-1][4]:+.3f}]")
        C.write_csv(out / 'best_vs_others.csv', ['best', 'other', 'd_score', 'ci_low', 'ci_high'], lines)


if __name__ == '__main__':
    main()
