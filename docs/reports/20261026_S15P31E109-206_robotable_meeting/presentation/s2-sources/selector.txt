"""프레임 선별: 조건 ID마다 판독할 시각과 S1 구간별 묶음을 정한다. 모델 호출 없음.

  python <이 폴더>/select_frames.py --run 20261027_v1 --cond all --videos dccab305e722
  python <이 폴더>/select_frames.py --run 20261027_v1 --cond all --runner 박재현
  python <이 폴더>/select_frames.py --check-fixtures      # fixtures/selections 예시 파일과 같은지 확인

출력: runs/<실행ID>/selections/<조건ID>/<video_id>.csv (t_s,source,segment_id,batch_id)
설계: research/decisions/20261023_S2_프레임선별_실험설계.md 부록 A5·A7.
"""
import argparse
import sys

from common import CFG, HERE, load_videos, parse_cond, read_csv, run_dir, s1_candidates, s1_segments, segment_of, write_csv

COLS = ['t_s', 'source', 'segment_id', 'batch_id']


def select(video, cid):
    """[(t, source, segment_id, batch_id)]. control은 read.py가 30초 창을 직접 만들므로 대상이 아니다."""
    spec = parse_cond(cid)
    if spec['kind'] == 'control':
        raise ValueError('control은 선별 파일을 만들지 않는다')
    n = video['n_seconds']
    if spec['kind'] == 'full_s1batch':
        src = {t: 'all' for t in range(n)}
    else:
        m, net = spec['margin'], spec['net']
        cands = sorted({int(c // 1) for c in s1_candidates(video['video_id'])})
        margin = {t for c in cands for t in range(c - m, c + m + 1) if 0 <= t <= n - 1}
        safety = set(range(0, n, net)) if net else set()
        # 마진에도 들면 margin, 0초가 마진도 안전망도 아니면 safety로 적는다(A5).
        src = {t: 'margin' if t in margin else 'safety' for t in sorted(margin | safety | {0})}
    edges = s1_segments(video)
    by_seg = {}
    for t in sorted(src):
        by_seg.setdefault(segment_of(edges, t), []).append(t)
    rows, batch_id = [], -1
    for seg in sorted(by_seg):
        ts = by_seg[seg]
        for i in range(0, len(ts), CFG['batch_max_frames']):
            batch_id += 1
            rows += [(t, src[t], seg, batch_id) for t in ts[i:i + CFG['batch_max_frames']]]
    return rows


def batch_conds():
    return [c for c in CFG['conditions'] if c != 'control']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', default=None)
    ap.add_argument('--cond', default='all', help='조건 ID 또는 all(control 제외 6개)')
    ap.add_argument('--videos', type=lambda s: s.split(','), default=None)
    ap.add_argument('--runner', default=None, help='inputs/videos.csv의 owner. --videos가 없을 때 쓴다')
    ap.add_argument('--check-fixtures', action='store_true')
    a = ap.parse_args()

    if a.check_fixtures:
        bad = 0
        for path in sorted((HERE / 'fixtures' / 'selections').glob('*/*.csv')):
            cid, vid = path.parent.name, path.stem
            want = [(int(r['t_s']), r['source'], int(r['segment_id']), int(r['batch_id'])) for r in read_csv(path)]
            got = select(load_videos(ids=[vid])[0], cid)
            same = want == got
            bad += not same
            print(f'{cid}/{vid}: {"같음" if same else "다름"} ({len(got)}장)')
        sys.exit(1 if bad else 0)

    if not a.videos and not a.runner:
        sys.exit('--videos 또는 --runner가 필요하다')
    conds = batch_conds() if a.cond == 'all' else [a.cond]
    out = run_dir(a.run) / 'selections'
    for v in load_videos(ids=a.videos, owner=None if a.videos else a.runner):
        for cid in conds:
            rows = select(v, cid)
            write_csv(out / cid / f'{v["video_id"]}.csv', COLS, rows)
            print(f'{v["video_id"]} {cid}: {len(rows)}장 · 묶음 {rows[-1][3] + 1}개')


if __name__ == '__main__':
    main()
