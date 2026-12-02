"""저해상도 영상 조각 판독 파이프라인 (S2 영상 조각 + S3 구간 판독). 정지 이미지 대신 시각을 새긴 짧은 동영상을 보낸다.

  판독:  python run.py read  --run <실행ID> --cond <조건ID> --videos a,b,c
  채점:  python run.py score --run <실행ID>

조건은 config.yaml의 conditions에 정의한다. 판독 모델·설정은 팀 기준(gemini-3.8-flash, thinking medium, temperature 0)을 따른다.
정답은 판독에 쓰지 않는다. 채점은 S15P31E109-180 폴더의 evaluate.py 함수를 그대로 써서 대조군(팀 방식)과 같은 기준으로 계산한다.
API 키는 환경 변수 또는 비공개 .env에서 읽고 출력·저장하지 않는다.
"""
import argparse
import base64
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
E180 = ROOT / 'experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net'
sys.path.insert(0, str(E180))
sys.path.insert(0, str(ROOT / 'tools' / 'labeling_desktop'))
import common as C  # noqa: E402  (S15P31E109-180 공통 코드: 영상 목록, 정답, 매칭)
from policy import PROMPT_POLICY, POLICY_VERSION  # noqa: E402

CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
R = CFG['reader']
CACHE = ROOT / 'tmp' / 'video_chunk_pipeline'
LOCK = threading.Lock()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def api_key():
    if os.environ.get('GEMINI_API_KEY'):
        return os.environ['GEMINI_API_KEY']
    for p in (ROOT / '.env', Path(os.environ.get('LOCALAPPDATA', '')) / 'RobotableLabeling' / '.env'):
        if p.is_file():
            for line in p.read_text(encoding='utf-8').splitlines():
                k, _, v = line.partition('=')
                if k.strip() == 'GEMINI_API_KEY' and v.strip():
                    return v.strip().strip('"').strip("'")
    sys.exit('GEMINI_API_KEY 없음')


# ---- S2: 시각을 새긴 저해상도 영상 조각 ----------------------------------------------------------
def make_clip(src, out, fps, long_side, start_s, end_s, times=None):
    """원본 [start_s, end_s)에서 fps로 프레임을 뽑아 긴 변 long_side로 줄이고, 위쪽 검은 띠에 원본 시각을 새긴 H.264 mp4.
    times를 주면 그 시각들만 차례로 담는다(간격이 고르지 않으므로 시각은 각인으로만 읽는다)."""
    import cv2
    import imageio_ffmpeg
    if out.exists():
        return out
    if times is None:
        times = [start_s + k / fps for k in range(int(math.ceil((end_s - start_s) * fps - 1e-6)))]
    out.parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(src))
    native = cap.get(cv2.CAP_PROP_FPS)
    w0, h0 = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    s = long_side / max(w0, h0)
    w, h = int(round(w0 * s / 2) * 2), int(round(h0 * s / 2) * 2)
    tmp = out.with_suffix('.part.mp4')
    proc = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
                             '-s', f'{w}x{h}', '-r', str(fps), '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'veryfast',
                             '-crf', str(CFG['video']['crf']), '-pix_fmt', 'yuv420p', str(tmp)], stdin=subprocess.PIPE)
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        if not ok:
            break
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        label = f't={t:.1f}s'
        cv2.rectangle(img, (0, 0), (8 + 11 * len(label), 22), (0, 0, 0), -1)
        cv2.putText(img, label, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()
    cap.release()
    tmp.replace(out)
    return out


def stamped_frames(src, times, long_side):
    """[(t, BGR 이미지)] — 긴 변 long_side, 위쪽 검은 띠에 원본 시각."""
    import cv2
    cap = cv2.VideoCapture(str(src))
    w0, h0 = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    s = long_side / max(w0, h0)
    w, h = int(round(w0 * s)), int(round(h0 * s))
    out = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        if not ok:
            break
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        label = f't={t:.1f}s'
        cv2.rectangle(img, (0, 0), (8 + 11 * len(label), 22), (0, 0, 0), -1)
        cv2.putText(img, label, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        out.append((t, img))
    cap.release()
    return out


def grid_sheets(src, times, g):
    """프레임을 cols×rows 격자 시트(JPEG)로 묶는다. 읽는 순서는 왼쪽→오른쪽, 위→아래."""
    import cv2
    import numpy as np
    fr = stamped_frames(src, times, g['cell'])
    per = g['cols'] * g['rows']
    sheets = []
    for k in range(0, len(fr), per):
        chunk = fr[k:k + per]
        h, w = chunk[0][1].shape[:2]
        canvas = np.zeros((h * g['rows'], w * g['cols'], 3), dtype=np.uint8)
        for i, (_, img) in enumerate(chunk):
            r, c = divmod(i, g['cols'])
            canvas[r * h:r * h + img.shape[0], c * w:c * w + img.shape[1]] = img[:h, :w]
        ok, buf = cv2.imencode('.jpg', canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
        sheets.append(buf.tobytes())
    return sheets, [t for t, _ in fr]


def adaptive_times(sig, ca, cb, ad):
    """S1 신호로 조각 안 판독 시각을 고른다. 변화가 큰 초(앞뒤 halo_s 안에 신호가 영상 q분위 이상)는 1초마다,
    나머지는 sparse_s초마다 한 장. 조각의 첫·끝 초는 항상 넣는다."""
    import numpy as np
    thr = float(np.quantile(sig, ad['q']))
    secs = [ca + k for k in range(int(math.floor(cb - ca - 1e-6)) + 1) if ca + k < cb - 1e-6]
    keep, last = [], None
    for i, t in enumerate(secs):
        lo, hi = max(0, int((t - ad['halo_s']) * 2)), min(len(sig), int((t + ad['halo_s']) * 2) + 1)
        active = hi > lo and float(sig[lo:hi].max()) >= thr
        if active or last is None or t - last >= ad['sparse_s'] - 1e-6 or i == len(secs) - 1:
            keep.append(t)
            last = t
    return keep


def hybrid_times(cands, ca, cb, hy):
    """바닥 base_s초 격자 + S1 후보(-109 gemma, 분당 4개) 앞뒤 margin_s초를 1초 간격으로. 조각의 첫·끝 초는 항상 넣는다."""
    ts = {ca + k * hy['base_s'] for k in range(int((cb - ca) / hy['base_s']) + 1)}
    for c in cands:
        for d in range(-hy['margin_s'], hy['margin_s'] + 1):
            ts.add(math.floor(c) + d)
    ts.add(ca)
    ts.add(math.floor(cb - 1e-6) if math.floor(cb - 1e-6) > ca else ca)
    return sorted(t for t in ts if ca - 1e-6 <= t < cb - 1e-6)


def windows(duration, core, ctx):
    """[(core_start, core_end, clip_start, clip_end)]. 마지막 조각이 너무 짧으면 앞 조각에 붙인다."""
    edges = list(range(0, int(math.ceil(duration)), core)) + [duration]
    if len(edges) > 2 and edges[-1] - edges[-2] < core / 3:
        edges.pop(-2)
    return [(a, b, max(0, a - ctx), min(duration, b + ctx)) for a, b in zip(edges, edges[1:])]


# ---- S3: 조각마다 구간 판독 --------------------------------------------------------------------
def prompt_of(cond, a, b, ca, cb, labels, previous, edge_win=False):
    if cond.get('grid'):
        g = cond['grid']
        p = (f"The attached images are chronological contact sheets from a silent cooking video covering original times {ca:.1f}s to {cb:.1f}s. "
             f"Each sheet holds up to {g['cols'] * g['rows']} frames in a {g['cols']}x{g['rows']} grid, read left to right, then top to bottom; "
             f"frames are about {1 / cond['fps']:g} s apart" + (f" ({cond['edge']['step_s']} s apart in the first and last {cond['edge']['edge_s']} s of the video)" if edge_win else '')
             + ". Every frame shows its original time as \"t=...s\" in the black band at its top left; time comes ONLY from those printed times. "
             "Compare neighbouring frames to judge motion.\n")
    elif edge_win:
        p = (f"This silent cooking video clip shows original times {ca:.1f}s to {cb:.1f}s. Frames are NOT evenly spaced: they are "
             f"{cond['edge']['step_s']} s apart in the first and last {cond['edge']['edge_s']} s of the whole video and {1 / cond['fps']:g} s apart elsewhere. "
             f"Every frame shows its original time as \"t=...s\" in the black band at the top left; time comes ONLY from those printed times. ")
    elif cond.get('adaptive') or cond.get('hybrid'):
        gap = cond['adaptive']['sparse_s'] if cond.get('adaptive') else cond['hybrid']['base_s']
        p = (f"This silent cooking video clip shows original times {ca:.1f}s to {cb:.1f}s. Frames are NOT evenly spaced: they are 1 s apart "
             f"around likely changes and up to {gap} s apart elsewhere. "
             f"Every frame shows its original time as \"t=...s\" in the black band at the top left; time comes ONLY from those printed times. ")
    else:
        p = (f"This silent cooking video clip shows original times {ca:.1f}s to {cb:.1f}s at {cond['fps']} frames per second. "
             f"Every frame shows its original time as \"t=...s\" in the black band at the top left; use those printed times. ")
    p += (
         f"Watch the motion between frames: hands, utensils, ingredients entering the pan, stirring versus food left to cook.\n"
         f"Segment the CORE span [{a:.1f}, {b:.1f}) into chronological cooking stages and short events. "
         f"Frames before {a:.1f}s or after {b:.1f}s are context only; never output their times. "
         f"The first start_s must be {a:.1f} and the last end_s must be {b:.1f}; intervals are contiguous with no gap or overlap. "
         f"An action continuing across a core edge is not a new boundary there. Use 0.5 s precision.\n"
         f"Labels are short English stage/event names such as \"Cooking onions\" or \"Adding garlic\".\n{PROMPT_POLICY}\n")
    if cond.get('prompt') == 'v2':
        p += STATE_HINT
    if cond.get('carry', True):
        p += (f"Labels already used earlier in this video, in order of first use: {json.dumps(labels, ensure_ascii=False) if labels else '(none)'}. "
              f"The stage just before this span was labeled: {json.dumps(previous) if previous else '(start of video)'}. "
              f"If the same stage or event is visible, copy that label exactly; write a new label only for a genuinely new stage or event. "
              f"These labels are a wording reference, not evidence of what is visible now.\n")
    p += ('Return JSON only: {"segments":[{"start_s":number,"end_s":number,"label":string}],"error":null}. '
          'If the video cannot be read, return {"segments":[],"error":"video unavailable"}; do not guess.')
    return p


STATE_HINT = ('Stage changes that matter: within one dish, these count as DIFFERENT stages whenever the new state lasts several seconds: '
              '(a) actively stirring, tossing or turning the food; (b) food left to cook with no utensil working it (name it like "Leaving onions to cook"); '
              '(c) a different mixing, serving or transfer action. Switching between (a) and (b) is a new segment even though the contents stay the same. '
              'Do not split for momentary pauses of a second or two.\n')


SCHEMA = dict(type='object', required=['segments', 'error'], properties=dict(
    segments=dict(type='array', items=dict(type='object', required=['start_s', 'end_s', 'label'], properties=dict(
        start_s=dict(type='number'), end_s=dict(type='number'), label=dict(type='string')))),
    error=dict(type=['string', 'null'])))


def clean(segs, a, b):
    """조각 출력 → 코어 [a,b)를 빈틈없이 덮는 구간. 범위 밖은 자르고, 빈틈은 앞 구간을 늘려 메운다."""
    out = []
    for s in sorted(segs, key=lambda x: (float(x['start_s']), float(x['end_s']))):
        st, en, lab = max(a, float(s['start_s'])), min(b, float(s['end_s'])), str(s['label']).strip()
        if en - st <= 1e-6 or not lab:
            continue
        if out and st < out[-1][1]:
            st = out[-1][1]
            if en - st <= 1e-6:
                continue
        if out and st > out[-1][1]:
            out[-1][1] = st
        out.append([st, en, lab])
    if not out:
        raise ValueError('빈 구간')
    out[0][0], out[-1][1] = a, b
    return out


def call(key, parts, receipt, schema=None):
    body = dict(contents=[dict(role='user', parts=parts)],
                generationConfig=dict(responseMimeType='application/json', responseJsonSchema=schema or SCHEMA, temperature=R['temperature'],
                                      thinkingConfig=dict(thinkingLevel=R['thinking']), mediaResolution=R['media_resolution']))
    data = json.dumps(body).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{R['model']}:generateContent"
    for attempt in range(R['retries'] + 1):
        rec = dict(attempt=attempt)
        receipt['attempts'].append(rec)
        t0 = time.time()
        try:
            req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
            with urllib.request.urlopen(req, timeout=R['timeout_s']) as resp:
                res = json.loads(resp.read().decode())
            cand = (res.get('candidates') or [{}])[0]
            text = ''.join(p.get('text', '') for p in (cand.get('content') or {}).get('parts', []) if not p.get('thought'))
            rec.update(http_status=200, elapsed_s=round(time.time() - t0, 2), usage=res.get('usageMetadata'),
                       actual_model=res.get('modelVersion'), finish=cand.get('finishReason'), text=text)
            if cand.get('finishReason') != 'STOP':
                raise ValueError(f"finishReason {cand.get('finishReason')}")
            obj = json.loads(text)
            if obj.get('error'):
                raise ValueError(f"model error {obj['error']}")
            return obj
        except urllib.error.HTTPError as e:
            rec.update(http_status=e.code, error=e.read().decode(errors='replace')[:300].replace(key, '[redacted]'))
            if e.code < 500 and e.code != 429:
                return None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            rec.update(error=f'{type(e).__name__}: {e}'.replace(key, '[redacted]'))
        except ValueError as e:
            rec.update(error=f'format: {e}')
        time.sleep(3 * (attempt + 1))
    return None


# ---- 상태 코드 모드 (P6): 프레임마다 상태를 받아 결정적 규칙으로 구간화 --------------------------------
STATES = ['heat', 'add', 'stir', 'still', 'flip', 'transfer', 'stove', 'other']
STATES_SCHEMA = dict(type='object', required=['frames', 'error'], properties=dict(
    frames=dict(type='array', items=dict(type='object', required=['t', 'state', 'contents'], properties=dict(
        t=dict(type='number'), state=dict(type='string', enum=STATES), contents=dict(type='string'),
        item=dict(type='string')))),
    error=dict(type=['string', 'null'])))


def states_prompt(cond, a, b, ca, cb, times, labels):
    head = prompt_of(cond, a, b, ca, cb, [], None, bool(cond.get('edge')) and (ca <= 1e-6)).split('Segment the CORE span')[0]
    ts = [t for t in times if a - 1e-6 <= t < b - 1e-6]
    return (head + f"For EACH of these printed frame times, report what the cook is doing at that moment: {json.dumps([round(t, 2) for t in ts])}.\n"
            "state: heat = preheating/heating an empty pan or oil; add = an ingredient, oil, liquid or seasoning is being put in (hand/container over the pan, falling food); "
            "stir = food is actively stirred, tossed or turned with a utensil; still = food cooks with no utensil working it; flip = flipping pieces; "
            "transfer = food is taken out, drained or plated; stove = a hand turns a stove knob/switch; other = anything else.\n"
            "contents: a short noun phrase for what is in the pan (e.g. \"onions and beef\"), reusing earlier wording when unchanged. "
            "item: for add, the ingredient being added (e.g. \"garlic\"); empty otherwise. Use motion between neighbouring frames to tell stir from still.\n"
            + (f"Ingredient/contents wording used earlier in this video: {json.dumps(labels[-12:], ensure_ascii=False)}.\n" if labels else '')
            + 'Return JSON only: {"frames":[{"t":number,"state":string,"contents":string,"item":string}],"error":null}.')


def states_to_segments(frames, a, b, sc):
    """프레임 상태 → 구간. 같은 (상태, 내용물)이 이어지면 한 구간. stir/still 사이 전환은 min_stage_s 미만이면 앞에 붙인다.
    add·stove·transfer는 짧아도 남긴다(정책 5번). 라벨은 팀 표기("Adding X", "Cooking X", "Leaving X to cook")로 만든다."""
    fr = sorted((float(f['t']), f['state'], (f.get('contents') or '').strip(), (f.get('item') or '').strip())
                for f in frames if a - 1e-6 <= float(f['t']) < b + 1e-6 and f.get('state') in STATES)
    if not fr:
        raise ValueError('빈 상태')

    def label(st, cont, item):
        if st == 'add':
            return f"Adding {item or cont or 'ingredients'}"
        if st == 'stir' or st == 'flip':
            return f"Cooking {cont or 'food'}"
        if st == 'still':
            return f"Leaving {cont or 'food'} to cook"
        if st == 'heat':
            return 'Heating pan'
        if st == 'transfer':
            return f"Transferring {cont or 'food'}"
        if st == 'stove':
            return 'Adjusting stove'
        return f"Handling {cont or 'food'}"
    labs = [label(st, c, i) for _, st, c, i in fr]
    kinds = [st for _, st, _, _ in fr]
    # stir/still 깜빡임: 같은 내용물 안에서 min_stage_s 미만인 stir/still 연속은 이웃 단계로
    segs = []
    for k, (t, st, c, i) in enumerate(fr):
        s = a if k == 0 else (fr[k - 1][0] + t) / 2
        if segs and segs[-1][2] == labs[k]:
            continue
        if segs:
            segs[-1][1] = s
        segs.append([s, b, labs[k], kinds[k]])
    changed = True
    while changed:
        changed = False
        for k in range(1, len(segs) - 1):
            s, e, l, st = segs[k]
            if st in ('stir', 'still', 'flip', 'other') and e - s < sc['min_stage_s'] and segs[k - 1][3] in ('stir', 'still', 'flip') :
                segs[k - 1][1] = e
                del segs[k]
                if k < len(segs) and segs[k][2] == segs[k - 1][2]:
                    segs[k - 1][1] = segs[k][1]
                    del segs[k]
                changed = True
                break
    out = [[s, e, l] for s, e, l, _ in segs]
    out[0][0], out[-1][1] = a, b
    return out


COLS = ['video_id', 'window_id', 'start_s', 'end_s', 'label', 'status', 'model_requested', 'model_reported', 'thinking',
        'temperature', 'prompt_version', 'prompt_tokens', 'output_tokens', 'call_id', 'runner']


def read_video(key, run, cid, video):
    cond = CFG['conditions'][cid]
    vid, dur = video['video_id'], float(video['duration_s'])
    out_dir = HERE / 'reads' / run / cid
    out_csv = out_dir / f'{vid}.csv'
    if out_csv.exists():
        return f'{vid} 이미 있음'
    rows, labels, previous, total = [], [], None, 0
    rec_path = out_dir / f'{vid}.receipts.jsonl'
    sig = cands = None
    if cond.get('adaptive'):
        from s1_signal import signal
        sig = signal(video)
    if cond.get('hybrid'):
        cands = C.s1_candidates(vid)
    uneven = sig is not None or cands is not None
    for w, (a, b, ca, cb) in enumerate(windows(dur, cond['core_s'], cond['context_s'])):
        if sig is not None:
            ad = cond['adaptive']
            times = adaptive_times(sig, ca, cb, ad)
            name = f"{ca:.1f}_{cb:.1f}_ad_q{ad['q']}_h{ad['halo_s']}_s{ad['sparse_s']}_{cond['long_side']}.mp4"
        elif cands is not None:
            hy = cond['hybrid']
            times = hybrid_times(cands, ca, cb, hy)
            name = f"{ca:.1f}_{cb:.1f}_hy_b{hy['base_s']}_m{hy['margin_s']}_{cond['long_side']}.mp4"
        else:
            times = None
            name = f"{ca:.1f}_{cb:.1f}_{cond['fps']}fps_{cond['long_side']}.mp4"
        edge_win = bool(cond.get('edge')) and (ca <= 1e-6 or cb >= dur - 1e-6)
        if edge_win:
            # 영상 시작·끝 edge_s초는 edge_step초 간격으로 촘촘히(불 켜기·끄기 같은 짧은 시작·끝 사건), 나머지는 원래 격자
            eg = cond['edge']
            base = [ca + k / cond['fps'] for k in range(int(math.ceil((cb - ca) * cond['fps'] - 1e-6)))]
            dense = [k * eg['step_s'] for k in range(int(eg['edge_s'] / eg['step_s']))] + \
                    [dur - eg['edge_s'] + k * eg['step_s'] for k in range(int(eg['edge_s'] / eg['step_s']))]
            times = sorted({round(t, 2) for t in base + dense if ca - 1e-6 <= t < cb - 1e-3})
            name = f"{ca:.1f}_{cb:.1f}_{cond['fps']}fps_edge{eg['edge_s']}_{eg['step_s']}_{cond['long_side']}.mp4"
        uneven_w = uneven or edge_win
        all_times = times if times is not None else \
            [ca + k / cond['fps'] for k in range(int(math.ceil((cb - ca) * cond['fps'] - 1e-6)))]
        if cond.get('grid'):
            sheets, all_times = grid_sheets(ROOT / video['path'], all_times, cond['grid'])
            raw = b''.join(sheets)
            media = [dict(inlineData=dict(mimeType='image/jpeg', data=base64.b64encode(s).decode())) for s in sheets]
        else:
            clip = make_clip(ROOT / video['path'], CACHE / vid / name, 1 if uneven_w else cond['fps'], cond['long_side'], ca, cb, times=times)
            raw = clip.read_bytes()
            media = [dict(inlineData=dict(mimeType='video/mp4', data=base64.b64encode(raw).decode()),
                          videoMetadata=dict(fps=1 if uneven_w else cond['fps']))]
        prompt = prompt_of(cond, a, b, ca, cb, labels, previous, edge_win)
        if cond.get('states'):
            prompt = states_prompt(cond, a, b, ca, cb, all_times, labels)
        parts = media + [dict(text=prompt)]
        receipt = dict(video_id=vid, window_id=w, core=[a, b], clip=[ca, cb], clip_sha256=sha(raw), clip_bytes=len(raw), frame_times=all_times,
                       prompt_sha256=sha(prompt.encode()), policy_version=POLICY_VERSION, cond=cid, cond_cfg=cond,
                       model=R['model'], thinking=R['thinking'], media_resolution=R['media_resolution'], attempts=[])
        obj = call(key, parts, receipt, STATES_SCHEMA if cond.get('states') else SCHEMA)
        segs = None
        if obj is not None:
            try:
                if cond.get('states'):
                    receipt['frames'] = obj.get('frames')
                    segs = states_to_segments(obj.get('frames') or [], a, b, cond['states'])
                else:
                    segs = clean(obj.get('segments') or [], a, b)
            except ValueError as e:
                receipt['clean_error'] = str(e)
        tok = [x.get('usage') or {} for x in receipt['attempts']]
        ptok = sum(u.get('promptTokenCount', 0) for u in tok)
        otok = sum((u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0) for u in tok)
        total += ptok + otok
        reported = next((x.get('actual_model') for x in reversed(receipt['attempts']) if x.get('actual_model')), '')
        base = dict(video_id=vid, window_id=w, model_requested=R['model'], model_reported=reported, thinking=R['thinking'],
                    temperature=R['temperature'], prompt_version=cid, call_id=f'{vid}-{cid}-{w}', runner=CFG['runner'])
        if segs is None:
            rows.append(dict(base, start_s=a, end_s=b, label='', status='failed', prompt_tokens=ptok, output_tokens=otok))
        else:
            for i, (s, e, lab) in enumerate(segs):
                rows.append(dict(base, start_s=round(s, 3), end_s=round(e, 3), label=lab, status='ok',
                                 prompt_tokens=ptok if i == 0 else '', output_tokens=otok if i == 0 else ''))
                if lab not in labels:
                    labels.append(lab)
            previous = segs[-1][2]
        receipt['prompt'] = prompt
        with LOCK:
            out_dir.mkdir(parents=True, exist_ok=True)
            with open(rec_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(receipt, ensure_ascii=False) + '\n')
    C.write_csv(out_csv, COLS, [[r.get(c, '') for c in COLS] for r in rows])
    return f'{vid} {cid}: 호출 {w + 1}, 토큰 {total}, 실패 {sum(1 for r in rows if r["status"] != "ok")}'


def cmd_read(a):
    key = api_key()
    vids = C.load_videos(ids=a.videos.split(',') if a.videos else None)
    with ThreadPoolExecutor(R['workers']) as ex:
        for msg in ex.map(lambda v: read_video(key, a.run, a.cond, v), vids):
            print(msg, flush=True)


# ---- 채점 ---------------------------------------------------------------------------------------
def cmd_score(a):
    import evaluate as EV  # S15P31E109-180 채점 함수 (모델 호출 없음)
    base_run = CFG['baseline_run']
    rows = []
    rdir = HERE / 'reads' / a.run
    conds = sorted(p.name for p in rdir.iterdir() if p.is_dir())
    vids = a.videos.split(',') if a.videos else sorted({p.stem for c in conds for p in (rdir / c).glob('*.csv')})
    videos = C.load_videos(ids=vids)
    for v in videos:
        for cond, path in [(c, rdir / c / f"{v['video_id']}.csv") for c in conds] + \
                          [(f'base:{c}', E180 / 'reads' / base_run / c / f"{v['video_id']}.csv") for c in CFG['baseline_conds']]:
            if not path.is_file():
                continue
            data = dict(rows=C.read_csv(path))
            kind = 'control' if cond.startswith('base:control') or not cond.startswith('base:') else 'batch'
            row, _ = EV.evaluate_cond(v, 'control' if kind == 'control' else cond.split(':', 1)[1], data, 'gemini')
            row['cond'], row['video_id'] = cond, v['video_id']
            rows.append(row)
    agg = {}
    for r in rows:
        agg.setdefault(r['cond'], []).append(r)
    out = []
    for cond, rs in sorted(agg.items()):
        tp, fp, fn = (sum(int(r[f'{k}_5']) for r in rs) for k in ('tp', 'fp', 'fn'))
        p, rc, f1 = C.prf(tp, fp, fn)
        f1_2 = C.prf(*(sum(int(r[f'{k}_2']) for r in rs) for k in ('tp', 'fp', 'fn')))[2]
        sec = sum(int(r['seconds']) for r in rs)
        wavg = lambda k: sum(float(r[k]) * int(r['seconds']) for r in rs if r.get(k) not in ('', None)) / sec
        tok = sum(int(r['tokens']) for r in rs if r['tokens'] != '')
        out.append(dict(cond=cond, videos=len(rs), tokens=tok, tok_per_min=round(tok / (sec / 60)), f1_5=round(f1, 4),
                        p_5=round(p, 4), r_5=round(rc, 4), f1_2=round(f1_2, 4),
                        short=f"{sum(int(r['short_tp']) for r in rs)}/{sum(int(r['short_n']) for r in rs)}",
                        label_gain=round(wavg('label_gain'), 4), verb_acc=round(wavg('verb_acc'), 4),
                        failed=sum(int(r['failed']) for r in rs)))
    keys = list(out[0])
    tag = '_' + str(len(videos)) if a.videos else ''
    C.write_csv(HERE / 'runs' / a.run / f'summary{tag}.csv', keys, [[o[k] for k in keys] for o in out])
    pv_keys = ['video_id', 'cond', 'tokens', 'tp_5', 'fp_5', 'fn_5', 'f1_5', 'f1_2', 'label_gain', 'verb_acc', 'failed']
    C.write_csv(HERE / 'runs' / a.run / f'per_video{tag}.csv', pv_keys, [[r.get(k, '') for k in pv_keys] for r in rows])
    w = max(len(o['cond']) for o in out)
    print(f"{'cond':<{w}}  vids  tokens   tok/min  F1±5   P      R      F1±2   short   lgain  verb")
    for o in out:
        print(f"{o['cond']:<{w}}  {o['videos']:>4}  {o['tokens']:>8} {o['tok_per_min']:>7}  {o['f1_5']:.3f}  {o['p_5']:.3f}  "
              f"{o['r_5']:.3f}  {o['f1_2']:.3f}  {o['short']:>6}  {o['label_gain']:.3f}  {o['verb_acc']:.3f}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('read')
    r.add_argument('--run', required=True)
    r.add_argument('--cond', required=True)
    r.add_argument('--videos')
    s = sub.add_parser('score')
    s.add_argument('--run', required=True)
    s.add_argument('--videos')
    a = ap.parse_args()
    {'read': cmd_read, 'score': cmd_score}[a.cmd](a)


if __name__ == '__main__':
    main()
