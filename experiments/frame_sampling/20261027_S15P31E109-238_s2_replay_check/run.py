"""전수 묶음 판독 재생: full_s1batch 판독 기록에서 선별 시각의 라벨만 골라 다른 조건의 판독을 흉내 낸다. 모델 호출 없음.

  python experiments/frame_sampling/20261027_S15P31E109-238_s2_replay_check/run.py --run 20261027_v1

1) 검증: 실제로 판독한 5개 조건을 재생해 16편 합산 F1과 영상별 F1을 실제 판독과 비교한다.
2) 탐색: 마진 × 안전망 격자와 이분 탐색 변형을 재생해 F1과 토큰(추정)을 낸다.
선별·경계·매칭·짝지은 부트스트랩은 S15P31E109-180 실험 폴더의 select_frames.py·common.py·evaluate.py를 그대로 쓴다.
출력: runs/<실행ID>/replay_vs_actual.csv, grid.csv, per_video.csv, protocol.json
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import random
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
SRC = ROOT / CFG['source']['experiment']
sys.path.insert(0, str(SRC))
import common  # noqa: E402
from common import boundaries, gt_boundaries, label_norm, load_videos, match, prf, read_csv  # noqa: E402
from evaluate import paired_delta  # noqa: E402
from select_frames import select  # noqa: E402

TOL = common.CFG['main_tolerance']
READS = SRC / 'reads' / CFG['source']['run']
METRICS = SRC / 'runs' / CFG['source']['run'] / 'metrics'
FULL = CFG['source']['full_condition']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reads_of(cond, vid):
    """{t: label_norm 또는 None}. evaluate.py의 묶음 모드와 같은 방식."""
    rows = read_csv(READS / cond / f'{vid}.csv')
    return {int(float(r['t_s'])): (r.get('label_norm') or label_norm(r['label'])) if r['status'] == 'ok' else None for r in rows}


def counts(reads, gt):
    pred = [m for m, _, _ in boundaries(reads)]
    tp = len(match(pred, gt, TOL))
    return dict(tp_5=tp, fp_5=len(pred) - tp, fn_5=len(gt) - tp)


def bisect(full, reads, stop):
    """이웃한 두 판독의 라벨이 다르고 간격이 stop초보다 크면 가운데 초를 전수 기록에서 더 읽는다. 더 읽을 곳이 없을 때까지."""
    got = dict(reads)
    while True:
        pts = sorted(t for t in got if got[t])
        new = [(a + b) // 2 for a, b in zip(pts, pts[1:]) if got[a] != got[b] and b - a > stop and (a + b) // 2 not in got]
        if not new:
            return got
        for t in new:
            got[t] = full.get(t)


def f1_of(rows):
    return prf(sum(r['tp_5'] for r in rows), sum(r['fp_5'] for r in rows), sum(r['fn_5'] for r in rows))


def actual_rows(cond, vids):
    """원 실험의 영상별 지표(evaluate.py per-video 결과)."""
    out = {}
    for v in vids:
        for r in read_csv(METRICS / 'per_video' / f'{v}.csv'):
            if r['reader'] == 'gemini' and r['cond'] == cond:
                out[v] = {k: int(r[k]) for k in ('tp_5', 'fp_5', 'fn_5')} | dict(frames=int(r['frames']))
    return out


def token_model():
    """실제 5개 조건의 토큰 비(대조군=1)를 판독 프레임 수에 직선으로 맞춘다. 5개 조건은 호출 수가 같다(310~311회)."""
    rows = {r['cond']: r for r in read_csv(METRICS / 'summary.csv') if r['reader'] == 'gemini'}
    pts = [(int(rows[c]['frames']), float(rows[c]['token_ratio_vs_control'])) for c in CFG['validate_conditions']]
    mx, my = statistics.mean(p[0] for p in pts), statistics.mean(p[1] for p in pts)
    b = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    a = my - b * mx
    resid = max(abs(a + b * x - y) for x, y in pts)
    return a, b, resid, pts


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', default=CFG['run_id'])
    out_dir = HERE / 'runs' / ap.parse_args().run
    out_dir.mkdir(parents=True, exist_ok=True)

    vids = [v for vs in common.CFG['owners'].values() for v in vs]
    videos = load_videos(ids=vids)
    minutes = sum(v['duration_s'] for v in videos) / 60
    full = {v['video_id']: reads_of(FULL, v['video_id']) for v in videos}
    gt = {v['video_id']: gt_boundaries(v['video_id']) for v in videos}

    def replay(cid, stop=None):
        rows = {}
        for v in videos:
            vid = v['video_id']
            got = {t: full[vid].get(t) for t, *_ in select(v, cid)}
            if stop:
                got = bisect(full[vid], got, stop)
            rows[vid] = counts(got, gt[vid]) | dict(frames=len(got))
        return rows

    per_video = []
    # 1) 검증
    ctrl, up = actual_rows('control', vids), actual_rows(FULL, vids)
    check = []
    for cid in CFG['validate_conditions']:
        rep, act = replay(cid), actual_rows(cid, vids)
        d = [f1_of([r])[2] - f1_of([act[v]])[2] for v, r in rep.items()]
        pr, pa = f1_of(rep.values()), f1_of(act.values())
        check.append(dict(cond=cid, frames=sum(r['frames'] for r in rep.values()), replay_precision=round(pr[0], 4), replay_recall=round(pr[1], 4),
                          replay_f1=round(pr[2], 4), actual_precision=round(pa[0], 4), actual_recall=round(pa[1], 4), actual_f1=round(pa[2], 4),
                          f1_diff=round(pr[2] - pa[2], 4), per_video_diff_mean=round(statistics.mean(d), 4), per_video_diff_sd=round(statistics.pstdev(d), 4),
                          per_video_abs_max=round(max(abs(x) for x in d), 4)))
        for v in vids:
            per_video.append(dict(video_id=v, cond=cid, kind='replay', **rep[v]))
            per_video.append(dict(video_id=v, cond=cid, kind='actual', **act[v]))

    # 2) 탐색
    a, b, resid, pts = token_model()
    rng = random.Random(CFG['bootstrap']['seed'])
    variants = [(f"m{m}_n{n if n else 'none'}_b0", None) for m in CFG['grid']['margins'] for n in CFG['grid']['safety_nets']]
    variants += [(x['base'], x['stop_s']) for x in CFG['bisect']]
    grid = []
    for cid, stop in variants:
        rep = replay(cid, stop)
        p, r, f = f1_of(rep.values())
        frames = sum(x['frames'] for x in rep.values())
        dfu, dfl, dfh = paired_delta(rep, up, rng)
        dcu, dcl, dch = paired_delta(rep, ctrl, rng)
        name = cid if not stop else cid.replace('_b0', f'_bisect{stop}')
        grid.append(dict(cond=name, margin=common.parse_cond(cid)['margin'], safety_net=common.parse_cond(cid)['net'] or '', bisect_stop_s=stop or '',
                         frames=frames, frames_per_min=round(frames / minutes, 2), token_ratio_est=round(a + b * frames, 3),
                         precision_5=round(p, 4), recall_5=round(r, 4), f1_5=round(f, 4), df1_vs_full=dfu, df1_vs_full_ci_low=dfl, df1_vs_full_ci_high=dfh,
                         df1_vs_control=dcu, df1_vs_control_ci_low=dcl, df1_vs_control_ci_high=dch))
        for v in vids:
            per_video.append(dict(video_id=v, cond=name, kind='replay', **rep[v]))
    best = -1
    for g in sorted(grid, key=lambda g: (g['frames'], -g['f1_5'])):
        g['on_frontier'] = int(g['f1_5'] > best)
        best = max(best, g['f1_5'])

    def write(name, rows):
        with open(out_dir / name, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    write('replay_vs_actual.csv', check)
    write('grid.csv', grid)
    write('per_video.csv', per_video)
    inputs = sorted((READS / FULL).glob('*.csv')) + [p for c in CFG['validate_conditions'] for p in sorted((READS / c).glob('*.csv'))]
    inputs += sorted((METRICS / 'per_video').glob('*.csv')) + [METRICS / 'summary.csv']
    protocol = dict(jira='S15P31E109-238', run=out_dir.name, started_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                    command=' '.join(['python', *sys.argv]), git_head=git('rev-parse', 'HEAD'),
                    git_dirty_paths=[l[3:] for l in git('status', '--porcelain', '--', str(HERE.relative_to(ROOT))).splitlines()],
                    code_sha256={p.name: sha256(p) for p in (HERE / 'run.py', HERE / 'config.yaml', SRC / 'common.py', SRC / 'select_frames.py', SRC / 'evaluate.py')},
                    inputs_sha256={str(p.relative_to(ROOT)).replace('\\', '/'): sha256(p) for p in inputs},
                    videos=vids, minutes=round(minutes, 3), tolerance_s=TOL,
                    token_model=dict(intercept=round(a, 4), per_frame=round(b, 7), max_abs_residual=round(resid, 4), points=pts,
                                     note='토큰 비(대조군=1) ≈ intercept + per_frame × 판독 프레임. 이분 탐색은 순차 호출이 늘어 실제보다 적게 추정된다'),
                    model_calls=0)
    (out_dir / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for c in check:
        print(f"{c['cond']}: replay F1 {c['replay_f1']} vs actual {c['actual_f1']} (diff {c['f1_diff']:+}, per-video sd {c['per_video_diff_sd']})")
    print(f'token model: {a:.3f} + {b:.6f} x frames (max residual {resid:.3f})')
    for g in grid:
        if g['on_frontier'] or g['cond'] in ('m2_n8_b0', 'm1_n16_bisect1', 'm1_n10_b0'):
            print(f"{'*' if g['on_frontier'] else ' '} {g['cond']}: tokens~{g['token_ratio_est']} F1 {g['f1_5']} vs full {g['df1_vs_full']} [{g['df1_vs_full_ci_low']}, {g['df1_vs_full_ci_high']}]")
    print('wrote', out_dir)


if __name__ == '__main__':
    main()
