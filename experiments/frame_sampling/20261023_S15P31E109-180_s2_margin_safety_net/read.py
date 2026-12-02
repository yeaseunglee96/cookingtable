"""S15P31E109-197 S3 reader (design appendix A3·A7, owner 진미리, Jira S15P31E109-185).

Two modes, both sending gemini-3.8-flash / thinking medium / temperature 0 / JSON:

  --mode control         the team AI labeling pipeline's segment phase (tools/labeling_handoff/checkpoints/
                         20261022_sources100_final_v2): 30 s core windows with 2 s context, 1 FPS frames drawn by
                         sample_frames_supervised, two frames per contact sheet, the consumer.py segment prompt with
                         the gemini_fallback API contract, and the flat-object-v2 segment schema. Writes
                         reads/<run>/control/<video_id>.csv (one row per returned segment).
  --mode batch --cond C  S1-segment batches from select_frames.py (runs/<run>/selections/<C>/<video_id>.csv, or
                         --selections <dir> for fixtures), sent one by one in batch_id order with label carry-over
                         (labels used so far + the label just before). Writes reads/<run>/<C>/<video_id>.csv
                         (one row per frame). From s3_batch_v2 the frames go as the control's two-frame contact
                         sheets, so both modes pay the same image tokens per frame; s3_batch_v1 sent single frames.

Run from the repository root, e.g.
  python experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net/read.py --run 20261027_pilot \
      --runner 진미리 --mode batch --cond m2_n8_b0 --videos 714664eea0a8 --max-tokens 400000
  python .../read.py --run X --runner 진미리 --mode control --dry --not-mine-ok --videos dccab305e722

--dry sends nothing and reads no key; it writes reads/dry_<run>/ (git-ignored) so frames, prompts, schemas and
files can be checked. Every attempt is appended to <csv>.receipts.jsonl next to the CSV (request inputs, full
response, usage, reported model; never the key). A saved `ok` window or batch with the same prompt version is never
re-sent. Server errors, rate limits, timeouts and format errors are re-sent at most `retries` times; after that the
window or batch is `failed` with empty labels and its labels are not carried over. Frames are cached under
tmp/pilot180/frames_team/ and are never committed.
"""
import argparse
import base64
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CFG, ROOT, label_norm, load_videos, read_csv  # noqa: E402

sys.path.insert(0, str(ROOT / 'tools' / 'labeling_desktop'))
from policy import PROMPT_POLICY, POLICY_VERSION  # noqa: E402  (same text the team pipeline imports)

R = CFG['reader']
MODEL, THINKING, TEMPERATURE = R['model'], R['thinking'], R['temperature']
RETRIES, TIMEOUT_S = R['retries'], R['timeout_s']
BATCH_MAX = CFG.get('batch_max_frames', 34)
CORE_S, CONTEXT_S = CFG.get('control_window', {}).get('core_s', 30), CFG.get('control_window', {}).get('context_s', 2)
FONT_PATH = ROOT / 'docs/visualizations/20261021_tcn_kts/fonts/Pretendard-Regular.ttf'
FRAMES = ROOT / 'tmp' / 'pilot180' / 'frames_team'
CONTROL_PROMPT_VERSION = 'control_team_segment_v1'
CONTROL_COLS = ['video_id', 'window_id', 'start_s', 'end_s', 'label', 'status', 'model_requested', 'model_reported', 'thinking',
                'temperature', 'prompt_version', 'prompt_tokens', 'output_tokens', 'call_id', 'runner']
BATCH_COLS = ['video_id', 'batch_id', 't_s', 'label', 'description', 'label_norm', 'status', 'model_requested', 'model_reported',
              'thinking', 'temperature', 'prompt_version', 'prompt_tokens', 'output_tokens', 'call_id', 'runner']


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def write_rows(path, cols, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.csv.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


# ---- frames: the team pipeline's sample_frames_supervised, one second at a time, cached ----
_font = None


def team_frame(video, sec, offset_s=0.0):
    """Seek CAP_PROP_POS_MSEC = sec*1000, fall back to the last frame at EOF, resize into 1280x720, draw the black
    timestamp band with Pretendard 23, JPEG quality 80. Returns (jpeg bytes, actual decoded time, eof fallback)."""
    global _font
    out = FRAMES / video['video_id']
    jpg, meta = out / f'{sec}.jpg', out / f'{sec}.json'
    if jpg.is_file() and meta.is_file():
        m = json.loads(meta.read_text(encoding='utf-8'))
        return jpg.read_bytes(), m['actual_s'], m['eof_fallback']
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    if _font is None:
        _font = ImageFont.truetype(str(FONT_PATH), 23)
    cap = cv2.VideoCapture(str(ROOT / video['path']))
    try:
        fps, count = float(cap.get(cv2.CAP_PROP_FPS)), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0 or count <= 0:
            raise ValueError(f"{video['video_id']}: invalid media frame metadata (Git LFS pointer?)")
        cap.set(cv2.CAP_PROP_POS_MSEC, sec * 1000)
        ok, frame = cap.read()
        eof = False
        if not ok and sec >= (count - 1) / fps and sec < video['duration_s']:
            cap.set(cv2.CAP_PROP_POS_FRAMES, count - 1)
            ok, frame = cap.read()
            eof = True
        if not ok:
            raise ValueError(f"{video['video_id']}: sample decode failed at {sec}")
        actual = float(cap.get(cv2.CAP_PROP_POS_MSEC)) / 1000
    finally:
        cap.release()
    h, w = frame.shape[:2]
    scale = min(1, 1280 / w, 720 / h)
    frame = cv2.resize(frame, (round(w * scale), round(h * scale)))
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, min(img.width, 600), 34), fill='black')
    draw.text((5, 3), f't={actual:.3f}s | original={actual + offset_s:.3f}s', font=_font, fill='white')
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=80)
    data = buf.getvalue()
    out.mkdir(parents=True, exist_ok=True)
    jpg.write_bytes(data)
    meta.write_text(json.dumps(dict(requested_s=sec, actual_s=actual, eof_fallback=eof, jpeg_sha256=sha256(data))), encoding='utf-8')
    return data, actual, eof


def contact_sheets(frames):
    """consumer.prompt_images: two chronological frames per 2560x760 sheet, 'Media timestamp' captions, JPEG 90."""
    global _font
    from PIL import Image, ImageDraw, ImageFont
    if _font is None:  # all frames may come from the cache
        _font = ImageFont.truetype(str(FONT_PATH), 23)
    sheets = []
    for i in range(0, len(frames), 2):
        canvas = Image.new('RGB', (2560, 760), 'black')
        draw = ImageDraw.Draw(canvas)
        for j, f in enumerate(frames[i:i + 2]):
            canvas.paste(Image.open(io.BytesIO(f['jpeg'])).convert('RGB'), (j * 1280, 40))
            draw.text((j * 1280 + 8, 4), f"Media timestamp {f['actual_s']:.3f}s", font=_font, fill='white')
        buf = io.BytesIO()
        canvas.save(buf, format='JPEG', quality=90)
        sheets.append(buf.getvalue())
    return sheets


# ---- Gemini REST call with bounded re-sends ----
def api_key():
    if os.environ.get('GEMINI_API_KEY'):
        return os.environ['GEMINI_API_KEY']
    for p in (ROOT / '.env', Path(os.environ.get('LOCALAPPDATA', '')) / 'RobotableLabeling' / '.env'):
        if p.is_file():
            for line in p.read_text(encoding='utf-8-sig').splitlines():
                k, _, v = line.partition('=')
                if k.strip() == 'GEMINI_API_KEY' and v.strip():
                    return v.strip().strip('"\'')
    sys.exit('GEMINI_API_KEY not found (environment, repository .env, or the labeling app .env)')


def call(key, parts, schema, validate, receipt):
    """POST once per attempt; re-send on HTTP 5xx/429, network errors, timeouts and format errors (validate raises
    ValueError), at most RETRIES times. Every attempt is recorded in receipt['attempts']."""
    body = dict(contents=[dict(role='user', parts=parts)],
                generationConfig=dict(responseMimeType='application/json', responseJsonSchema=schema, temperature=TEMPERATURE,
                                      thinkingConfig=dict(thinkingLevel=THINKING)))
    data = json.dumps(body).encode()
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'
    error = None
    for attempt in range(RETRIES + 1):
        started, rec = time.time(), dict(attempt=attempt)
        receipt['attempts'].append(rec)
        try:
            req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                res = json.loads(resp.read().decode())
            rec.update(http_status=200, elapsed_s=round(time.time() - started, 2), response=res,
                       usage=res.get('usageMetadata'), actual_model=res.get('modelVersion'))
            cand = (res.get('candidates') or [{}])[0]
            text = ''.join(p.get('text', '') for p in (cand.get('content') or {}).get('parts', []) if not p.get('thought'))
            if cand.get('finishReason') != 'STOP':
                raise ValueError(f"finishReason {cand.get('finishReason')}")
            if not str(res.get('modelVersion', '')).startswith(MODEL):
                raise ValueError(f"unexpected reported model {res.get('modelVersion')}")
            return res, validate(json.loads(text)), None
        except urllib.error.HTTPError as e:
            code = e.code
            error = f'HTTP {code}: ' + e.read().decode(errors='replace')[:300].replace(key, '[redacted]')
            rec.update(http_status=code, elapsed_s=round(time.time() - started, 2), error=error)
            if code < 500 and code != 429:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            error = f'{type(e).__name__}: {e}'.replace(key, '[redacted]')
            rec.update(elapsed_s=round(time.time() - started, 2), error=error)
        except ValueError as e:  # broken JSON or a response that does not match the request: a format error
            error = f'format: {e}'
            rec.update(error=error)
        time.sleep(2 * (attempt + 1))
    return None, None, error


def usage_of(receipt):
    """Tokens of every attempt that reported usage (failed attempts are billed too)."""
    return sum((a.get('usage') or {}).get('totalTokenCount', 0) for a in receipt['attempts'])


# ---- control mode ----
def control_prompt(start, end, offset_s, sheet_names):
    """consumer.annotate common text + segment phase + gemini_fallback.request API edits, verbatim except that the
    sheet list names the attached sheets instead of the team machine's local paths."""
    common = (
        f"Use only the explicitly listed local JPEG sheets as visual evidence. Read EVERY image with image-capable tools in chronological order. "
        f"If any image cannot be read, return {{\"error\":\"image input unavailable\"}}; do not guess. Do not read .env, credentials, other conversations or unrelated repository files. "
        f"Do not use API-key HTTP calls, shell model clients, external network tools, or write/edit files. Your final answer is JSON only, no markdown. "
        f"Images contain 1FPS frames with timestamps, up to 1280x720 per frame, two frames per sheet. Media original-source offset is {offset_s}s; "
        f"OUTPUT times are MEDIA-relative, not original-source time. Core [{start},{end}) with 2s preceding/following context. Cover core contiguously with no gap/overlap. "
        f"Do not claim subsecond INTERNAL boundary precision at 1FPS. The final media duration may be fractional. "
        f"Output schema: {{\"segments\":[{{\"start_s\":number,\"end_s\":number,\"label\":\"English cooking stage/event\",\"description\":\"visible objects/materials/tools/state, movements, simultaneous actions and uncertainty\"}}],\"flags\":[\"limitations\"]}}. "
        f"These are unreviewed AI drafts. Do not invent masked/missing events, hidden ingredients or heat settings. Camera cuts are not cooking events. "
        f"Window edges are computational edges requiring human review.\n{PROMPT_POLICY}\nImages to read:\n" + '\n'.join(sheet_names))
    prompt = common + '\nPhase segment: Propose chronological observed cooking stages and short events.'
    p = prompt.replace('Read EVERY image with image-capable tools in chronological order.', 'Inspect EVERY attached image directly in chronological order.').replace(
        'If any image cannot be read, return {"error":"image input unavailable"}; do not guess.',
        'If any image cannot be read, return {"segments":[],"flags":[],"error":"image input unavailable"}; do not guess.')
    p += '\nAPI output contract flat-object-v2: The listed contact sheets are attached inline in chronological order. Inspect them directly; no filesystem tools exist or are needed. Return ONE object containing ALL THREE required keys: segments, flags, error. On success, segments must contain the complete observed core intervals, flags is an array, and error is null. If evidence is unavailable use segments=[], flags=[], error="image input unavailable". An empty object {} is invalid. This envelope replaces the earlier example output shape; all visual labeling rules and times remain unchanged.'
    p += f'\nOUTPUT CORE ONLY [{start},{end}): the first start_s MUST be {start} and final end_s MUST be {end}. All intervals must be positive, chronological and contiguous. Preceding/following context frames help interpretation ONLY; NEVER include their times in output. An action continuing across a core edge is context-censored there, not a newly observed action boundary.'
    p += f'\nCopy the FINAL end_s exactly as {end}, including any fractional digits. This is the known container/core extent, not a claimed visually measured action boundary. Do not round it to the last image timestamp or shorten it to the last visible frame. The rule against subsecond INTERNAL action boundaries does not change this exact final extent.'
    return p


def control_schema(start, end):
    """api-output-schema-v2.json with the request-time endpoint grid of gemini_fallback.request."""
    item = dict(type='object', additionalProperties=False, required=['start_s', 'end_s', 'label', 'description'], properties=dict(
        start_s=dict(type='number', enum=list(range(int(start), math.ceil(end)))),
        end_s=dict(type='number', enum=list(range(int(start) + 1, math.ceil(end))) + [end]),
        label=dict(type='string', minLength=1, maxLength=2000), description=dict(type='string', minLength=1)))
    return dict(type='object', additionalProperties=False, required=['segments', 'flags', 'error'], properties=dict(
        segments=dict(type='array', items=item), flags=dict(type='array', items=dict(type='string')),
        error=dict(type=['string', 'null'], description='null on success; otherwise explain unavailable visual evidence')))


EDGE_TOL_S = 0.01


def control_validate(start, end):
    def check(out):
        if not isinstance(out, dict) or out.get('error') not in (None, ''):
            raise ValueError(f"error field: {out.get('error') if isinstance(out, dict) else out!r}")
        segs = out.get('segments') or []
        if not segs:
            raise ValueError('no segments')
        for s in segs:
            if not (isinstance(s.get('label'), str) and s['label'].strip()) or not isinstance(s.get('start_s'), (int, float)) or not isinstance(s.get('end_s'), (int, float)):
                raise ValueError('segment fields missing')
        # the model rounds a fractional final extent (231.197633 -> 231.198); 0.01 s as agreed with 박재현 (2026-10-26)
        if abs(segs[0]['start_s'] - start) > EDGE_TOL_S or abs(segs[-1]['end_s'] - end) > EDGE_TOL_S:
            raise ValueError(f"core not covered: {segs[0]['start_s']}..{segs[-1]['end_s']} vs [{start},{end})")
        for a, b in zip(segs, segs[1:]):
            if abs(a['end_s'] - b['start_s']) > EDGE_TOL_S:
                raise ValueError(f"gap or overlap at {a['end_s']}/{b['start_s']}")
        if any(s['end_s'] <= s['start_s'] for s in segs):
            raise ValueError('non-positive interval')
        return out
    return check


def run_control(video, ctx):
    out_csv = ctx['root'] / ctx['repeat_dir'] / 'control' / f"{video['video_id']}.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    receipts = out_csv.with_suffix('.receipts.jsonl')
    old = read_csv(out_csv) if out_csv.is_file() else []
    done = {int(r['window_id']) for r in old if r['status'] == ctx['ok'] and r['prompt_version'] == CONTROL_PROMPT_VERSION}
    rows = {w: [r for r in old if int(r['window_id']) == w] for w in {int(r['window_id']) for r in old}}
    dur = video['duration_s']
    windows = list(range(math.ceil(dur / CORE_S)))[:ctx['limit']]
    for w in windows:
        if w in done:
            continue
        if ctx['stop']():
            break
        start = w * CORE_S
        end = min(start + CORE_S, dur)
        end = int(end) if float(end).is_integer() and end == start + CORE_S else end
        secs = range(max(0, math.floor(start) - CONTEXT_S), min(math.ceil(dur), math.ceil(end) + CONTEXT_S))
        frames = [dict(zip(('jpeg', 'actual_s', 'eof'), team_frame(video, s))) | dict(requested_s=s) for s in secs]
        sheets = contact_sheets(frames)
        names = [f'frames-{k:02d}.jpg' for k in range(len(sheets))]
        prompt = control_prompt(start, end, ctx['offset'], names)
        schema = control_schema(start, end)
        parts = []
        for k, sh in enumerate(sheets):  # IMAGE_PREFIX layout (team default): sheets first, then the verbatim prompt
            parts += [{'text': f'Chronological contact sheet {k}'}, {'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(sh).decode()}}]
        parts.append({'text': prompt})
        receipt = dict(mode='control', video_id=video['video_id'], window_id=w, core=[start, end], started_utc=now(), runner=ctx['runner'],
                       prompt_version=CONTROL_PROMPT_VERSION, prompt_sha256=sha256(prompt.encode()), policy_version=POLICY_VERSION,
                       frames=[dict(requested_s=f['requested_s'], actual_s=f['actual_s'], eof_fallback=f['eof'], jpeg_sha256=sha256(f['jpeg'])) for f in frames],
                       sheets_sha256=[sha256(s) for s in sheets], layout='chronological-sheets-then-verbatim-prompt-v1', attempts=[])
        base = dict(video_id=video['video_id'], window_id=w, model_requested=MODEL, thinking=THINKING, temperature=TEMPERATURE,
                    prompt_version=CONTROL_PROMPT_VERSION, runner=ctx['runner'])
        if ctx['dry']:
            receipt.update(status='dry', prompt=prompt, schema=schema)
            new = [dict(base, start_s=start, end_s=end, label='dry-run', status='dry', call_id='dry-' + uuid.uuid4().hex[:10])]
        else:
            res, parsed, err = call(ctx['key'], parts, schema, control_validate(start, end), receipt)
            u = (res or {}).get('usageMetadata') or {}
            tok = dict(prompt_tokens=u.get('promptTokenCount', ''), output_tokens=(u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0) if u else '')
            cid = (res or {}).get('responseId', '') or 'call-' + uuid.uuid4().hex[:10]
            rep = (res or {}).get('modelVersion', '')
            if err:
                receipt.update(status='failed', error=err)
                new = [dict(base, start_s=start, end_s=end, label='', status='failed', model_reported=rep, call_id=cid, **tok)]
            else:
                receipt.update(status='ok', flags=parsed.get('flags'), segments=parsed['segments'])
                segs = parsed['segments']  # the receipt keeps the raw values; the CSV snaps the core edges to the exact window
                new = [dict(base, start_s=start if i == 0 else s['start_s'], end_s=end if i == len(segs) - 1 else s['end_s'], label=s['label'].strip(),
                            status='ok', model_reported=rep, call_id=cid, **(tok if i == 0 else {})) for i, s in enumerate(segs)]
        with open(receipts, 'a', encoding='utf-8') as f:
            f.write(json.dumps(receipt, ensure_ascii=False) + '\n')
        ctx['add_tokens'](usage_of(receipt))
        rows[w] = new
        write_rows(out_csv, CONTROL_COLS, [r for k in sorted(rows) for r in rows[k]])
        ctx['log'](f"{video['video_id']} control window {w} [{start},{end}): {new[0]['status']}, {len(new)} segments, {len(frames)} frames, tokens {usage_of(receipt)}"
                   + (f" | {receipt.get('error')}" if receipt.get('error') else ''))


# ---- batch mode ----
def batch_schema(times):
    item = dict(type='object', additionalProperties=False, required=['t_s', 'label', 'description'], properties=dict(
        t_s=dict(type='integer', enum=times), label=dict(type='string', minLength=1, maxLength=200), description=dict(type='string')))
    return dict(type='object', additionalProperties=False, required=['frames', 'error'], properties=dict(
        frames=dict(type='array', items=item), error=dict(type=['string', 'null'])))


def batch_validate(times):
    def check(out):
        if not isinstance(out, dict) or out.get('error') not in (None, ''):
            raise ValueError(f"error field: {out.get('error') if isinstance(out, dict) else out!r}")
        fr = out.get('frames') or []
        got = [f.get('t_s') for f in fr]
        if got != times:
            raise ValueError(f'returned times {got} differ from sent {times}')
        if not all(isinstance(f.get('label'), str) and f['label'].strip() for f in fr):
            raise ValueError('empty label')
        return out
    return check


def run_batch(video, cond, ctx):
    sel_file = ctx['selections'] / cond / f"{video['video_id']}.csv"
    if not sel_file.is_file():
        sys.exit(f'selection file missing: {sel_file} (run select_frames.py first, or pass --selections fixtures/selections)')
    sel = read_csv(sel_file)
    batches = {}
    for r in sel:
        batches.setdefault(int(r['batch_id']), []).append(int(r['t_s']))
    order = sorted(batches)
    for b in order:
        if batches[b] != sorted(batches[b]) or len(batches[b]) > BATCH_MAX:
            sys.exit(f'{sel_file}: batch {b} is not chronological or has more than {BATCH_MAX} frames')
    out_csv = ctx['root'] / ctx['repeat_dir'] / cond / f"{video['video_id']}.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    receipts = out_csv.with_suffix('.receipts.jsonl')
    old = read_csv(out_csv) if out_csv.is_file() else []
    rows = {}
    for r in old:
        rows.setdefault(int(r['batch_id']), []).append(r)
    prompt_tpl = ctx['batch_prompt']
    labels, previous = [], None

    def carry(batch_rows):
        nonlocal previous
        if batch_rows and all(r['status'] == ctx['ok'] for r in batch_rows):
            for r in batch_rows:
                if r['label'] not in labels:
                    labels.append(r['label'])
            previous = batch_rows[-1]['label']

    for k, b in enumerate(order[:ctx['limit']]):
        have = rows.get(b, [])
        if have and all(r['status'] == ctx['ok'] and r['prompt_version'] == ctx['batch_version'] for r in have) and [int(r['t_s']) for r in have] == batches[b]:
            carry(have)  # resume: rebuild the carry-over list from saved results
            continue
        if ctx['stop']():
            break
        times = batches[b]
        frames = [dict(zip(('jpeg', 'actual_s', 'eof'), team_frame(video, t))) | dict(requested_s=t) for t in times]
        prompt = (prompt_tpl.replace('{{POLICY}}', PROMPT_POLICY).replace('{{TIMES}}', ', '.join(map(str, times)))
                  .replace('{{LABELS}}', json.dumps(labels, ensure_ascii=False) if labels else 'none yet')
                  .replace('{{PREVIOUS}}', json.dumps(previous, ensure_ascii=False) if previous else 'none'))
        parts, sheets = [], None
        if ctx['batch_layout'] == 'sheets':  # s3_batch_v2+: the control's two-frame contact sheets, sheets first, then the prompt
            sheets = contact_sheets(frames)
            for k, sh in enumerate(sheets):
                parts += [{'text': f'Chronological contact sheet {k}'}, {'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(sh).decode()}}]
        else:  # s3_batch_v1: sample_frames_supervised parts, a text line then each frame
            for f in frames:
                parts += [{'text': f"Decoded frame timestamp {f['actual_s']:.3f} seconds relative to this media; requested sample {f['requested_s']}s."},
                          {'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(f['jpeg']).decode()}}]
        parts.append({'text': prompt})
        schema = batch_schema(times)
        receipt = dict(mode='batch', cond=cond, video_id=video['video_id'], batch_id=b, times=times, started_utc=now(), runner=ctx['runner'],
                       prompt_version=ctx['batch_version'], prompt_sha256=sha256(prompt.encode()), policy_version=POLICY_VERSION,
                       image_layout=ctx['batch_layout'], carried_labels=list(labels), previous_label=previous,
                       frames=[dict(requested_s=f['requested_s'], actual_s=f['actual_s'], eof_fallback=f['eof'], jpeg_sha256=sha256(f['jpeg'])) for f in frames],
                       sheets_sha256=[sha256(s) for s in sheets] if sheets else None, attempts=[])
        base = dict(video_id=video['video_id'], batch_id=b, model_requested=MODEL, thinking=THINKING, temperature=TEMPERATURE,
                    prompt_version=ctx['batch_version'], runner=ctx['runner'])
        if ctx['dry']:
            receipt.update(status='dry', prompt=prompt, schema=schema)
            cid = 'dry-' + uuid.uuid4().hex[:10]
            new = [dict(base, t_s=t, label=f'dry-{b}', description='', label_norm=f'dry-{b}', status='dry', call_id=cid) for t in times]
        else:
            res, parsed, err = call(ctx['key'], parts, schema, batch_validate(times), receipt)
            u = (res or {}).get('usageMetadata') or {}
            tok = dict(prompt_tokens=u.get('promptTokenCount', ''), output_tokens=(u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0) if u else '')
            cid = (res or {}).get('responseId', '') or 'call-' + uuid.uuid4().hex[:10]
            rep = (res or {}).get('modelVersion', '')
            if err:
                receipt.update(status='failed', error=err)
                new = [dict(base, t_s=t, label='', description='', label_norm='', status='failed', model_reported=rep, call_id=cid,
                            **(tok if i == 0 else {})) for i, t in enumerate(times)]
            else:
                receipt.update(status='ok')
                new = [dict(base, t_s=f['t_s'], label=f['label'].strip(), description=f.get('description', '').strip(), label_norm=label_norm(f['label']),
                            status='ok', model_reported=rep, call_id=cid, **(tok if i == 0 else {})) for i, f in enumerate(parsed['frames'])]
        with open(receipts, 'a', encoding='utf-8') as f:
            f.write(json.dumps(receipt, ensure_ascii=False) + '\n')
        ctx['add_tokens'](usage_of(receipt))
        rows[b] = new
        write_rows(out_csv, BATCH_COLS, [r for k2 in sorted(rows) for r in rows[k2]])
        carry(new)
        ctx['log'](f"{video['video_id']} {cond} batch {b} ({len(times)} frames): {new[0]['status']}, labels so far {len(labels)}, tokens {usage_of(receipt)}"
                   + (f" | {receipt.get('error')}" if receipt.get('error') else ''))


# ---- main ----
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', required=True, help='run id, e.g. 20261027_pilot or 20261027_v1')
    ap.add_argument('--runner', required=True, help='person running this; selects owner rows in inputs/videos.csv')
    ap.add_argument('--mode', required=True, choices=['control', 'batch'])
    ap.add_argument('--cond', help='batch condition id (full_s1batch, m2_n8_b0, ...)')
    ap.add_argument('--videos', help='comma-separated video ids; default every video owned by the runner')
    ap.add_argument('--selections', help='directory holding <cond>/<video_id>.csv (default runs/<run>/selections)')
    ap.add_argument('--prompt', default='s3_batch_v2', help='batch prompt version (file in prompts/); s3_batch_v1 = single frames')
    ap.add_argument('--repeat', action='store_true', help='reproducibility re-read: write under reads/<run>/repeat/')
    ap.add_argument('--max-tokens', type=int, help='required for real reads: stop before tokens recorded for this run reach it')
    ap.add_argument('--limit', type=int, help='read at most this many windows or batches per video (smoke tests)')
    ap.add_argument('--not-mine-ok', action='store_true', help='allow videos owned by someone else (joint pilot only; recorded)')
    ap.add_argument('--dry', action='store_true', help='no API key, no model call; writes reads/dry_<run>/')
    a = ap.parse_args()
    if a.mode == 'batch' and not a.cond:
        sys.exit('--cond is required for --mode batch')
    if a.mode == 'control' and a.cond not in (None, 'control'):
        sys.exit('--mode control takes no --cond')
    if not a.dry and not a.max_tokens:
        sys.exit('--max-tokens is required for real reads (a deliberate cap per command)')

    videos = load_videos(ids=[v.replace('sha256-', '')[:12] for v in a.videos.split(',')]) if a.videos else load_videos(owner=a.runner)
    if a.videos and len(videos) != len(set(a.videos.split(','))):
        sys.exit('some --videos are not in inputs/videos.csv')
    if not videos:
        sys.exit(f'no video to read (owner {a.runner!r})')
    others = [v['video_id'] for v in videos if v['owner'] != a.runner]
    if others and not a.not_mine_ok:
        sys.exit(f'{others} belong to another owner (A2: read only your own videos; --not-mine-ok for the joint pilot)')
    batch_prompt = (HERE / 'prompts' / f'{a.prompt}.txt').read_text(encoding='utf-8') if a.mode == 'batch' else None
    layout = 'frames' if a.prompt == 's3_batch_v1' else 'sheets'  # v1 sent single frames; v2+ send two-frame contact sheets
    root = HERE / 'reads' / (('dry_' if a.dry else '') + a.run)
    sel_dir = Path(a.selections) if a.selections else HERE / 'runs' / a.run / 'selections'
    sel_dir = sel_dir if sel_dir.is_absolute() else (HERE / sel_dir if (HERE / sel_dir).exists() else ROOT / sel_dir)

    used = 0  # this runner's own receipts only: teammates' reads may share the run folder after a merge
    if root.is_dir():
        for rf in root.rglob('*.receipts.jsonl'):
            for l in rf.read_text(encoding='utf-8').splitlines():
                if l and (r := json.loads(l)).get('runner') == a.runner:
                    used += usage_of(r)
    state = dict(tokens=used)
    cap = a.max_tokens or 10**12
    reserve = 60000  # one large batch (34 frames) is not yet counted while it is in flight

    proto_dir = root if a.dry else HERE / 'runs' / a.run
    proto_dir.mkdir(parents=True, exist_ok=True)
    proto_file = proto_dir / f'protocol_{a.runner}.json'
    proto = json.loads(proto_file.read_text(encoding='utf-8')) if proto_file.is_file() else dict(jira='S15P31E109-185', design='S15P31E109-197', reads=[])
    git = lambda *x: subprocess.run(['git', *x], cwd=HERE, capture_output=True, text=True).stdout.strip()
    rec = dict(started_utc=now(), runner=a.runner, mode=a.mode, cond=a.cond or 'control', command=' '.join(['python', *sys.argv]),
               code_commit=git('rev-parse', 'HEAD'), code_dirty=bool(git('status', '--porcelain', '--', 'read.py', 'common.py', 'config.yaml', 'prompts')),
               read_py_sha256=sha256(Path(__file__).read_bytes()), config_sha256=sha256((HERE / 'config.yaml').read_bytes()),
               policy_version=POLICY_VERSION, policy_sha256=sha256(PROMPT_POLICY.encode()), font_sha256=sha256(FONT_PATH.read_bytes()),
               prompt_version=CONTROL_PROMPT_VERSION if a.mode == 'control' else a.prompt,
               prompt_file_sha256=sha256(batch_prompt.encode()) if batch_prompt else None,
               batch_image_layout=layout if a.mode == 'batch' else None,
               selections_dir=str(sel_dir.relative_to(ROOT)) if a.mode == 'batch' else None,
               videos=[v['video_id'] for v in videos], not_mine_ok=bool(others), model=MODEL, thinking=THINKING, temperature=TEMPERATURE,
               batch_max_frames=BATCH_MAX, control_window=dict(core_s=CORE_S, context_s=CONTEXT_S), limit=a.limit,
               max_tokens=a.max_tokens, tokens_before=used, repeat=a.repeat)
    proto['reads'].append(rec)
    save = lambda: proto_file.write_text(json.dumps(proto, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    save()

    def stop():
        if state['tokens'] + reserve >= cap:
            state['stopped'] = f"token cap {cap} reached (recorded {state['tokens']})"
            return True
        return False

    def add_tokens(n):
        state['tokens'] += n

    ctx = dict(root=root, dry=a.dry, ok='dry' if a.dry else 'ok', key=None if a.dry else api_key(), runner=a.runner, offset=0.0,
               limit=a.limit, selections=sel_dir, batch_prompt=batch_prompt, batch_version=a.prompt, batch_layout=layout,
               repeat_dir='repeat' if a.repeat else '',
               stop=stop, add_tokens=add_tokens, log=lambda m: print(m, flush=True))
    print(f"{a.mode} {a.cond or ''} run {a.run}: {len(videos)} video(s), tokens recorded for this run {used}" + (f' / cap {a.max_tokens}' if a.max_tokens else ''), flush=True)
    for v in videos:
        run_control(v, ctx) if a.mode == 'control' else run_batch(v, a.cond, ctx)
        if state.get('stopped'):
            break
    rec.update(finished_utc=now(), stopped=state.get('stopped'), tokens_after=state['tokens'])
    save()
    print(f"done: tokens for this run {state['tokens']}" + (f" | {state['stopped']}" if state.get('stopped') else ''))


if __name__ == '__main__':
    main()
