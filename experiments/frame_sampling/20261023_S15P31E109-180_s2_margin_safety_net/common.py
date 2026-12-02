"""공통 코드: 입력 만들기, S1 구간, 조건 ID, 오라클 판독, S4 경계, 일대일 매칭, 지표.

설계: research/decisions/20261023_S2_프레임선별_실험설계.md 부록 A5·A7 (S15P31E109-197 개정판).
1차 설계(-180)의 조합 ID 함수(combos, parse_combo)는 시험 실행 재현용으로 남겨 둔다.
입력 만들기:  python <이 폴더>/common.py build-inputs
"""
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
INPUTS = HERE / 'inputs'


# ---- 공용 도구 -----------------------------------------------------------------------------------
def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def label_norm(text):
    """소문자, 앞뒤 공백·문장부호 제거, 맨 앞 관사 제거, 연속 공백 합치기."""
    if text is None:
        return ''
    s = str(text).lower().strip()
    s = re.sub(r'[^\w\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(a|an|the) ', '', s)
    return s


def run_dir(run_id=None):
    return HERE / 'runs' / (run_id or CFG['run_id'])


# ---- 입력 ---------------------------------------------------------------------------------------
def build_inputs():
    manifest = read_csv(ROOT / 'Dataset/manifest.csv')
    owner_of = {v: name for name, vids in CFG['owners'].items() for v in vids}
    preds = json.loads((ROOT / CFG['s1_candidates']['file']).read_text(encoding='utf-8'))
    cands = {p['video_id']: p['times'] for p in preds
             if p['method'] == CFG['s1_candidates']['method'] and p['rate'] == CFG['s1_candidates']['rate']}
    videos, gt_rows, s1_rows = [], [], []
    for r in manifest:
        vid = r['video_id'].replace('sha256-', '')
        dur = float(r['duration_s'])
        videos.append([vid, r['oid'], r['path'], dur, r['source_group'], r['annotator'],
                       r['annotation_sha256'], owner_of.get(vid, '')])
        segs = read_csv(ROOT / r['annotation_path'])
        seen = set()
        for prev, cur in zip(segs, segs[1:]):
            t = round(float(cur['start_s']), 3)
            if t in seen or t <= 0:
                continue
            seen.add(t)
            gt_rows.append([vid, t, prev['label'], cur['label']])
        if vid not in cands:
            sys.exit(f'S1 후보 없음: {vid}')
        for t in sorted(set(cands[vid])):
            if 0 <= t < dur:
                s1_rows.append([vid, t])
    write_csv(INPUTS / 'videos.csv', ['video_id', 'oid', 'path', 'duration_s', 'source_group', 'annotator',
                                      'label_sha256', 'owner'], videos)
    write_csv(INPUTS / 'gt_boundaries.csv', ['video_id', 't_s', 'label_before', 'label_after'], gt_rows)
    write_csv(INPUTS / 's1_candidates.csv', ['video_id', 't_s'], s1_rows)
    print(f'videos {len(videos)} · gt boundaries {len(gt_rows)} · s1 candidates {len(s1_rows)}')


def load_videos(ids=None, owner=None):
    vids = read_csv(INPUTS / 'videos.csv')
    for v in vids:
        v['duration_s'] = float(v['duration_s'])
        v['n_seconds'] = int(math.floor(v['duration_s']))
    if ids:
        vids = [v for v in vids if v['video_id'] in ids]
    elif owner:
        vids = [v for v in vids if v['owner'] == owner]
    return vids


def gt_boundaries(video_id):
    return [float(r['t_s']) for r in read_csv(INPUTS / 'gt_boundaries.csv') if r['video_id'] == video_id]


def gt_segments(video):
    """정답 구간 [(start, end, label)]. 구간은 [start, end)."""
    path = next(r['annotation_path'] for r in read_csv(ROOT / 'Dataset/manifest.csv')
                if r['video_id'].endswith(video['video_id']))
    return [(float(s['start_s']), float(s['end_s']), s['label']) for s in read_csv(ROOT / path)]


def s1_candidates(video_id):
    return [float(r['t_s']) for r in read_csv(INPUTS / 's1_candidates.csv') if r['video_id'] == video_id]


def s1_segments(video):
    """S1 구간 경계 [0, c_1, ..., c_k, T]. 후보를 정수 초로 내림하고 0 < c < T만 남긴다(A7)."""
    n = video['n_seconds']
    cuts = sorted({math.floor(c) for c in s1_candidates(video['video_id']) if 0 < math.floor(c) < n})
    return [0] + cuts + [n]


def segment_of(edges, t):
    """t가 속한 S1 구간 번호(segment_id)."""
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        if a <= t < b:
            return i
    raise ValueError(f'S1 구간 밖의 시각: {t}')


# ---- 조건 ID (S15P31E109-197 개정판) ------------------------------------------------------------
def conditions():
    return list(CFG['conditions'])


def parse_cond(cid):
    """control · full_s1batch · m<마진>_n<안전망|none>_b0."""
    if cid in ('control', 'full_s1batch'):
        return dict(kind=cid)
    m, n, b = cid.split('_')
    if b != 'b0':
        raise ValueError(f'이번 실험에는 이분 탐색 조건이 없다: {cid}')
    return dict(kind='select', margin=int(m[1:]), net=None if n == 'nnone' else int(n[1:]))


# ---- 조합 ID (1차 설계 -180, 시험 실행 재현용) -------------------------------------------------
def combos():
    legacy = CFG['legacy_180']
    out = []
    for m in legacy['grid']['margins']:
        for n in legacy['grid']['safety_nets']:
            for b in legacy['grid']['bisect']:
                out.append(f'm{m}_n{"none" if n is None else n}_b{b}')
    out += [f'base_n{n}' for n in legacy['baselines']] + ['full_1fps']
    return out


def parse_combo(cid):
    if cid == 'full_1fps':
        return dict(kind='full')
    if cid.startswith('base_n'):
        return dict(kind='base', net=int(cid[6:]), margin=None, bisect=0)
    m, n, b = cid.split('_')
    return dict(kind='grid', margin=int(m[1:]), net=None if n == 'nnone' else int(n[1:]), bisect=int(b[1:]))


# ---- 판독 함수 ----------------------------------------------------------------------------------
def oracle_reader(video):
    segs = gt_segments(video)

    def read(t):
        for s, e, lab in segs:
            if s <= t < e:
                return label_norm(lab)
        return label_norm(segs[-1][2]) if segs and t >= segs[-1][0] else None
    return read


# ---- S4 경계 -------------------------------------------------------------------------------------
def boundaries(reads):
    """reads: {t: label_norm 또는 None(실패)}. 이웃한 성공 판독의 라벨이 다르면 가운데에 경계."""
    pts = sorted((t, lab) for t, lab in reads.items() if lab)
    out = []
    for (a, la), (b, lb) in zip(pts, pts[1:]):
        if la != lb:
            out.append(((a + b) / 2, a, b))
    return out


# ---- 채점 ---------------------------------------------------------------------------------------
def match(pred, ref, tol):
    """일대일 매칭. 허용 오차 안의 (예측, 정답) 쌍을 거리가 가까운 순서로 짝짓는다. 반환: [(예측, 정답)].

    -94 run.py의 match는 정답을 시간순으로 돌며 짝을 지어, 짝이 없어야 할 정답이 이웃 예측을 먼저 가져가는
    경우가 있었다(시험 실행 dccab305e722의 20초·25초). 그래서 전체 쌍을 거리순으로 짝짓는다.
    """
    cand = sorted((abs(p - r), i, j) for i, p in enumerate(pred) for j, r in enumerate(ref) if abs(p - r) <= tol)
    up, ur, pairs = set(), set(), []
    for _, i, j in cand:
        if i not in up and j not in ur:
            up.add(i)
            ur.add(j)
            pairs.append((pred[i], ref[j]))
    return pairs


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def control_boundaries(rows):
    """대조군 구간 행 → 경계. 창을 시간순으로 잇고, 이음새에서 앞뒤 구간 라벨이 같으면 합친다(A7).

    rows: reads/<실행ID>/control/<video_id>.csv의 행. status가 ok인 구간만 쓴다.
    반환: (경계 시각 목록, 합친 구간 [(start, end, label_norm)]).
    """
    segs = sorted((float(r['start_s']), float(r['end_s']), r.get('label_norm') or label_norm(r['label']))
                  for r in rows if r.get('status') == 'ok')
    merged = []
    for s, e, lab in segs:
        if merged and merged[-1][2] == lab and abs(merged[-1][1] - s) < 1e-6:
            merged[-1] = (merged[-1][0], e, lab)
        else:
            merged.append((s, e, lab))
    return [s for s, _, _ in merged[1:]], merged


def segments_from(bounds, duration):
    edges = [0.0] + sorted(bounds) + [duration]
    return [(a, b) for a, b in zip(edges, edges[1:]) if b > a]


def segment_counts(pred_bounds, gt_bounds, duration, thr):
    ps, gs = segments_from(pred_bounds, duration), segments_from(gt_bounds, duration)
    cand = []
    for i, (a, b) in enumerate(ps):
        for j, (c, d) in enumerate(gs):
            inter = max(0.0, min(b, d) - max(a, c))
            if inter <= 0:
                continue
            iou = inter / (max(b, d) - min(a, c))
            if iou >= thr:
                cand.append((iou, i, j))
    cand.sort(reverse=True)
    up, ug = set(), set()
    for iou, i, j in cand:
        if i not in up and j not in ug:
            up.add(i)
            ug.add(j)
    tp = len(up)
    return tp, len(ps) - tp, len(gs) - tp


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'build-inputs':
        build_inputs()
    else:
        print(__doc__)
