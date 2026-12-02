"""채점: 판독 기록에서 경계를 만들고 영상별 지표를 낸 뒤, 16편을 합산한다. 모델 호출 없음.

  영상별:  python <이 폴더>/evaluate.py per-video --run 20261027_v1 --videos dccab305e722
  합산:    python <이 폴더>/evaluate.py summary --run 20261027_v1
  검증:    python <이 폴더>/evaluate.py verify --videos dccab305e722      # A7 검증 1·2 (오라클·자기 일치·예시 파일)

  --reader oracle 을 주면 실제 판독 대신 정답 라벨로 판독한 것처럼 계산한다(코드 검증용).

입력: reads/<실행ID>/<조건ID>/<video_id>.csv (묶음 모드), reads/<실행ID>/control/<video_id>.csv (대조군),
      재현성 점검은 reads/<실행ID>/repeat/<조건ID>/<video_id>.csv.
출력: runs/<실행ID>/boundaries/<판독>/<조건ID>/<video_id>.csv, runs/<실행ID>/metrics/per_video/<video_id>.csv,
      runs/<실행ID>/metrics/summary.csv
설계: research/decisions/20261023_S2_프레임선별_실험설계.md 부록 A5·A7 (S15P31E109-197 개정판).
"""
import argparse
import bisect
import json
import math
import random
import re
import sys

import numpy as np

from common import (CFG, HERE, boundaries, conditions, control_boundaries, gt_boundaries, gt_segments, label_norm,
                    load_videos, match, prf, read_csv, run_dir, s1_segments, write_csv)

PER_VIDEO_COLS = ['reader', 'cond', 'frames', 'calls', 'failed', 'minutes', 'frames_per_min', 'tokens', 'cost_ratio',
                  'tp_1', 'fp_1', 'fn_1', 'tp_2', 'fp_2', 'fn_2', 'tp_5', 'fp_5', 'fn_5', 'f1_1', 'f1_2', 'f1_5',
                  'mae_5', 'signed_5', 'short_tp', 'short_n', 'label_cos', 'label_cos_floor', 'label_gain',
                  'verb_acc', 'verb_unknown', 'seam_pred', 'seam_fp', 'seconds']
# seconds: 초 단위 라벨 지표를 16편으로 합칠 때 쓰는 가중치(설계 A5 열에 더함)
TOL = CFG['main_tolerance']


def fmt(x, nd=4):
    return '' if x is None else round(x, nd)


# ---- 판독 기록 -----------------------------------------------------------------------------------
def tokens_of(rows):
    """호출 단위 토큰 합. 토큰은 같은 call_id의 첫 행에만 적혀 있다. 기록이 하나도 없으면 None(미측정)."""
    total, seen = 0, False
    for r in rows:
        for k in ('prompt_tokens', 'output_tokens'):
            if r.get(k) not in (None, ''):
                total += int(float(r[k]))
                seen = True
    return total if seen else None


def control_frames(video, window_ids=None):
    """대조군이 보낸 프레임 수: 30초 창마다 앞뒤 2초를 더한 1fps 프레임. window_ids를 주면 그 창만 센다."""
    core, ctx, dur = CFG['control_window']['core_s'], CFG['control_window']['context_s'], video['duration_s']
    total = 0
    for i in range(math.ceil(dur / core)):
        if window_ids is not None and i not in window_ids:
            continue
        s, e = i * core, min(i * core + core, dur)
        total += len(range(max(0, math.floor(s) - ctx), min(math.ceil(dur), math.ceil(e) + ctx)))
    return total


def oracle_label(segs, t):
    for s, e, lab in segs:
        if s <= t < e:
            return lab
    return segs[-1][2]


def load_reads(video, cond, reader, run, repeat=False):
    """판독 기록 → dict(kind, rows). 오라클은 정답 라벨로 같은 모양의 행을 만든다. 기록이 없으면 None."""
    vid = video['video_id']
    if reader == 'oracle':
        segs = gt_segments(video)
        if cond == 'control':
            rows = [dict(window_id=0, start_s=s, end_s=e, label=lab, status='ok') for s, e, lab in segs]
        else:
            from select_frames import select
            rows = [dict(batch_id=b, t_s=t, label=oracle_label(segs, t), status='ok') for t, _, _, b in select(video, cond)]
        return dict(kind=cond, rows=rows)
    sub = ('repeat/' if repeat else '') + cond
    path = HERE / 'reads' / run / sub / f'{vid}.csv'
    if not path.is_file():
        return None
    return dict(kind=cond, rows=read_csv(path))


# ---- 동사 ----------------------------------------------------------------------------------------
VERBS = json.loads((HERE / CFG['label_metrics']['verbs_file']).read_text(encoding='utf-8'))['forms']


def verb_of_word(w):
    w = re.sub(r"[^\w-]", '', w.lower())
    return VERBS.get(w, 'unknown') if w in VERBS else 'unknown'


def verbs(label):
    """라벨 → 동사 원형 목록. 쉼표나 and 뒤에 동사로 시작하는 조각이 있으면 그 동사도 모은다(A7).
    첫 조각이 사전에 없는 단어로 시작하면 ['unknown']. 사전에서 동사가 아니라고 한 단어(empty)면 []."""
    parts = [p for p in re.split(r',\s*|\s+and\s+', (label or '').strip()) if p.strip()]
    out = []
    for i, p in enumerate(parts):
        v = verb_of_word(p.split()[0])
        if i == 0 and v == 'unknown':
            return ['unknown']
        if v not in ('unknown', None):
            out.append(v)
    return out


# ---- 임베딩 --------------------------------------------------------------------------------------
_MODEL, _EMB = None, {}


def embed(labels):
    global _MODEL
    new = sorted({l for l in labels if l not in _EMB})
    if new:
        if _MODEL is None:
            from sentence_transformers import SentenceTransformer
            _MODEL = SentenceTransformer(CFG['label_metrics']['embed_model'], device='cpu')
        for l, e in zip(new, _MODEL.encode(new, normalize_embeddings=True)):
            _EMB[l] = e
    return np.array([_EMB[l] for l in labels])


def label_scores(pred, gt):
    """초별 라벨 목록 두 개 → (평균 cos, 바닥값). 바닥값은 예측 순서를 k초 밀어(끝은 앞으로 돌림) 계산한 평균(A7)."""
    pu, gu = sorted(set(pred)), sorted(set(gt))
    C = embed(pu) @ embed(gu).T
    pi = np.array([pu.index(x) for x in pred])
    gi = np.array([gu.index(x) for x in gt])
    cos = float(C[pi, gi].mean())
    lo, n = CFG['label_metrics']['floor_min_shift_s'], len(pred)
    shifts = range(lo, n - lo + 1)
    floor = float(np.mean([C[np.roll(pi, k), gi].mean() for k in shifts])) if len(shifts) else None
    return cos, floor


# ---- 한 영상 · 한 조건 ---------------------------------------------------------------------------
def per_second_batch(rows, n):
    pts = sorted((int(float(r['t_s'])), r) for r in rows if r.get('status') == 'ok')
    ts = [t for t, _ in pts]
    out = []
    for t in range(n):
        i = bisect.bisect_left(ts, t)
        cand = [j for j in (i - 1, i) if 0 <= j < len(ts)]
        j = min(cand, key=lambda j: (abs(ts[j] - t), ts[j]))  # 같으면 앞 판독
        out.append(pts[j][1]['label'])
    return out


def per_second_control(merged_raw, n):
    out = []
    for t in range(n):
        hit = [lab for s, e, lab in merged_raw if s <= t < e]
        out.append(hit[0] if hit else min(merged_raw, key=lambda x: min(abs(x[0] - t), abs(x[1] - t)))[2])
    return out


def evaluate_cond(video, cond, data, reader):
    vid, n = video['video_id'], video['n_seconds']
    rows = data['rows']
    gt = gt_boundaries(vid)
    segs = gt_segments(video)
    if cond == 'control':
        pred, merged = control_boundaries(rows)
        bnd = [(t, t, t) for t in pred]
        raw = {}  # label_norm → 처음 나온 원문 라벨 (동사 판정용)
        for r in rows:
            raw.setdefault(r.get('label_norm') or label_norm(r['label']), r['label'])
        merged_raw = [(s, e, raw[lab]) for s, e, lab in merged]
        sec_pred = per_second_control(merged_raw, n) if merged_raw else None
        frames = control_frames(video, {int(r['window_id']) for r in rows}) if reader != 'oracle' else control_frames(video)
        calls = len({r['window_id'] for r in rows})
        failed = len({r['window_id'] for r in rows if r.get('status') != 'ok'})
        seams = [k * CFG['control_window']['core_s'] for k in range(1, math.ceil(n / CFG['control_window']['core_s']))]
    else:
        reads = {int(float(r['t_s'])): (r.get('label_norm') or label_norm(r['label'])) if r.get('status') == 'ok' else None
                 for r in rows}
        b = boundaries(reads)
        pred = [m for m, _, _ in b]
        bnd = b
        sec_pred = per_second_batch(rows, n) if any(r.get('status') == 'ok' for r in rows) else None
        frames = len(rows)
        calls = len({r['batch_id'] for r in rows})
        failed = sum(1 for r in rows if r.get('status') != 'ok')
        seams = s1_segments(video)[1:-1]
    tok = tokens_of(rows) if reader != 'oracle' else None
    row = dict(reader=reader, cond=cond, frames=frames, calls=calls, failed=failed,
               minutes=round(video['duration_s'] / 60, 4), frames_per_min=round(frames / (video['duration_s'] / 60), 3),
               tokens='' if tok is None else tok, seconds=n)
    pairs5 = []
    for tol in CFG['tolerances']:
        pairs = match(pred, gt, tol)
        tp = len(pairs)
        row[f'tp_{tol}'], row[f'fp_{tol}'], row[f'fn_{tol}'] = tp, len(pred) - tp, len(gt) - tp
        row[f'f1_{tol}'] = fmt(prf(tp, len(pred) - tp, len(gt) - tp)[2])
        if tol == TOL:
            pairs5 = pairs
            row['mae_5'] = fmt(sum(abs(p - g) for p, g in pairs) / tp, 3) if tp else ''
            row['signed_5'] = fmt(sum(p - g for p, g in pairs) / tp, 3) if tp else ''
    # 짧은 구간 재현율: 4초 미만 정답 구간(첫 구간 제외)의 시작 경계가 ±5초 짝을 얻었나
    hit_ref = {g for _, g in pairs5}
    short = [s for s, e, _ in segs[1:] if e - s < CFG['short_segment_s']]
    row['short_n'] = len(short)
    row['short_tp'] = sum(1 for s in short if any(abs(s - h) < 1e-6 for h in hit_ref))
    # 이음새 가짜 경계: 묶음이 나뉘는 자리 ±1초 안의 예측 경계와 그중 짝이 없는 것
    hit_pred = {p for p, _ in pairs5}
    near = [p for p in pred if any(abs(p - s) <= CFG['seam_window_s'] for s in seams)]
    row['seam_pred'], row['seam_fp'] = len(near), sum(1 for p in near if p not in hit_pred)
    # 라벨 지표
    if sec_pred:
        sec_gt = [oracle_label(segs, t) for t in range(n)]
        cos, floor = label_scores([label_norm(x) for x in sec_pred], [label_norm(x) for x in sec_gt])
        row['label_cos'], row['label_cos_floor'] = fmt(cos), fmt(floor)
        row['label_gain'] = fmt((cos - floor) / (1 - floor)) if floor is not None and floor < 1 else ''
        pv = [verbs(x) for x in sec_pred]
        gv = [set(verbs(x)) for x in sec_gt]
        row['verb_acc'] = fmt(sum(1 for p, g in zip(pv, gv) if p and p[0] != 'unknown' and p[0] in g) / n)
        row['verb_unknown'] = fmt(sum(1 for p in pv if p == ['unknown']) / n)
    return row, bnd


def per_video(args):
    rdir = run_dir(args.run)
    run = args.run or CFG['run_id']
    for v in load_videos(ids=args.videos, owner=None if args.videos else args.runner):
        vid = v['video_id']
        rows = []
        for cond in conditions():
            for repeat in (False, True):
                if repeat and args.reader == 'oracle':
                    continue
                data = load_reads(v, cond, args.reader, run, repeat=repeat)
                if data is None:
                    continue
                row, bnd = evaluate_cond(v, cond, data, args.reader)
                if repeat:
                    row['cond'] = f'{cond}@repeat'
                write_csv(rdir / 'boundaries' / args.reader / row['cond'] / f'{vid}.csv', ['t_s', 'left_s', 'right_s'],
                          [[round(m, 3), a, b] for m, a, b in bnd])
                rows.append(row)
        ctrl = next((r for r in rows if r['cond'] == 'control' and r['tokens'] != ''), None)
        for r in rows:
            r['cost_ratio'] = fmt(r['tokens'] / ctrl['tokens']) if ctrl and r['tokens'] != '' else ''
        path = rdir / 'metrics' / 'per_video' / f'{vid}.csv'
        old = [r for r in read_csv(path) if r['reader'] != args.reader] if path.is_file() else []
        write_csv(path, PER_VIDEO_COLS, [[r.get(c, '') for c in PER_VIDEO_COLS] for r in old + rows])
        print(f'{vid} {args.reader}: ' + ', '.join(f'{r["cond"]} F1±5={r["f1_5"]}' for r in rows) if rows else
              f'{vid} {args.reader}: 판독 기록 없음')


# ---- 합산 ----------------------------------------------------------------------------------------
def num(r, k):
    return float(r[k]) if r.get(k) not in ('', None) else None


def pooled(rows):
    s = {k: sum(int(r[k]) for r in rows) for k in ('frames', 'calls', 'failed', 'tp_1', 'fp_1', 'fn_1', 'tp_2', 'fp_2',
                                                   'fn_2', 'tp_5', 'fp_5', 'fn_5', 'short_tp', 'short_n', 'seam_pred', 'seam_fp')}
    minutes = sum(float(r['minutes']) for r in rows)
    p5, r5, f5 = prf(s['tp_5'], s['fp_5'], s['fn_5'])
    out = dict(videos=len(rows), frames=s['frames'], frames_per_min=round(s['frames'] / minutes, 3), calls=s['calls'],
               failed=s['failed'], precision_5=round(p5, 4), recall_5=round(r5, 4))
    for tol in CFG['tolerances']:
        out[f'f1_{tol}'] = round(prf(s[f'tp_{tol}'], s[f'fp_{tol}'], s[f'fn_{tol}'])[2], 4)
    mae = [(num(r, 'mae_5'), int(r['tp_5'])) for r in rows if num(r, 'mae_5') is not None]
    out['mae_5'] = round(sum(m * t for m, t in mae) / sum(t for _, t in mae), 3) if mae else ''
    out['short_recall'] = round(s['short_tp'] / s['short_n'], 4) if s['short_n'] else ''
    out['seam_fp_rate'] = round(s['seam_fp'] / s['seam_pred'], 4) if s['seam_pred'] else ''
    toks = [int(float(r['tokens'])) for r in rows if r.get('tokens') not in ('', None)]
    out['tokens'] = sum(toks) if len(toks) == len(rows) else ''
    for k in ('label_cos', 'label_cos_floor', 'verb_acc', 'verb_unknown'):
        w = [(num(r, k), int(r['seconds'])) for r in rows if num(r, k) is not None]
        out[k] = round(sum(x * n for x, n in w) / sum(n for _, n in w), 4) if len(w) == len(rows) else ''
    if out['label_cos'] != '' and out['label_cos_floor'] != '' and out['label_cos_floor'] < 1:
        out['label_gain'] = round((out['label_cos'] - out['label_cos_floor']) / (1 - out['label_cos_floor']), 4)
    return out


def f1_of(rows):
    return prf(sum(int(r['tp_5']) for r in rows), sum(int(r['fp_5']) for r in rows), sum(int(r['fn_5']) for r in rows))[2]


def paired_delta(a, b, rng):
    """영상별로 짝지은 합산 F1±5 차이(a − b)와 영상 단위 부트스트랩 95% 신뢰구간(A7)."""
    vids = sorted(set(a) & set(b))
    if not vids:
        return '', '', ''
    d = f1_of([a[v] for v in vids]) - f1_of([b[v] for v in vids])
    if len(vids) < 2:
        return round(d, 4), '', ''
    vals = []
    for _ in range(CFG['bootstrap']['reps']):
        pick = [rng.choice(vids) for _ in vids]
        vals.append(f1_of([a[v] for v in pick]) - f1_of([b[v] for v in pick]))
    vals.sort()
    return round(d, 4), round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)


def summary(args):
    rdir = run_dir(args.run)
    by = {}
    for path in sorted((rdir / 'metrics' / 'per_video').glob('*.csv')):
        for r in read_csv(path):
            if r['reader'] == args.reader:
                by.setdefault(r['cond'], {})[path.stem] = r
    rng = random.Random(CFG['bootstrap']['seed'])
    cols = ['reader', 'cond', 'videos', 'frames', 'frames_per_min', 'calls', 'failed', 'tokens', 'token_ratio_vs_control',
            'f1_1', 'f1_2', 'f1_5', 'precision_5', 'recall_5', 'mae_5', 'short_recall', 'seam_fp_rate',
            'label_cos', 'label_cos_floor', 'label_gain', 'verb_acc', 'verb_unknown',
            'df1_vs_full', 'df1_vs_full_ci_low', 'df1_vs_full_ci_high',
            'df1_vs_control', 'df1_vs_control_ci_low', 'df1_vs_control_ci_high']
    up, ctrl = by.get(CFG['upper_condition'], {}), by.get('control', {})
    out = []
    for cond in conditions() + sorted(c for c in by if '@' in c):
        if cond not in by:
            continue
        agg = pooled(list(by[cond].values()))
        c_tok = pooled([ctrl[v] for v in by[cond] if v in ctrl])['tokens'] if all(v in ctrl for v in by[cond]) else ''
        agg['token_ratio_vs_control'] = round(agg['tokens'] / c_tok, 4) if agg['tokens'] != '' and c_tok else ''
        if '@' not in cond:
            if cond != CFG['upper_condition']:
                agg['df1_vs_full'], agg['df1_vs_full_ci_low'], agg['df1_vs_full_ci_high'] = paired_delta(by[cond], up, rng)
            if cond != 'control':
                agg['df1_vs_control'], agg['df1_vs_control_ci_low'], agg['df1_vs_control_ci_high'] = paired_delta(by[cond], ctrl, rng)
        out.append(dict(reader=args.reader, cond=cond, **agg))
    path = rdir / 'metrics' / ('summary.csv' if args.reader == 'gemini' else f'summary_{args.reader}.csv')
    write_csv(path, cols, [[o.get(c, '') for c in cols] for o in out])
    print(f'{path} · {len(out)} 조건')


# ---- 검증 ----------------------------------------------------------------------------------------
def verify(args):
    """A7 검증 1·2: 오라클 full_s1batch가 설명되는 경계만 놓치는지, 정답을 넣으면 라벨 지표가 1.0인지,
    select_frames가 예시 파일과 같은지."""
    import subprocess
    ok = True
    for v in load_videos(ids=args.videos):
        vid = v['video_id']
        gt = gt_boundaries(vid)
        segs = gt_segments(v)
        # 검증 1: 오라클 full_s1batch
        row, bnd = evaluate_cond(v, CFG['upper_condition'], load_reads(v, CFG['upper_condition'], 'oracle', None), 'oracle')
        hit = {g for _, g in match([m for m, _, _ in bnd], gt, TOL)}
        for g in gt:
            if g in hit:
                continue
            before = [s for s in segs if s[1] <= g + 1e-9][-1:]
            after = [s for s in segs if s[0] >= g - 1e-9][:1]
            same = before and after and label_norm(before[0][2]) == label_norm(after[0][2])
            close = any(0 < abs(g - h) < 1 for h in gt)
            reason = '같은 라벨 이웃' if same else '1초 안 이중 경계' if close else '설명 안 됨'
            ok &= reason != '설명 안 됨'
            print(f'  {vid} 놓친 정답 {g}: {reason}')
        print(f'검증 1 {vid} 오라클 {CFG["upper_condition"]}: F1±5 {row["f1_5"]} · 정답 {len(gt)} · 맞힘 {len(hit)}')
        # 검증 2: 정답 라벨을 예측으로 넣으면 라벨 유사도·동사 일치율이 1.0
        sec_gt = [oracle_label(segs, t) for t in range(v['n_seconds'])]
        cos, _ = label_scores([label_norm(x) for x in sec_gt], [label_norm(x) for x in sec_gt])
        has_verb = [x for x in sec_gt if verbs(x) and verbs(x) != ['unknown']]
        vacc = sum(1 for x in has_verb if verbs(x)[0] in set(verbs(x))) / len(has_verb) if has_verb else 0
        unknown = sorted({x for x in sec_gt if verbs(x) == ['unknown']})
        self_ok = abs(cos - 1) < 1e-4 and abs(vacc - 1) < 1e-9
        ok &= self_ok
        print(f'검증 2 {vid} 자기 일치: label_cos {cos:.4f} · verb_acc {vacc:.4f} (동사 없는 정답 초 '
              f'{len(sec_gt) - len(has_verb)}초{", 사전 밖 " + str(unknown) if unknown else ""}) → {"통과" if self_ok else "실패"}')
    r = subprocess.run([sys.executable, str(HERE / 'select_frames.py'), '--check-fixtures'], capture_output=True, text=True,
                       encoding='utf-8')
    print('검증 2 예시 선별 파일:', '같음' if r.returncode == 0 else '다름\n' + r.stdout)
    ok &= r.returncode == 0
    print('검증 1·2', '통과' if ok else '실패')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['per-video', 'summary', 'verify'])
    ap.add_argument('--reader', choices=['gemini', 'oracle'], default='gemini')
    ap.add_argument('--run', default=None)
    ap.add_argument('--videos', type=lambda s: s.split(','), default=None)
    ap.add_argument('--runner', default=None, help='inputs/videos.csv의 owner. --videos가 없을 때 쓴다')
    a = ap.parse_args()
    {'per-video': per_video, 'summary': summary, 'verify': verify}[a.cmd](a)
