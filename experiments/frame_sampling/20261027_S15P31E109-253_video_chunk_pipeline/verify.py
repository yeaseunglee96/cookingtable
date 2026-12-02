"""거친→세밀 2단계 확인 (P5). 1차 구간 결과의 경계마다 앞뒤 half_s초를 2fps 짧은 클립으로 다시 보여 주고,
그 클립 안에서 상태가 정말 바뀌는지와 정확한 시각을 묻는다. 한 호출에 후보를 최대 per_call개 묶는다.

  python verify.py --src full16/eg_f05_c120+mh_flow --out eg_f05_c120+mh_flow+vf

거부된 경계는 지우고(이웃 구간 중 긴 쪽 라벨로 합침), 채택된 경계는 답한 시각(±half_s 안)으로 옮긴다.
토큰은 1차 판독 + 확인 호출의 합으로 기록한다.
"""
import argparse
import base64
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import CACHE, COLS, LOCK, R, ROOT, C, api_key, call, make_clip, sha  # noqa: E402
from unify import merge_same, pred_segments  # noqa: E402

HALF, FPS, PER_CALL = 4, 2, 12
VSCHEMA = dict(type='object', required=['candidates'], properties=dict(candidates=dict(type='array', items=dict(
    type='object', required=['k', 'change', 't'], properties=dict(k=dict(type='integer'), change=dict(type='boolean'), t=dict(type='number'))))))


def verify_video(key, src_dir, out_dir, video):
    vid, dur = video['video_id'], float(video['duration_s'])
    if (out_dir / f'{vid}.csv').exists():
        return f'{vid} 이미 있음'
    segs = merge_same(pred_segments(src_dir / f'{vid}.csv', 'segments'))
    segs[-1][1] = min(segs[-1][1], dur)
    cands = [(i, segs[i][0], segs[i - 1][2], segs[i][2]) for i in range(1, len(segs))]
    decisions, total = {}, 0
    for k0 in range(0, len(cands), PER_CALL):
        batch = cands[k0:k0 + PER_CALL]
        parts = [dict(text='Each numbered clip below comes from the same silent cooking video, at 2 frames per second, with the original time printed '
                           'as "t=...s" at the top left of every frame. A first, coarse pass proposed one change of cooking state inside each clip.')]
        shas = []
        for k, (i, t, before, after) in enumerate(batch):
            a, b = max(0.0, t - HALF), min(dur, t + HALF)
            clip = make_clip(ROOT / video['path'], CACHE / vid / f'vf_{a:.1f}_{b:.1f}_{FPS}fps_480.mp4', FPS, 480, a, b)
            raw = clip.read_bytes()
            shas.append(sha(raw))
            parts.append(dict(text=f'Clip {k}: {a:.1f}s to {b:.1f}s. Proposed change near t={t:.1f}s from "{before}" to "{after}".'))
            parts.append(dict(inlineData=dict(mimeType='video/mp4', data=base64.b64encode(raw).decode()), videoMetadata=dict(fps=FPS)))
        parts.append(dict(text='For every clip decide whether the cooking state really changes inside it: an ingredient/liquid/seasoning starts or stops '
                               'being added, food starts or stops being actively stirred/tossed versus left to cook untouched, food is transferred or '
                               'plated, or the stove is switched/adjusted. A hand pause of a second or two, camera shake or wording differences are NOT '
                               'changes. If it changes, give the time of the change to 0.5 s from the printed times; if not, set change=false and t to '
                               'the proposed time. Return JSON only: {"candidates":[{"k":integer,"change":boolean,"t":number}]}, one entry per clip.'))
        receipt = dict(video_id=vid, batch=k0 // PER_CALL, candidates=[[i, t, b_, a_] for i, t, b_, a_ in batch], clips_sha256=shas,
                       model=R['model'], thinking=R['thinking'], media_resolution=R['media_resolution'], attempts=[])
        obj = call(key, parts, receipt, VSCHEMA)
        for x in receipt['attempts']:
            u = x.get('usage') or {}
            total += u.get('promptTokenCount', 0) + (u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0)
        for c in (obj or {}).get('candidates', []):
            if 0 <= c.get('k', -1) < len(batch):
                decisions[batch[c['k']][0]] = (bool(c['change']), float(c['t']))
        with LOCK:
            out_dir.mkdir(parents=True, exist_ok=True)
            with open(out_dir / f'{vid}.receipts.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(receipt, ensure_ascii=False) + '\n')
    # 적용: 시각 이동 먼저, 그다음 거부된 경계 제거(답이 없으면 그대로 둔다)
    new = [list(s) for s in segs]
    for i in range(1, len(new)):
        ch, t = decisions.get(i, (True, new[i][0]))
        if ch and abs(t - new[i][0]) <= HALF and new[i - 1][0] < t < new[i][1]:
            new[i - 1][1] = new[i][0] = t
    drop = {i for i, (ch, _) in decisions.items() if not ch}
    out = []
    for i, s in enumerate(new):
        if i in drop and out:
            prev = out[-1]
            if s[1] - s[0] > prev[1] - prev[0]:
                prev[2] = s[2]
            prev[1] = s[1]
        else:
            out.append(s)
    out = merge_same(out)
    base_tok = sum(int(float(r.get('prompt_tokens') or 0)) + int(float(r.get('output_tokens') or 0)) for r in C.read_csv(src_dir / f'{vid}.csv'))
    rows = [dict(video_id=vid, window_id=0, start_s=round(s, 3), end_s=round(e, 3), label=l, status='ok', prompt_version='verify')
            for s, e, l in out]
    rows[0].update(prompt_tokens=base_tok + total, output_tokens=0)
    C.write_csv(out_dir / f'{vid}.csv', COLS, [[r.get(c, '') for c in COLS] for r in rows])
    return f'{vid}: 후보 {len(cands)}, 거부 {len(drop)}, 확인 토큰 {total}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--videos')
    a = ap.parse_args()
    run, cond = a.src.split('/')
    src_dir, out_dir = HERE / 'reads' / run / cond, HERE / 'reads' / run / a.out
    key = api_key()
    vids = C.load_videos(ids=a.videos.split(',') if a.videos else None)
    with ThreadPoolExecutor(R['workers']) as ex:
        for m in ex.map(lambda v: verify_video(key, src_dir, out_dir, v), vids):
            print(m, flush=True)


if __name__ == '__main__':
    main()
