"""AI100 remaining-original relabel v2: headless agy, one fresh session per clip.

Why v2 (2026-10-28): in v1 the user's console agy (--dangerously-skip-permissions)
searched its own transcript with shell commands twice after three clips had piled
up in one conversation, including the previous clip's OID (new-clip reset broken).
v2 starts headless `agy --input-format stream-json` per clip with --sandbox and no permission
skip, keeps context only inside one clip, and ends the process when the clip ends.
Input/manifest, rules, validator and image-receipt checks are the v1 ones.
No direct API, automatic resend or review-flag change.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import continuation_runner as p  # noqa: E402  (validate, CHUNK, OVERLAP, COLUMNS, prepare)
import run as base  # noqa: E402
from collect_deadline import verify_reads  # noqa: E402

V1 = HERE / 'runs/ai100-rest-v1'
RUN = HERE / 'runs/ai100-rest-v2'
MODEL = 'gemini-3.8-flash-medium'  # same model/thinking preference as the v1 console observations
BRAIN = Path.home() / '.gemini/antigravity-cli/brain'
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
# 'clip': one agy session per clip (default). 'chunk': fresh session per chunk; context only via input.json
# handoff+overlap. Measured 2026-10-28: 3rd turn in a clip session cost 2-3x tokens and skipped images.
SESSION_SCOPE = os.environ.get('AI100_SESSION_SCOPE', 'clip')


def now(): return datetime.now(timezone.utc).isoformat()


def root(person): return RUN / person


def clip_root(person, clip): return root(person) / 'clips' / clip


def stop(person): return (root(person) / 'STOP').exists()


class Session:
    """One headless agy process for one clip. Turns are strictly sequential."""

    def __init__(self, person, clip, log_dir):
        self.cmd = ['agy', '--input-format', 'stream-json', '--output-format', 'stream-json',
                    '--disable-slash-commands', '--sandbox', '--model', MODEL]
        log_dir.mkdir(parents=True, exist_ok=True)
        self.raw = (log_dir / f'agy-stream-{int(time.time())}.jsonl').open('ab')
        self.proc = subprocess.Popen(self.cmd, cwd=base.REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW)
        self.events = []; self.cond = threading.Condition(); self.conversation = None
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.raw.write(line); self.raw.flush()
            try: m = json.loads(line)
            except ValueError: continue
            with self.cond:
                if m.get('event') == 'init': self.conversation = m.get('conversation_id')
                self.events.append(m); self.cond.notify_all()
        with self.cond:
            self.events.append({'event': 'eof'}); self.cond.notify_all()

    def turn(self, prompt, timeout=1800):
        with self.cond:
            start = len(self.events)
        self.proc.stdin.write((json.dumps({'event': 'user', 'message': {'content': prompt}}, ensure_ascii=False) + '\n').encode('utf8'))
        self.proc.stdin.flush()
        deadline = time.time() + timeout
        with self.cond:
            while True:
                for m in self.events[start:]:
                    if m.get('event') in ('result', 'eof'): return m
                left = deadline - time.time()
                if left <= 0: return {'event': 'timeout'}
                self.cond.wait(min(left, 30))

    def close(self):
        try: self.proc.stdin.close()
        except OSError: pass
        try: self.proc.wait(timeout=60)
        except subprocess.TimeoutExpired: self.proc.kill()
        self.raw.close()
        return self.proc.returncode


def build_input(person, c, index):
    """Same manifest as continuation_runner.submit; previous chunk read from v2 or carried v1 copy."""
    folder = clip_root(person, c['clip_sha256']) / 'chunks' / f'{index:03d}'
    jobs = base.read(clip_root(person, c['clip_sha256']) / 'frames.json')['jobs']
    start = index * p.CHUNK; end = min(start + p.CHUNK, len(jobs))
    previous = base.read(folder.parent / f'{index-1:03d}' / 'validated.json') if index else None
    overlap = [{k: o[k] for k in p.COLUMNS + ['action']} for o in previous['observations'][-p.OVERLAP:]] if previous else []
    chosen = jobs[max(0, start - p.OVERLAP):end]
    for j in chosen: assert base.sha(j['image_absolute_path']) == j['frame_sha256']
    manifest = {'schema_version': 'context-observable-input-v4', 'video_sha256': c['clip_sha256'], 'chunk_index': index,
        'new_clip_reset': index == 0, 'duration_s': c['duration_s'], 'sampling_fps': 1,
        'core_samples': list(range(start, end)), 'overlap_samples': [o['sample_index'] for o in overlap],
        'previous_overlap': overlap, 'previous_handoff': previous['handoff'] if previous else None,
        'previous_max_occurrence': previous['handoff']['last_occurrence_id'] if previous and previous['handoff']['last_occurrence_id'] is not None else 0,
        'rules': (HERE / 'rules.md').read_text('utf8'), 'jobs': chosen}
    schema = {'schema_version': 'context-observable-runs-v4', 'video_sha256': c['clip_sha256'], 'chunk_index': index,
        'observation_columns': p.RUN_COLUMNS,
        'observations': [['first_sample inclusive integer', 'last_sample inclusive integer', 'English broad stage', 'stable concrete phase or idle/uncertain',
            'stable visible object appearance or null', 'visible source or null', 'visible target or null',
            'observed|uncertain|not_visible', 'positive increasing occurrence_id for observed non-idle action; otherwise null',
            'short English visible evidence, maximum8words']],
        'events': [],
        'overlap_disagreements': [{'sample_index': 'overlap int', 'reason': 'English evidence for change; empty when unchanged'}],
        'handoff': {'last_sample_index': end - 1, 'stage': 'English', 'ongoing_phase': 'English or null',
            'last_occurrence_id': 'last assigned integer or null', 'uncertainties': ['English']}, 'actual_model': None, 'usage': None}
    manifest['required_output_schema'] = schema
    manifest['schema_instruction'] = ('Return exactly required_output_schema. Confidence is not visibility. Do not replace observation_columns or handoff names. '
        'Run rows compress only consecutive images with identical complete observation fields; every supplied sample must be covered exactly once.')
    folder.mkdir(parents=True, exist_ok=False)
    base.dump(folder / 'input.json', manifest)
    return folder, manifest, chosen, schema


def build_prompt(c, index, folder, chosen, schema, marker):
    # v1 prompt body kept; only the session line changes and the tool limit is stated first.
    return f'''{marker}
AI100 relabel v2, chunk{index} of clip{c['clip_sha256']}. Headless session dedicated to THIS CLIP ONLY.
TOOLS: use ONLY read_file on the exact paths listed below. Do NOT run shell/terminal commands, do NOT search, list or open any transcript, log, history or other file, and do not look up earlier clips. If something is unclear, mark it uncertain instead.
{'NEW CLIP: start from the rules only; there is no earlier context.' if index == 0 else 'CONTINUE THIS CLIP chronologically using the previous handoff and overlap observations inside input.json only.'}
Current v4 rule: label observable action/motion phases and EVERY observed repeated occurrence separately. Same material/source/target is NOT permission to merge. S3/S4 later decide recipe-step merging. Broad cooking stage is context only. Keep one-frame events. Do not invent unseen phases/cycles between1fps images.
FIRST read_file {(folder/'input.json').as_posix()}. Then read_file EACH listed JPEG in chronological order, all{len(chosen)}; actual image-tool receipts required. Re-read manifest before final if needed. No other files, reference labels, desired boundaries or future images. Never infer an image from name or prior context.
Issue consecutive JPEG read_file calls in batches of up to16, in chronological order. Inspect every image; explicitly re-read a supplied image if necessary. No invented tools, shell or other agents.
Use stable phase/object/source/target wording during the SAME uninterrupted action. A visible motion-phase, material, source, destination, control or repetition change starts a NEW occurrence_id. Same phase after a different phase is a different occurrence. Do not split for elapsed seconds or synonyms. If images cannot establish the phase, visibility=uncertain, phase=uncertain, occurrence_id=null. Idle/no visible action has phase=idle and null ID. Keep uncertain/not_visible observations for downstream S3/S4.
occurrence_id means ONE PHASE occurrence, not a whole repeat cycle. pick->tear->regrip each needs a distinct ID even within one cycle. Different phase rows must never share an ID.
For overlap, retain previous observation fields and occurrence IDs unless new visual evidence requires an explicit overlap_disagreements entry. Never silently rewrite. Core occurrence IDs continue from previous chunk; new clip starts1.
Return ONE compact/minified JSON exactly following required_output_schema. observations are run-length-encoded positional arrays matching observation_columns. Each row covers inclusive first_sample..last_sample ONLY when ALL observation fields are identical for those consecutive images. A changed phase/object/source/target/visibility or new repetition MUST start a separate row and occurrence where appropriate. Cover EVERY supplied sample exactly once, including overlap. Keep phrases stable and evidence at most8words, uncertainty explicit. No recipe-level consolidation. actual_model and usage null.
{json.dumps(schema)}'''


def transcript_entries(conversation):
    log = BRAIN / conversation / '.system_generated/logs/transcript_full.jsonl'
    return log, [json.loads(l) for l in log.read_text('utf8').splitlines() if l.strip()]


def collect(person, c, index, folder, manifest, conversation, marker, result):
    """Same acceptance as v1 collector: public final JSON, read_file-only, exact first image reads, validator."""
    if not (folder / 'agy-result.json').exists(): base.dump(folder / 'agy-result.json', result)
    log, entries = transcript_entries(conversation)
    start = next(i for i, e in enumerate(entries) if e.get('type') == 'USER_INPUT' and marker in str(e.get('content', '')))
    selected = entries[start:]
    finals = [(i, e) for i, e in enumerate(selected) if e.get('type') == 'PLANNER_RESPONSE' and e.get('status') == 'DONE'
              and not e.get('tool_calls') and str(e.get('content', '')).strip().startswith(('{', '```'))]
    observed, failed, metadata, other_tools = [], [], [], []
    end = finals[-1][0] + 1 if finals else len(selected)
    for i, e in enumerate(selected[:end]):
        calls = e.get('tool_calls', [])
        if not calls: continue
        following = []
        for o in selected[i + 1:]:
            if o.get('type') in ('PLANNER_RESPONSE', 'USER_INPUT'): break
            if o.get('type') == 'GENERIC': following.append(o)
        for n, call in enumerate(calls):
            out = following[n] if n < len(following) else {}
            if call['name'] != 'read_file':
                other_tools.append({'step': e.get('step_index'), 'name': call['name'], 'args': call.get('args'), 'status': out.get('status')}); continue
            path = str(call.get('args', {}).get('Path', '')).strip('"')
            receipt = {'path': path, 'tool_step': e.get('step_index'), 'status': out.get('status')}
            if path.lower().endswith('.jpg'):
                (observed if out.get('status') == 'DONE' and 'Showing binary file of type image/jpeg' in str(out.get('content', '')) else failed).append(receipt)
            else:
                metadata.append(receipt)
    norm = lambda x: os.path.normcase(os.path.normpath(x))
    expected = [norm(j['image_absolute_path']) for j in manifest['jobs']]
    evidence = {'request_marker': marker, 'conversation_id': conversation, 'transcript': str(log), 'model_requested': MODEL,
        'agy_result_status': result.get('result', {}).get('status') if isinstance(result.get('result'), dict) else None,
        'actual_image_reads': observed, 'failed_image_reads': failed, 'metadata_reads': metadata,
        'non_read_file_tool_calls': other_tools, 'shell_calls': sum(1 for t in other_tools if t['name'] in ('run_command', 'shell', 'terminal')),
        'protocol_compliant': not other_tools and all(norm(m['path']) == norm(str(folder / 'input.json')) for m in metadata),
        'usage_reported': (result.get('result') or {}).get('usage') if isinstance(result.get('result'), dict) else None,
        'usage_semantics': 'agy stream-json result.usage as reported; not a bill', 'human_reviewed': False}
    # p.write overwrites atomically: the evidence is written before each check so a failure still leaves it.
    p.write(folder / 'image-tool-evidence.json', evidence)
    assert finals, 'No full public final response in transcript'
    assert evidence['protocol_compliant'], f'Out-of-scope tool/file use: {other_tools or metadata}'
    evidence['reread_count'] = verify_reads([x['path'] for x in observed], expected)
    p.write(folder / 'image-tool-evidence.json', evidence)
    raw = str(finals[-1][1]['content']).strip()
    (folder / 'full-public-response.txt').write_text(raw, encoding='utf8')
    if raw.startswith('```'):
        import re; raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw)
    value = json.loads(raw); base.dump(folder / 'raw-output.json', value)
    value['protocol_compliant'] = True; value['replacement_reference_eligible'] = False
    try: p.validate(value, manifest)
    except Exception as error:
        base.dump(folder / 'validation-error.json', {'status': 'rejected_schema', 'error': f'{type(error).__name__}: {error}', 'accepted_as_label': False})
        raise
    base.dump(folder / 'validated.json', value)
    return len(observed)


def carry_v1(person, c):
    """Copy a v1 clip's validated chunks (same frames) so v2 continues inside the clip; v1 stays untouched."""
    src, dst = V1 / person / 'clips' / c['clip_sha256'], clip_root(person, c['clip_sha256'])
    if not (src / 'frames.json').exists() or (dst / 'frames.json').exists(): return []
    dst.mkdir(parents=True, exist_ok=True)
    for name in ('frames.json', 'preparation-receipt.json'): shutil.copy2(src / name, dst / name)
    carried = []
    for i in range(c['chunks']):
        if not (src / 'chunks' / f'{i:03d}' / 'validated.json').exists(): break
        shutil.copytree(src / 'chunks' / f'{i:03d}', dst / 'chunks' / f'{i:03d}'); carried.append(i)
    base.dump(dst / 'carried-from-v1.json', {'at': now(), 'source': str(src), 'chunks': carried,
        'reason': 'v1 chunks validated before the scope stop; frames.json image paths still point at v1 frames (hash-checked)'})
    return carried


def prepare(person):
    assert not (root(person) / 'protocol.json').exists(), 'Already prepared'
    sel = base.read(V1 / person / 'selection.json')
    root(person).mkdir(parents=True, exist_ok=True)
    base.dump(root(person) / 'selection.json', {**sel, 'created_at': now(), 'copied_from': str(V1 / person / 'selection.json'),
        'copied_sha256': base.sha(V1 / person / 'selection.json')})
    base.dump(root(person) / 'protocol.json', {'created_at': now(), 'jira': 'S15P31E109-193', 'person': person,
        'user_decision': '2026-10-28 via coordination session: headless agy, fresh session per clip, --sandbox, no permission skip; trial one chunk first.',
        'agy_command': ['agy', '--input-format', 'stream-json', '--output-format', 'stream-json', '--disable-slash-commands', '--sandbox', '--model', MODEL],
        'agy_version': subprocess.run(['agy', '--version'], capture_output=True, text=True).stdout.strip(),
        'difference_from_v1': {'process': 'user console (PID15824, one long conversation) -> headless agy per clip',
            'permissions': '--dangerously-skip-permissions -> --sandbox, no skip', 'model': f'console setting not observed today -> --model {MODEL}',
            'prompt': 'session line replaced; explicit read_file-only/no transcript search sentence added first; rest identical',
            'context': 'same within-clip handoff+2-frame overlap from input.json; no cross-clip conversation',
            'collector': 'transcript parse identical in acceptance; reads agy brain transcript_full.jsonl by conversation id'},
        'rules_sha256': base.sha(HERE / 'rules.md'), 'controller_sha256': base.sha(Path(__file__)),
        'validator': 'continuation_runner.validate (unchanged)', 'actual_model': None, 'billed_cost': None,
        'direct_api_calls': 0, 'human_reviewed': False})
    print('PREPARED', person)


def process_clip(person, c, max_chunks=None):
    croot = clip_root(person, c['clip_sha256']); croot.mkdir(parents=True, exist_ok=True)
    carry_v1(person, c)
    if not (croot / 'frames.json').exists():
        p.ROOT = root(person); p.prepare(c)
        base.dump(croot / 'preparation-receipt.json', {'at': now(), 'frames_manifest_sha256': base.sha(croot / 'frames.json'),
            'media_sha256': c['clip_sha256'], 'human_reviewed': False})
    todo = [i for i in range(c['chunks']) if not (croot / 'chunks' / f'{i:03d}' / 'validated.json').exists()]
    for i in todo:
        assert not (croot / 'chunks' / f'{i:03d}').exists(), f'Chunk {i} has an unresolved attempt; inspect, never resend automatically'
    if not todo: return 0
    session = Session(person, c['clip_sha256'], croot / 'agy-logs'); sent = 0
    try:
        for i in todo:
            if stop(person) or (max_chunks is not None and sent >= max_chunks): break
            if SESSION_SCOPE == 'chunk' and sent:
                code = session.close()
                base.dump(croot / f'session-{session.conversation or "unknown"}.json', {'at': now(), 'exit_code': code, 'conversation_id': session.conversation, 'turns': 1})
                session = Session(person, c['clip_sha256'], croot / 'agy-logs')
            folder, manifest, chosen, schema = build_input(person, c, i)
            marker = f'[ai100-rest-v2 request {uuid.uuid4()}]'
            prompt = build_prompt(c, i, folder, chosen, schema, marker)
            (folder / 'prompt.txt').write_text(prompt, encoding='utf8', newline='\n')
            base.dump(folder / 'send-intent.json', {'at': now(), 'marker': marker, 'max_requests': 1,
                'prompt_sha256': base.sha(folder / 'prompt.txt'), 'input_sha256': base.sha(folder / 'input.json')})
            result = session.turn(prompt); sent += 1
            base.dump(folder / 'turn-end.json', {'at': now(), 'event': result.get('event'), 'conversation_id': session.conversation})
            status = (result.get('result') or {}).get('status') if result.get('event') == 'result' else None
            if status != 'SUCCESS':
                # Headless quota-exhaustion text has never been observed, so ANY non-success turn halts every
                # worker (weekly quota is low). The chunk stays unvalidated and is never resent automatically.
                base.dump(folder / 'agy-result.json', result)
                halt(person, {'reason': 'non-SUCCESS agy turn (possible quota)', 'clip': c['clip_sha256'], 'chunk': i,
                              'event': result.get('event'), 'status': status,
                              'error': (result.get('result') or {}).get('error') if isinstance(result.get('result'), dict) else None})
                raise RuntimeError(f'agy turn ended with {result.get("event")}/{status}; global STOP, no resend')
            reads = collect(person, c, i, folder, manifest, session.conversation, marker, result)
            print(json.dumps({'clip': c['clip_sha256'][:12], 'chunk': i, 'images': reads, 'conversation': session.conversation}), flush=True)
    finally:
        code = session.close()
        base.dump(croot / f'session-{session.conversation or "unknown"}.json', {'at': now(), 'exit_code': code, 'conversation_id': session.conversation,
                  'turns': 1 if SESSION_SCOPE == 'chunk' else sent, 'session_scope': SESSION_SCOPE})
    return sent


def recollect(person, clip, index):
    """Re-run acceptance on an already finished turn from the saved transcript; no model call."""
    sel = base.read(root(person) / 'selection.json')
    c = next(c for o in sel['originals'] for c in o['clips'] if c['clip_sha256'] == clip)
    folder = clip_root(person, clip) / 'chunks' / f'{index:03d}'
    assert not (folder / 'validated.json').exists(), 'Already validated'
    end = base.read(folder / 'turn-end.json'); assert end['event'] == 'result'
    reads = collect(person, c, index, folder, base.read(folder / 'input.json'), end['conversation_id'],
                    base.read(folder / 'send-intent.json')['marker'], base.read(folder / 'agy-result.json'))
    print(json.dumps({'clip': clip[:12], 'chunk': index, 'images': reads, 'recollected': True}))


def halt(person, info):
    path = root(person) / 'STOP'
    if not path.exists():
        base.dump(path, {'at': now(), **info})


def claim_clip(person, c, wid):
    """Atomic per-clip lock (mkdir) so two parallel sessions never take the same clip."""
    croot = clip_root(person, c['clip_sha256']); croot.mkdir(parents=True, exist_ok=True)
    try:
        (croot / '.worker-claim').mkdir()
    except FileExistsError:
        return False
    base.dump(croot / '.worker-claim' / 'owner.json', {'at': now(), 'worker': wid, 'pid': os.getpid()})
    return True


def clip_done(person, c):
    return all((clip_root(person, c['clip_sha256']) / 'chunks' / f'{i:03d}' / 'validated.json').exists() for i in range(c['chunks']))


def worker(person, wid):
    sel = base.read(root(person) / 'selection.json')
    state = root(person) / f'worker-{wid}.json'
    try:
        for o in sel['originals']:
            for c in o['clips']:
                if stop(person):
                    p.write(state, {'at': now(), 'status': 'stopped_by_file'}); return
                if clip_done(person, c) or not claim_clip(person, c, wid):
                    continue
                p.write(state, {'at': now(), 'status': 'running', 'active_clip': c['clip_sha256']})
                process_clip(person, c)
                if clip_done(person, c):
                    base.dump(clip_root(person, c['clip_sha256']) / '.worker-claim' / 'done.json', {'at': now(), 'worker': wid})
        p.write(state, {'at': now(), 'status': 'no_unclaimed_clips'})
    except BaseException as e:
        p.write(state, {'at': now(), 'status': 'failed', 'error': f'{type(e).__name__}: {e}'}); raise


def coordinator(person, n):
    assert not stop(person), 'Remove STOP only after checking why it exists'
    children = []
    for k in range(n):
        log = (root(person) / f'worker-w{k}.log').open('ab')
        children.append(subprocess.Popen([sys.executable, '-u', str(Path(__file__)), 'worker', '--person', person, '--wid', f'w{k}'],
            cwd=base.REPO, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING='utf-8'), creationflags=CREATE_NO_WINDOW))
        log.close()
        time.sleep(5)  # stagger agy start-up
    base.dump(root(person) / f'coordinator-{int(time.time())}.json', {'at': now(), 'pid': os.getpid(), 'workers': [c.pid for c in children]})
    while any(c.poll() is None for c in children):
        progress(person); time.sleep(20)
    print('AI100_REST_V2_STOPPED', json.dumps(progress(person), ensure_ascii=False), flush=True)


def progress(person):
    sel = base.read(root(person) / 'selection.json'); o_done = c_done = imgs = 0
    for o in sel['originals']:
        ok = True
        for c in o['clips']:
            n = sum((clip_root(person, c['clip_sha256']) / 'chunks' / f'{i:03d}' / 'validated.json').exists() for i in range(c['chunks']))
            imgs += sum(len(base.read(clip_root(person, c['clip_sha256']) / 'chunks' / f'{i:03d}' / 'input.json')['core_samples'])
                        for i in range(c['chunks']) if (clip_root(person, c['clip_sha256']) / 'chunks' / f'{i:03d}' / 'validated.json').exists())
            c_done += n == c['chunks']; ok &= n == c['chunks']
        o_done += ok
    r = {'at': now(), 'person': person, 'completed_originals': o_done, 'total_originals': len(sel['originals']),
         'completed_clips': c_done, 'total_clips': sel['clips'], 'completed_images': imgs, 'total_images': sel['images'], 'stop_file': stop(person)}
    p.write(root(person) / 'progress.json', r); return r


def run(person, trial):
    sel = base.read(root(person) / 'selection.json')
    state = root(person) / 'runner-state.json'
    try:
        for o in sel['originals']:
            for c in o['clips']:
                if stop(person): raise SystemExit('STOP file')
                p.write(state, {'at': now(), 'status': 'running', 'active_clip': c['clip_sha256']})
                sent = process_clip(person, c, max_chunks=1 if trial else None)
                progress(person)
                if trial and sent: p.write(state, {'at': now(), 'status': 'trial_done', 'active_clip': c['clip_sha256']}); return
        p.write(state, {'at': now(), 'status': 'assigned_complete'})
    except BaseException as e:
        p.write(state, {'at': now(), 'status': 'failed', 'error': f'{type(e).__name__}: {e}'}); progress(person); raise


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['prepare', 'run', 'parallel', 'worker', 'progress', 'recollect'])
    ap.add_argument('--workers', type=int, default=3); ap.add_argument('--wid')
    ap.add_argument('--clip'); ap.add_argument('--chunk', type=int)
    ap.add_argument('--person', choices=['P1', 'P2', 'P3'], required=True)
    ap.add_argument('--trial', action='store_true', help='send exactly one chunk, then stop')
    a = ap.parse_args()
    if a.action == 'prepare': prepare(a.person)
    elif a.action == 'run': run(a.person, a.trial)
    elif a.action == 'parallel': coordinator(a.person, a.workers)
    elif a.action == 'worker': worker(a.person, a.wid)
    elif a.action == 'recollect': recollect(a.person, a.clip, a.chunk)
    else: print(json.dumps(progress(a.person), ensure_ascii=False, indent=1))
