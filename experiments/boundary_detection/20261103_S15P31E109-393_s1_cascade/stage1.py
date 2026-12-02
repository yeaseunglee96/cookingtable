"""S15P31E109-393 1단계 검증: 저수준 36차원 · KTS(S15P31E109-301 N12)를 이 PC에서 다시 돌리고 정답과 맞춰 본다.

    python stage1.py run --run <id> [--jobs 1] [--only <key> ...]   # 특징 새로 계산 → 후보·시간 (라벨 읽지 않음)
    python stage1.py evaluate --run <id>                           # A 16편 · B 15편 정답 채점, 저장 후보 재현 확인

실행 환경은 Robotable/.venv-e109run(Python 3.10.18, opencv 4.11, imageio-ffmpeg 7.1)이다. families_v1 후보를 만든
환경과 같다. 특징 코드는 S15P31E109-301의 extract.low_features, methods.zscore·to_1hz·kts를 수정 없이 불러 쓴다.
캐시 위치만 이 실행 폴더로 바꿔 매번 새로 계산한다. 모델 API 호출 없음.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
F301 = ROOT / 'experiments/boundary_detection/20261028_S15P31E109-301_s1_method_families'
IVN = ROOT / 'experiments/boundary_detection/20261021_nokey_internvideo_next_features/runs'
sys.path.insert(0, str(F301))
import common as C  # noqa: E402
import extract as E  # noqa: E402
import methods as MT  # noqa: E402
import run as RUN  # noqa: E402

SAVED = 'families_v1'
TOLS = (1, 3, 5)
RADII = (2, 3)
STAGE1_BUDGET, IVN_BUDGET, HIT_TOL = '8', '4', 3
# 사용자 지정(2026-11-03): A = 박재현·장효준이 라벨하지 않은 Dataset 16편, B = 로보터블 시트 15편 중 필라프3을 뺀 14편
B_EXCLUDE = {'e65db103d9c6'}


def benchmarks():
    bench = C.benchmarks()
    bench['B'] = [it for it in bench['B'] if it['key'] not in B_EXCLUDE]
    return bench
# IVN 4초 클립 창 변화(2초) 후보를 만들 저장 특징: Dataset 15편과 시트 13편(같은 원래 추출기)
IVN_FEATURES = [IVN / '20261021_ivn_large_v1/features', IVN / '20261021_ivn_sheets13_v1/features']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def one(args):
    """영상 하나: 저수준 특징(새로 계산) → 1Hz z-score → KTS 분당 2·4·8개. 단계별 벽시계 시간."""
    v, cache = args
    E.CACHE = cache  # extract.low_features 는 모듈 전역 CACHE 아래에 쓴다
    t0 = time.perf_counter()
    _, msg = E.low_features(v)
    feat_s = time.perf_counter() - t0
    assert msg != 'cached', v['key']
    z = np.load(cache / v['key'] / 'low_4hz.npz')
    low, fps = z['x'].astype(np.float64), int(z['fps'])
    counts = C.budget_counts(v['duration_s'])
    t1 = time.perf_counter()
    cands = MT.kts(MT.zscore(MT.to_1hz(low, fps)), counts)  # methods.N12_lowlevel_kts 와 같은 계산
    kts_s = time.perf_counter() - t1
    return dict(key=v['key'], duration_s=v['duration_s'], frames_4fps=len(low), budget_counts=counts,
                feature_s=round(feat_s, 2), kts_s=round(kts_s, 3), N12_lowlevel_kts=cands)


def cmd_run(a):
    out = HERE / 'runs' / a.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    cache = out / 'cache'
    vids = C.videos()
    keys = sorted(vids) if not a.only else sorted(k for k in vids if k in a.only)
    jobs = [(vids[k], cache) for k in keys]
    t0 = time.perf_counter()
    receipts = {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for rec in ex.map(one, jobs):
            p = out / 'candidates' / f"{rec['key']}.json"
            p.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
            receipts[rec['key']] = {k: rec[k] for k in ('duration_s', 'frames_4fps', 'feature_s', 'kts_s')}
            print(rec['key'], f"{rec['feature_s']}s features, {60 * rec['feature_s'] / rec['duration_s']:.1f} s/min", flush=True)
    wall = time.perf_counter() - t0
    secs = sum(v['duration_s'] for v in receipts.values())
    (out / 'run.json').write_text(json.dumps(dict(
        task='S15P31E109-393', run=a.run, command=' '.join(sys.argv), jobs=a.jobs, videos=len(receipts),
        video_seconds=round(secs, 1), wall_s=round(wall, 1), seconds_per_video_minute=round(60 * wall / secs, 2),
        feature_seconds_per_video_minute_sum=round(60 * sum(v['feature_s'] for v in receipts.values()) / secs, 2),
        clock='time.perf_counter wall clock; feature_s = low_features (ffmpeg 4fps 320x180 decode + 36d features), kts_s = z-score + KTS',
        git_head=git('rev-parse', 'HEAD'), git_dirty=git('status', '--porcelain', '--', str(HERE)),
        code_sha256={'stage1.py': sha(__file__), **{f'301/{f}': sha(F301 / f) for f in ('common.py', 'extract.py', 'methods.py', 'config.yaml')}},
        python=platform.python_version(), platform=platform.platform(), opencv=__import__('cv2').__version__,
        ffmpeg=subprocess.run([E.ffmpeg(), '-version'], capture_output=True, text=True).stdout.splitlines()[0],
        cpu=platform.processor(), labels_read=False, model_api_calls=0, receipts=receipts), ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(receipts)} videos, {secs:.0f} video-s, wall {wall:.1f} s = {60 * wall / secs:.2f} s per video-minute (jobs={a.jobs})')


def window_change(x, w):
    # ../20261021_nokey_internvideo_next_features/window_sweep.py 와 같은 계산(저장 IVN 후보의 방법)
    x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    score = np.zeros(len(x))
    for i in range(1, len(x)):
        a, b = x[max(0, i - w):i].mean(0), x[i:i + w].mean(0)
        score[i] = 1 - a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-10)
    return score


def ivn_candidates(vids):
    """IVN clip 창 변화(2초) 후보, 1단계와 같은 분당 예산. 저장 특징이 없는 영상은 빠진다."""
    out = {}
    for k, v in vids.items():
        path = next((p for d in IVN_FEATURES for p in d.glob(f'sha256-{k}.*.npz')), None)
        if path is None:
            continue
        with np.load(path) as d:
            x = d['clip'].astype(np.float64)
        times = np.arange(len(x), dtype=float)
        ranked = C.ranked_peaks(times, window_change(x, 2), gap=3.0)
        out[k] = {b: sorted(float(times[i]) for i in ranked[:n]) for b, n in C.budget_counts(v['duration_s']).items()}
    return out


def near(x, cands, r):
    return len(cands) > 0 and float(np.min(np.abs(np.asarray(cands) - x))) <= r


def union_len(cands, r, dur):
    tot, cur = 0.0, None
    for lo, hi in sorted((max(0.0, c - r), min(dur, c + r)) for c in cands):
        if cur is None or lo > cur[1]:
            tot += cur[1] - cur[0] if cur else 0.0
            cur = [lo, hi]
        else:
            cur[1] = max(cur[1], hi)
    return tot + (cur[1] - cur[0] if cur else 0.0)


def cmd_evaluate(a):
    out = HERE / 'runs' / a.run
    live = {}
    for p in (out / 'candidates').glob('*.json'):
        j = json.loads(p.read_text(encoding='utf-8'))
        live[j['key']] = j['N12_lowlevel_kts']
    saved = RUN.load_candidates(SAVED)
    vids = C.videos()
    # 1) 재현: 이 PC에서 새로 계산한 후보 = 저장 후보(families_v1)
    repro = []
    for k in sorted(live):
        s = saved['N12_lowlevel_kts'].get(k)
        repro.append(dict(key=k, saved=s is not None,
                          **{f'b{b}_same': (s is not None and [round(t, 3) for t in live[k][b]] == [round(t, 3) for t in s[b]]) for b in ('2', '4', '8')},
                          **{f'b{b}_moved': (None if s is None else len(set(map(lambda t: round(t, 3), live[k][b])) ^ set(map(lambda t: round(t, 3), s[b]))) // 2) for b in ('2', '4', '8')}))
    RUN.write(out / 'reproduction.csv', repro)
    # 2) 채점: 1단계 단독 성능과 캐스케이드 거름망 성능
    methods = {'N12_lowlevel_kts(이번 실행)': live, 'N12_lowlevel_kts(저장)': saved['N12_lowlevel_kts'],
               'uniform_new(균일 간격)': saved['uniform_new'], 'ivn_clip_w2(IVN 전 구간)': ivn_candidates(vids)}
    detect, filt = [], []
    for bname, items in benchmarks().items():
        for m, c in methods.items():
            for budget in ('2', '4', '8'):
                for tol in TOLS:
                    rows = RUN.counts_for(items, c, budget, tol)
                    if not rows:
                        continue
                    tp, npred, ngt = np.sum(list(rows.values()), 0)
                    p, r, f = RUN.prf(tp, npred, ngt)
                    detect.append(dict(bench=bname, method=m, budget=budget, tol=tol, videos=len(rows), tp=int(tp), pred=int(npred),
                                       gt=int(ngt), P=round(p, 4), R=round(r, 4), F1=round(f, 4)))
        ivn = methods['ivn_clip_w2(IVN 전 구간)']
        hits = {it['key']: [x['candidate_s'] for x in C.match(it['boundaries'], ivn[it['key']][IVN_BUDGET], HIT_TOL)['matches']]
                for it in items if it['key'] in ivn}
        for m in ('N12_lowlevel_kts(이번 실행)', 'uniform_new(균일 간격)'):
            c = methods[m]
            for r in RADII:
                cov = ng = tl = total = keep = nh = nv = 0
                for it in items:
                    if it['key'] not in c:
                        continue
                    s1, d = c[it['key']][STAGE1_BUDGET], vids[it['key']]['duration_s']
                    cov += sum(near(g, s1, r) for g in it['boundaries'])
                    ng += len(it['boundaries'])
                    tl += union_len(s1, r, d)
                    total += d
                    nv += 1
                    if it['key'] in hits:
                        keep += sum(near(h, s1, r) for h in hits[it['key']])
                        nh += len(hits[it['key']])
                filt.append(dict(bench=bname, stage1=m, budget=STAGE1_BUDGET, radius_s=r, videos=nv, boundaries=ng,
                                 cover=round(cov / ng, 4), timeline=round(tl / total, 4),
                                 ivn_videos=len(hits), ivn_hits=nh, ivn_keep=round(keep / nh, 4) if nh else ''))
    RUN.write(out / 'detect_metrics.csv', detect)
    RUN.write(out / 'filter_metrics.csv', filt)
    # 3) 이번 채점 코드가 301 결과를 그대로 재현하는가(저장 후보 행 = families_v1/metrics.csv)
    with (F301 / 'runs' / SAVED / 'metrics.csv').open(encoding='utf-8-sig') as f:
        ref = {(r['bench'], r['budget'], float(r['tol'])): r for r in csv.DictReader(f) if r['method'] == 'N12_lowlevel_kts'}
    same = [float(ref[(d['bench'], d['budget'], float(d['tol']))]['F1']) == d['F1']
            for d in detect if d['method'] == 'N12_lowlevel_kts(저장)' and d['bench'] == 'A']  # B는 301(15편)과 영상 목록이 달라 A만 대조
    summary = dict(reproduced_videos=sum(all(r[f'b{b}_same'] for b in '248') for r in repro), videos=len(repro),
                   scorer_matches_301_rows=f'{sum(same)}/{len(same)}', label_sets={k: len(v) for k, v in benchmarks().items()},
                   label_sha256={b: {it['key']: it['label_sha256'] for it in items} for b, items in benchmarks().items()},
                   evaluate_code_sha256=sha(__file__), git_head=git('rev-parse', 'HEAD'))
    (out / 'evaluate_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'label_sha256'}, ensure_ascii=False, indent=1))
    for d in filt:
        print(d)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('--run', required=True); r.add_argument('--jobs', type=int, default=1)
    r.add_argument('--only', nargs='*')
    e = sub.add_parser('evaluate'); e.add_argument('--run', required=True)
    a = p.parse_args()
    {'run': cmd_run, 'evaluate': cmd_evaluate}[a.cmd](a)
