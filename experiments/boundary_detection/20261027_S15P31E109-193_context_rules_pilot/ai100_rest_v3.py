"""AI100 remaining-original relabel v3: fresh headless agy session per CHUNK, 3 in parallel.

Why v3 (2026-10-28, user decision): in v2 one session per clip re-fed earlier images every
turn; the 3rd turn cost 2-3x tokens and twice skipped images (rejections.json). A fresh
session per chunk read all images at ~0.1M tokens. Within-clip context now travels only
through input.json (previous handoff + 2 overlap frames); no other video's context.

Stop rules: non-SUCCESS turn (possible quota), any non-read_file tool, or any file other
than input.json/images -> STOP for every worker, no resend. Format error or missed images
-> reject that chunk only (evidence kept), retry the same chunk at most once, other
workers continue. Reuses ai100_rest_v2 for input/prompt/collector/validator.

Method v3-ledger (2026-10-28, user decision after the controlled same-chunk comparison in
runs/ai100-rest-v3/P1/controlled-compare/): input.json also carries `video_ledger` (labels used
so far in this clip with counts, ongoing stage/phase and start second, alternating phase pairs),
recomputed without a model call from this clip's validated chunks 0..k-1, plus one prompt line
to reuse ledger names. Every send records method in send-intent.json and method.json.
Token budget: before each send a worker reserves BUDGET_RESERVE tokens under a file lock and
sends only when spent + all open reservations + the new one stay within budget.json, so three
workers starting together cannot overshoot (the controlled comparison overshot by 8%).
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai100_rest_v2 as v2  # noqa: E402
import continuation_runner as p  # noqa: E402
import run as base  # noqa: E402

V2 = HERE / 'runs/ai100-rest-v2'
v2.RUN = HERE / 'runs/ai100-rest-v3'  # every v2 helper now reads/writes the v3 run
MAX_ATTEMPTS = 2  # first try + one retry of the same chunk
METHOD = 'v3-ledger'
BUDGET_RESERVE = 180_000  # per-chunk reservation; largest observed v3 chunk was 176,337 reported tokens
ASSIGNMENT = v2.RUN / 'assignment.json'
CONTROLLER_SHA256 = base.sha(Path(__file__))  # at import: the code actually running, even if the file is edited later
# Windows MAX_PATH: a P3 PC (LongPathsEnabled=0, worktree C:\Users\SSAFY\Desktop\wt_p3) hit 262 chars on
# continuation_runner.write's '<name>.<pid>.<ns>.tmp'. Folder names stay as they are (existing results keep
# working); the temp name is shortened and the longest path a run can create is checked before any send.
MAX_PATH = 259
LONGEST_SUFFIX = len('/clips/') + 64 + len('/rejected/chunk000-attempt2/image-tool-evidence.json')


def short_write(path, value):
    """continuation_runner.write with a short temp name ('.w<pid>.tmp' is shorter than every target name)."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'.w{os.getpid()}.tmp')
    temporary.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf8'))
    try:
        for attempt in range(10):
            try:
                os.replace(temporary, path); break
            except PermissionError:
                if attempt == 9: raise
                time.sleep(.01)
    finally:
        temporary.unlink(missing_ok=True)


p.write = short_write  # v2.collect and the helpers here call p.write at call time


def long_paths_enabled():
    if os.name != 'nt':
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\FileSystem') as k:
            return winreg.QueryValueEx(k, 'LongPathsEnabled')[0] == 1
    except OSError:
        return False


def longest_path(person_root):
    return len(str(Path(person_root).resolve())) + LONGEST_SUFFIX


def check_paths(person, root=None):
    n = longest_path(root or v2.root(person))
    ok = n <= MAX_PATH or long_paths_enabled()
    assert ok, (f'Longest run path would be {n} chars > {MAX_PATH} (Windows LongPathsEnabled=0). Use a worktree whose path is at '
                f'most {MAX_PATH - (n - len(str(base.REPO)))} chars (now {len(str(base.REPO))}: {base.REPO}) or enable long paths.')
    return n


def carry(person, c):
    """Copy contiguous validated chunks from v2 (which already holds the v1 carry) into v3."""
    dst = v2.clip_root(person, c['clip_sha256'])
    if (dst / 'frames.json').exists():
        return
    for prior in (V2 / person / 'clips' / c['clip_sha256'], v2.V1 / person / 'clips' / c['clip_sha256']):
        if (prior / 'frames.json').exists():
            break
    else:
        return
    dst.mkdir(parents=True, exist_ok=True)
    for name in ('frames.json', 'preparation-receipt.json'):
        shutil.copy2(prior / name, dst / name)
    carried = []
    for i in range(c['chunks']):
        src = prior / 'chunks' / f'{i:03d}'
        if not (src / 'validated.json').exists():
            break
        shutil.copytree(src, dst / 'chunks' / f'{i:03d}'); carried.append(i)
    base.dump(dst / 'carried.json', {'at': v2.now(), 'source': str(prior), 'chunks': carried})


def attempts(croot, i):
    return len(list((croot / 'rejected').glob(f'chunk{i:03d}-attempt*'))) if (croot / 'rejected').exists() else 0


def reject(person, c, i, folder, error):
    croot = v2.clip_root(person, c['clip_sha256'])
    n = attempts(croot, i) + 1
    (croot / 'rejected').mkdir(exist_ok=True)
    shutil.move(str(folder), str(croot / 'rejected' / f'chunk{i:03d}-attempt{n}'))
    log = v2.root(person) / 'rejections.json'
    rows = json.loads(log.read_text('utf8')) if log.exists() else []
    rows.append({'at': v2.now(), 'clip': c['clip_sha256'], 'chunk': i, 'attempt': n, 'error': error,
                 'accepted_as_label': False, 'evidence': f'rejected/chunk{i:03d}-attempt{n}'})
    p.write(log, rows)


def history(croot, k):
    """Core observations of this clip's validated chunks 0..k-1, chronological."""
    obs = []
    for j in range(k):
        d = croot / 'chunks' / f'{j:03d}'
        core = set(base.read(d / 'input.json')['core_samples'])
        obs += [o for o in base.read(d / 'validated.json')['observations'] if o['sample_index'] in core]
    return obs


def budget_lock(person):
    lock = v2.root(person) / '.budget-lock'
    for _ in range(600):
        try:
            lock.mkdir(); return lock
        except FileExistsError:
            time.sleep(0.5)
    raise RuntimeError(f'Budget lock held for 5 min: {lock}; inspect, never delete blindly while workers run')


def reserve(person, marker):
    """Reserve BUDGET_RESERVE tokens; False (and global STOP) when the budget would be exceeded."""
    cfg = v2.root(person) / 'budget.json'
    assert cfg.exists(), 'Set a token budget first: parallel --budget-tokens N'
    lock = budget_lock(person)
    try:
        state_file = v2.root(person) / 'budget-state.json'
        state = base.read(state_file) if state_file.exists() else {'spent_tokens': 0, 'reservations': {}}
        limit = base.read(cfg)['limit_tokens']
        if state['spent_tokens'] + sum(state['reservations'].values()) + BUDGET_RESERVE > limit:
            v2.halt(person, {'reason': 'token budget reached (pre-send check)', 'limit_tokens': limit, **state})
            return False
        state['reservations'][marker] = BUDGET_RESERVE
        p.write(state_file, state)
        return True
    finally:
        lock.rmdir()


def settle(person, marker, tokens):
    lock = budget_lock(person)
    try:
        state_file = v2.root(person) / 'budget-state.json'
        state = base.read(state_file)
        state['reservations'].pop(marker, None)
        # Missing usage is charged at the reservation, never as zero.
        state['spent_tokens'] += tokens if tokens is not None else BUDGET_RESERVE
        state['turns'] = state.get('turns', 0) + 1
        p.write(state_file, state)
    finally:
        lock.rmdir()


def classify_failure(result):
    """2026-10-28 user-approved stop rules. quota -> global STOP; invalid (400) -> this chunk only;
    anything not recognised (timeout, eof, other errors) -> global STOP, never passed through."""
    import re
    if result.get('event') != 'result':
        return 'other'
    r = result.get('result') if isinstance(result.get('result'), dict) else {'raw': result.get('result')}
    text = json.dumps({k: v for k, v in r.items() if k != 'usage'}, ensure_ascii=False)  # token counts must not look like 400/429
    if re.search(r'quota|rate.?limit|limits?\b|RESOURCE_EXHAUSTED|\b429\b', text, re.I):
        return 'quota'
    if re.search(r'INVALID_ARGUMENT|\b400\b', text):
        return 'invalid'
    return 'other'


def on_failed_turn(person, c, i, folder, result):
    """Non-SUCCESS turn: the raw reply stays in agy-result.json (moved with the folder on rejection)."""
    kind = classify_failure(result)
    raw = json.dumps(result.get('result'), ensure_ascii=False)
    (folder / 'agy-error.txt').write_text(raw, encoding='utf8')
    if kind == 'invalid':
        lock = budget_lock(person)
        try:
            log_file = v2.root(person) / 'invalid-argument-log.json'
            rows = base.read(log_file) if log_file.exists() else []
            rows.append({'at': v2.now(), 'clip': c['clip_sha256'], 'chunk': i, 'error': raw[:2000]})
            p.write(log_file, rows)
            distinct = {(r['clip'], r['chunk']) for r in rows}
        finally:
            lock.rmdir()
        if len(distinct) < 2:
            reject(person, c, i, folder, f'agy INVALID_ARGUMENT/400 (chunk-only rule): {raw[:300]}')
            return False
        v2.halt(person, {'reason': 'INVALID_ARGUMENT/400 on 2 different chunks', 'chunks': sorted(map(list, distinct)), 'clip': c['clip_sha256'], 'chunk': i})
        raise RuntimeError('INVALID_ARGUMENT on 2 different chunks; global STOP, no resend')
    v2.halt(person, {'reason': 'quota reached' if kind == 'quota' else 'unclassified non-SUCCESS agy turn',
                     'classification': kind, 'clip': c['clip_sha256'], 'chunk': i, 'event': result.get('event'),
                     'status': (result.get('result') or {}).get('status') if isinstance(result.get('result'), dict) else None})
    raise RuntimeError(f'agy turn {kind}; global STOP, no resend')


def one_chunk(person, c, i):
    """Send one chunk in a brand-new session. True when validated, None when the budget stopped it."""
    from ai100_compare import LEDGER_LINE, ledger_from  # same ledger as the controlled comparison
    croot = v2.clip_root(person, c['clip_sha256'])
    marker = f'[ai100-rest-v3 {METHOD} request {__import__("uuid").uuid4()}]'
    if not reserve(person, marker):
        return None
    folder, manifest, chosen, schema = v2.build_input(person, c, i)
    manifest['video_ledger'] = ledger_from(history(croot, i))
    p.write(folder / 'input.json', manifest)
    base.dump(folder / 'ledger-before.json', manifest['video_ledger'])
    prompt = v2.build_prompt(c, i, folder, chosen, schema, marker).replace('AI100 relabel v2,', 'AI100 relabel v3,', 1).replace(
        'Headless session dedicated to THIS CLIP ONLY.', 'Fresh headless session for THIS CHUNK ONLY.', 1).replace(
        '\nCurrent v4 rule:', '\n' + LEDGER_LINE + '\nCurrent v4 rule:', 1)
    (folder / 'prompt.txt').write_text(prompt, encoding='utf8', newline='\n')
    base.dump(folder / 'send-intent.json', {'at': v2.now(), 'marker': marker, 'method': METHOD, 'max_requests': 1, 'session_scope': 'chunk',
        'prompt_sha256': base.sha(folder / 'prompt.txt'), 'input_sha256': base.sha(folder / 'input.json')})
    session = v2.Session(person, c['clip_sha256'], croot / 'agy-logs')
    try:
        result = session.turn(prompt)
    finally:
        code = session.close()
    base.dump(folder / 'turn-end.json', {'at': v2.now(), 'event': result.get('event'), 'conversation_id': session.conversation, 'exit_code': code})
    base.dump(folder / 'agy-result.json', result)
    r = result.get('result') if isinstance(result.get('result'), dict) else {}
    settle(person, marker, (r.get('usage') or {}).get('total_tokens'))
    status = (result.get('result') or {}).get('status') if result.get('event') == 'result' else None
    if status != 'SUCCESS':
        return on_failed_turn(person, c, i, folder, result)
    try:
        v2.collect(person, c, i, folder, manifest, session.conversation, marker, result)
        core = set(manifest['core_samples'])
        new = [o for o in base.read(folder / 'validated.json')['observations'] if o['sample_index'] in core]
        base.dump(folder / 'ledger-after.json', ledger_from(history(croot, i) + new))
        base.dump(folder / 'method.json', {'method': METHOD, 'at': v2.now(), 'controller_sha256': CONTROLLER_SHA256, 'human_reviewed': False})
        return True
    except Exception as error:
        evidence = base.read(folder / 'image-tool-evidence.json') if (folder / 'image-tool-evidence.json').exists() else {}
        if evidence and not evidence.get('protocol_compliant', True):
            v2.halt(person, {'reason': 'out-of-scope tool or file', 'clip': c['clip_sha256'], 'chunk': i,
                             'non_read_file_tool_calls': evidence.get('non_read_file_tool_calls'), 'metadata_reads': evidence.get('metadata_reads')})
            raise
        reject(person, c, i, folder, f'{type(error).__name__}: {error}')
        return False


def process_clip(person, c):
    croot = v2.clip_root(person, c['clip_sha256']); croot.mkdir(parents=True, exist_ok=True)
    carry(person, c)
    if not (croot / 'frames.json').exists():
        p.ROOT = v2.root(person); p.prepare(c)
        base.dump(croot / 'preparation-receipt.json', {'at': v2.now(), 'frames_manifest_sha256': base.sha(croot / 'frames.json'),
            'media_sha256': c['clip_sha256'], 'human_reviewed': False})
    for i in range(c['chunks']):
        if (croot / 'chunks' / f'{i:03d}' / 'validated.json').exists():
            continue
        assert not (croot / 'chunks' / f'{i:03d}').exists(), f'Chunk {i} has an unresolved attempt; inspect, never resend automatically'
        while True:
            if v2.stop(person):
                return
            ok = one_chunk(person, c, i)
            if ok is None:
                return  # budget STOP already written
            if ok:
                print(json.dumps({'clip': c['clip_sha256'][:12], 'chunk': i, 'ok': True, 'method': METHOD}), flush=True)
                break
            if attempts(croot, i) >= MAX_ATTEMPTS:
                # Later chunks need this chunk's handoff, so the clip waits for a person.
                base.dump(croot / 'blocked.json', {'at': v2.now(), 'chunk': i, 'attempts': attempts(croot, i)})
                return


def worker(person, wid):
    sel = base.read(v2.root(person) / 'selection.json')
    state = v2.root(person) / f'worker-{wid}.json'
    try:
        for o in sel['originals']:
            for c in o['clips']:
                if v2.stop(person):
                    p.write(state, {'at': v2.now(), 'status': 'stopped_by_file'}); return
                croot = v2.clip_root(person, c['clip_sha256'])
                if v2.clip_done(person, c) or (croot / 'blocked.json').exists() or not v2.claim_clip(person, c, wid):
                    continue
                p.write(state, {'at': v2.now(), 'status': 'running', 'active_clip': c['clip_sha256']})
                process_clip(person, c)
                v2.progress(person)
        p.write(state, {'at': v2.now(), 'status': 'no_unclaimed_clips'})
    except BaseException as e:
        p.write(state, {'at': v2.now(), 'status': 'failed', 'error': f'{type(e).__name__}: {e}'}); raise


def alive(pid):
    if os.name == 'nt':  # os.kill(pid, 0) would terminate the process on Windows
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, creationflags=v2.CREATE_NO_WINDOW).stdout
        return str(pid) in out.split()
    try:
        os.kill(pid, 0); return True
    except OSError:
        return False


def release_stale_claims(person):
    """A restarted coordinator must not skip clips whose claim was left by a finished worker."""
    for claim in v2.root(person).glob('clips/*/.worker-claim'):
        owner = claim / 'owner.json'
        info = base.read(owner) if owner.exists() else {}
        if info.get('pid') and alive(info['pid']):
            raise RuntimeError(f'Worker {info} still runs for {claim.parent.name}; stop it before restarting')
        base.dump(claim.parent / f'stale-claim-{int(time.time())}.json', {'at': v2.now(), 'owner': info})
        if owner.exists(): owner.unlink()
        claim.rmdir()


def coordinator(person, n, budget_tokens):
    assert not v2.stop(person), 'Rename STOP to a record file only after checking why it exists'
    assert (v2.root(person) / 'protocol.json').exists(), 'Run prepare first'
    check_paths(person)
    release_stale_claims(person)
    if budget_tokens:
        base.dump(v2.root(person) / f'budget-set-{int(time.time())}.json', {'at': v2.now(), 'limit_tokens': budget_tokens})
        p.write(v2.root(person) / 'budget.json', {'at': v2.now(), 'limit_tokens': budget_tokens,
            'reserve_per_chunk': BUDGET_RESERVE, 'semantics': 'agy-reported total_tokens, not a bill'})
    assert (v2.root(person) / 'budget.json').exists(), 'First run needs --budget-tokens N'
    state = v2.root(person) / 'budget-state.json'
    if state.exists() and base.read(state)['reservations']:
        # Reservations left by killed workers would block sends; they never settled a turn.
        s = base.read(state); base.dump(v2.root(person) / f'budget-stale-{int(time.time())}.json', s)
        s['reservations'] = {}; p.write(state, s)
    children = []
    for k in range(n):
        log = (v2.root(person) / f'worker-w{k}.log').open('ab')
        children.append(subprocess.Popen([sys.executable, '-u', str(Path(__file__)), 'worker', '--person', person, '--wid', f'w{k}'],
            cwd=base.REPO, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING='utf-8'), creationflags=v2.CREATE_NO_WINDOW))
        log.close(); time.sleep(5)
    base.dump(v2.root(person) / f'coordinator-{int(time.time())}.json', {'at': v2.now(), 'pid': os.getpid(), 'workers': [c.pid for c in children]})
    while any(c.poll() is None for c in children):
        v2.progress(person); time.sleep(20)
    print('AI100_REST_V3_STOPPED', json.dumps(v2.progress(person), ensure_ascii=False), flush=True)


def selection_from_assignment(person, assignment=None):
    """One person's clips from an assignment file (default v2): exact OIDs, media verified by SHA-256 on this PC."""
    import math
    from ai100_rest import resolve_media
    plan = base.read(assignment or ASSIGNMENT)
    audit = base.REPO / 'experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs'
    rows = {r['clip_sha256']: r for r in base.read(audit / 'allocation_v2/allocation.json')}
    inventory = {r['clip_sha256']: r for r in base.read(audit / 'input_audit_v1/clips.json')}
    keys = ['clip_sha256', 'original_sha256', 'source_key', 'source_group', 'duration_s', 'original_time_offset_s',
            'original_keep', 'crop_xywh', 'labels_path', 'project_path', 'labels_sha256', 'project_sha256', 'allocation', 'exposure']
    originals, missing = [], []
    for ordinal, item in enumerate(plan['people'][person]['originals'], 1):
        clips = []
        for planned in item['clips']:
            row = rows[planned['clip_sha256']]
            assert row['allocation'] != 'test', 'Sealed test originals are excluded by user decision'
            c = {k: row[k] for k in keys}
            try:
                media = resolve_media(base, row, inventory)
            except FileNotFoundError:
                missing.append(row['video_path']); media = None
            c.update(media_absolute_path=media, human_reviewed=False, sample_count=math.ceil(c['duration_s']),
                     chunks=math.ceil(math.ceil(c['duration_s']) / p.CHUNK), prior_state=planned['prior_state'])
            clips.append(c)
        originals.append({'ordinal': ordinal, 'original_sha256': item['original_sha256'],
                          'duration_s': sum(c['duration_s'] for c in clips), 'clips': clips})
    return originals, missing


def check_selection(sel):
    """selection.json shape the workers and v2.progress read: originals is a list, clips/images are counts."""
    assert isinstance(sel['originals'], list) and sel['originals'], 'selection.originals must be the list of originals'
    clips = [c for o in sel['originals'] for c in o['clips']]
    assert sel['clips'] == len(clips) and sel['images'] == sum(c['sample_count'] for c in clips)
    assert all(c['media_absolute_path'] and c['chunks'] >= 1 for c in clips)


def prepare(person, dry_run=False):
    root = v2.root(person)
    assert not (root / 'protocol.json').exists(), ('Already prepared; to redo a broken prepare, move the old files into '
                                                   'a failed-prepare-<date>/ subfolder as HANDOFF section 4 says (never delete)')
    print(json.dumps({'longest_path': check_paths(person), 'limit': MAX_PATH, 'long_paths_enabled': long_paths_enabled()}))
    originals, missing = selection_from_assignment(person)
    # Count keys must not reuse 'originals' (the list); v1/v2 readers expect clips/images/requests as counts.
    counts = {'person': person, 'original_count': len(originals), 'clips': sum(len(o['clips']) for o in originals),
              'images': sum(c['sample_count'] for o in originals for c in o['clips']),
              'requests': sum(c['chunks'] for o in originals for c in o['clips']), 'missing_media': len(missing)}
    if dry_run or missing:
        print(json.dumps(counts, ensure_ascii=False))
        if missing:
            print('Fetch these LFS files first:'); print('\n'.join(f'git lfs pull --include="{m}" --exclude=""' for m in missing))
        return
    root.mkdir(parents=True, exist_ok=True)
    base.dump(root / 'selection.json', {'created_at': v2.now(), 'person': person, 'originals': originals, **counts,
        'assignment_sha256': base.sha(ASSIGNMENT)})
    check_selection(base.read(root / 'selection.json'))
    base.dump(root / 'protocol.json', {'created_at': v2.now(), 'jira': 'S15P31E109-193', 'person': person,
        'user_decision': '2026-10-28 via coordination session: fresh headless session per chunk, 3 parallel; context only via input.json; stop rules split (global vs chunk-only)',
        'agy_command': ['agy', '--input-format', 'stream-json', '--output-format', 'stream-json', '--disable-slash-commands', '--sandbox', '--model', v2.MODEL],
        'session_scope': 'chunk', 'method': METHOD, 'parallel_workers': 3, 'max_attempts_per_chunk': MAX_ATTEMPTS,
        'budget': 'budget.json limit; BUDGET_RESERVE reserved per send under a file lock',
        'ai100_input_policy': 'docs/handoffs/20261026_S15P31E109-198_coordination_v2/ai100_input_policy.json (AI-only references authorized; not human-reviewed)',
        'difference_from_v2': 'one session per chunk instead of per clip; reject-and-retry-once for coverage/format errors instead of stopping the worker',
        'carry': 'contiguous validated chunks copied from v2 (v2 already holds v1 carry); v1/v2 left untouched',
        'controller_sha256': base.sha(Path(__file__)), 'v2_module_sha256': base.sha(HERE / 'ai100_rest_v2.py'),
        'rules_sha256': base.sha(HERE / 'rules.md'), 'validator': 'continuation_runner.validate (unchanged)',
        'actual_model': None, 'billed_cost': None, 'direct_api_calls': 0, 'human_reviewed': False})
    print('PREPARED v3', json.dumps(counts, ensure_ascii=False))


def apply_assignment(person, assignment, dry_run=False):
    """Switch a prepared person to a newer assignment version (e.g. v3 after P1's quota stop).
    Kept clips keep their results; a clip may leave the selection only if this person never touched it."""
    assignment = Path(assignment).resolve()
    root = v2.root(person)
    old = base.read(root / 'selection.json')
    originals, missing = selection_from_assignment(person, assignment)
    new_ids = {c['clip_sha256'] for o in originals for c in o['clips']}
    old_ids = {c['clip_sha256'] for o in old['originals'] for c in o['clips']}
    for clip in old_ids - new_ids:
        chunks = v2.clip_root(person, clip) / 'chunks'
        assert not (chunks.exists() and any(chunks.iterdir())), f'{clip} has work in this folder; it cannot move to another person'
    counts = {'person': person, 'original_count': len(originals), 'clips': len(new_ids),
              'images': sum(c['sample_count'] for o in originals for c in o['clips']),
              'requests': sum(c['chunks'] for o in originals for c in o['clips']), 'missing_media': len(missing),
              'added_clips': sorted(new_ids - old_ids), 'removed_clips': sorted(old_ids - new_ids)}
    print(json.dumps(counts, ensure_ascii=False))
    if missing:
        print('Fetch these LFS files first:'); print('\n'.join(f'git lfs pull --include="{m}" --exclude=""' for m in missing))
    if dry_run or missing:
        return
    assert not any((root / f'worker-{w}.json').exists() and base.read(root / f'worker-{w}.json').get('status') == 'running'
                   for w in ('w0', 'w1', 'w2', 'w3')), 'Stop the workers (STOP file) before switching the assignment'
    stamp = int(time.time())
    shutil.copy2(root / 'selection.json', root / f'selection-before-{assignment.stem}-{stamp}.json')
    p.write(root / 'selection.json', {'created_at': old['created_at'], 'updated_at': v2.now(), 'person': person, 'originals': originals,
        **{k: v for k, v in counts.items() if k not in ('added_clips', 'removed_clips')},
        'assignment_path': assignment.relative_to(HERE).as_posix(), 'assignment_sha256': base.sha(assignment)})
    check_selection(base.read(root / 'selection.json'))
    base.dump(root / f'assignment-switch-{stamp}.json', {'at': v2.now(), 'to': assignment.relative_to(HERE).as_posix(),
        'to_sha256': base.sha(assignment), **counts})


def unblock(person, clip_prefix, reason, park_unresolved=False, hold=False):
    """Retry path ONLY for rejections caused by our code (e.g. the 2026-10-28 MAX_PATH bug): renames the
    rejected attempts so they no longer count toward MAX_ATTEMPTS and moves blocked.json to a record.
    With park_unresolved, an attempt folder left by a global STOP (send-intent but no validated.json) is
    parked too, so the same chunk can be sent again; with hold, a new blocked.json keeps workers off the clip
    until a person decides (e.g. an unexplained INVALID_ARGUMENT). Nothing is deleted."""
    assert reason and len(reason) >= 10, 'Write why the rejection was our fault (--reason)'
    assert not any((v2.root(person) / f'worker-{w}.json').exists() and base.read(v2.root(person) / f'worker-{w}.json').get('status') == 'running'
                   for w in ('w0', 'w1', 'w2', 'w3')), 'Stop the workers first'
    [croot] = [d for d in (v2.root(person) / 'clips').glob(clip_prefix + '*') if d.is_dir()]
    stamp = int(time.time()); moved = []
    for d in sorted((croot / 'rejected').glob('chunk*-attempt*')) if (croot / 'rejected').exists() else []:
        target = d.with_name(f'codefault-{stamp}-{d.name}'); d.rename(target); moved.append([d.name, target.name])
    if (croot / 'blocked.json').exists():
        (croot / 'blocked.json').rename(croot / f'blocked-cleared-{stamp}.json'); moved.append(['blocked.json', f'blocked-cleared-{stamp}.json'])
    if park_unresolved:
        for d in sorted((croot / 'chunks').glob('*')) if (croot / 'chunks').exists() else []:
            if not (d / 'validated.json').exists():
                (croot / 'parked').mkdir(exist_ok=True)
                target = croot / 'parked' / f'chunk{d.name}-{stamp}'; shutil.move(str(d), str(target)); moved.append([f'chunks/{d.name}', f'parked/{target.name}'])
    if hold:
        base.dump(croot / 'blocked.json', {'at': v2.now(), 'held_for_decision': True, 'reason': reason})
    base.dump(croot / f'unblock-{stamp}.json', {'at': v2.now(), 'reason': reason, 'moved': moved, 'park_unresolved': park_unresolved, 'hold': hold,
        'note': 'records kept; the next parallel run re-sends these chunks as new attempts'})
    print(json.dumps({'clip': croot.name[:12], 'moved': moved}, ensure_ascii=False))


def test_stop_rules():
    """No model call. FAKE agy results (not an agy connection test) through on_failed_turn in a temp run."""
    import tempfile
    real, tmp = v2.RUN, Path(tempfile.mkdtemp(prefix='ai100-stoprules-'))
    v2.RUN = tmp
    def chunk(person, clip, i):
        d = v2.clip_root(person, clip) / 'chunks' / f'{i:03d}'; d.mkdir(parents=True); base.dump(d / 'agy-result.json', {}); return d
    fake = lambda status, response: {'event': 'result', 'result': {'status': status, 'response': response, 'usage': {'total_tokens': 400}}}
    out = {}
    try:
        a, b = {'clip_sha256': 'a' * 64}, {'clip_sha256': 'b' * 64}
        # 1) quota -> global STOP
        try:
            on_failed_turn('P1', a, 0, chunk('P1', a['clip_sha256'], 0), fake('ERROR', 'Individual quota reached. Please upgrade your subscription to increase your limits.')); raise AssertionError('no stop')
        except RuntimeError:
            assert v2.stop('P1') and base.read(v2.root('P1') / 'STOP')['classification'] == 'quota'
        out['quota'] = 'global STOP'
        # 2) 400 on chunk A twice (retry) -> chunk-only; then 400 on chunk B -> global STOP
        for attempt in (1, 2):
            assert on_failed_turn('P2', a, 3, chunk('P2', a['clip_sha256'], 3), fake('ERROR', 'INVALID_ARGUMENT (code 400): Request contains an invalid argument.')) is False
            assert not v2.stop('P2') and attempts(v2.clip_root('P2', a['clip_sha256']), 3) == attempt
            assert (v2.clip_root('P2', a['clip_sha256']) / 'rejected' / f'chunk003-attempt{attempt}' / 'agy-error.txt').exists()
        try:
            on_failed_turn('P2', b, 0, chunk('P2', b['clip_sha256'], 0), fake('ERROR', 'INVALID_ARGUMENT (code 400)')); raise AssertionError('no stop')
        except RuntimeError:
            assert v2.stop('P2') and len(base.read(v2.root('P2') / 'invalid-argument-log.json')) == 3
        out['invalid_argument'] = 'chunk-only twice on one chunk, global STOP on the 2nd distinct chunk'
        # 3) unclassified error and timeout -> global STOP
        for person, res in (('P3', fake('ERROR', 'INTERNAL: something broke')), ('P4', {'event': 'timeout'})):
            try:
                on_failed_turn(person, a, 0, chunk(person, a['clip_sha256'], 0), res); raise AssertionError('no stop')
            except RuntimeError:
                assert v2.stop(person) and base.read(v2.root(person) / 'STOP')['classification'] == 'other'
        out['unclassified_and_timeout'] = 'global STOP'
        real_quota = HERE / 'runs/ai100-rest-v3/P1/clips/ce76a3b5866fb401bc1ce4743cd2cb78bc04cddaf10e49dc70fee677f54b0165/quota-stopped/chunk009-20261028/agy-result.json'
        if real_quota.exists():
            assert classify_failure(base.read(real_quota)) == 'quota'; out['recorded_P1_quota_reply'] = 'quota'
        print(json.dumps({'stop_rules': 'OK', 'fake_agy_results': True, 'model_calls': 0, **out}, ensure_ascii=False))
    finally:
        v2.RUN = real
        shutil.rmtree(tmp, ignore_errors=True)


def selfcheck(person):
    """No model call: prepare into a temp run, read it back like workers/progress do, extract frames of the
    shortest clip, build chunk 0 input with the ledger and the prompt, and exercise the budget lock."""
    import tempfile
    from ai100_compare import LEDGER_LINE, ledger_from
    real, tmp = v2.RUN, Path(tempfile.mkdtemp(prefix=f'ai100-selfcheck-{person}-'))
    v2.RUN = tmp
    try:
        deep = Path('C:/' + 'd' * 80) / 'experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/runs/ai100-rest-v3' / person
        if not long_paths_enabled():
            try:
                check_paths(person, deep); raise AssertionError('path guard accepted an over-long root')
            except AssertionError as e:
                assert 'Longest run path' in str(e), e
        real_longest = longest_path(real / person)
        prepare(person)
        sel = base.read(v2.root(person) / 'selection.json'); check_selection(sel)
        v2.progress(person)
        c = min((c for o in sel['originals'] for c in o['clips']), key=lambda c: c['duration_s'])
        croot = v2.clip_root(person, c['clip_sha256']); croot.mkdir(parents=True)
        p.ROOT = v2.root(person); p.prepare(c)
        folder, manifest, chosen, schema = v2.build_input(person, c, 0)
        manifest['video_ledger'] = ledger_from(history(croot, 0))
        prompt = v2.build_prompt(c, 0, folder, chosen, schema, '[selfcheck]').replace('\nCurrent v4 rule:', '\n' + LEDGER_LINE + '\nCurrent v4 rule:', 1)
        assert LEDGER_LINE in prompt and len(chosen) == min(p.CHUNK, c['sample_count'])
        p.write(v2.root(person) / 'budget.json', {'limit_tokens': BUDGET_RESERVE})
        assert reserve(person, 'a') and (settle(person, 'a', 1000) or True)
        assert not reserve(person, 'b') and v2.stop(person), 'budget pre-check must refuse an overshooting send'
        v2.RUN = real; test_stop_rules(); v2.RUN = tmp
        print(json.dumps({'selfcheck': 'OK', 'person': person, 'clips': sel['clips'], 'images': sel['images'],
                          'checked_clip': c['clip_sha256'][:12], 'frames': len(base.read(croot / 'frames.json')['jobs']),
                          'longest_path_in_real_run': real_longest, 'path_limit': MAX_PATH, 'model_calls': 0}, ensure_ascii=False))
        assert real_longest <= MAX_PATH or long_paths_enabled(), 'real run folder is too deep; see check_paths message'
    finally:
        v2.RUN = real
        shutil.rmtree(tmp, ignore_errors=True)


def candidates(person):
    """Validated chunks NOT produced by v3-ledger (v1/v2 carry or plain v3): re-read candidates, left untouched."""
    out = []
    for clip in sorted((v2.root(person) / 'clips').glob('*')):
        for d in sorted(clip.glob('chunks/*')):
            if not (d / 'validated.json').exists() or (d / 'method.json').exists():
                continue
            intent = (d / 'send-intent.json').read_text('utf8') if (d / 'send-intent.json').exists() else ''
            method = 'v3' if 'ai100-rest-v3' in intent else 'v2' if 'ai100-rest-v2' in intent else 'v1'
            out.append({'clip_sha256': clip.name, 'chunk': int(d.name), 'method': method})
    p.write(v2.root(person) / 'reread-candidates.json', {'at': v2.now(), 'person': person, 'method_target': METHOD,
        'policy': 'existing results kept as they are; listed only, not re-read automatically', 'chunks': out,
        'by_method': {m: sum(1 for x in out if x['method'] == m) for m in ('v1', 'v2', 'v3')}})
    print(json.dumps({'person': person, 'candidates': len(out)}, ensure_ascii=False))


def summarize(folder):
    """Boundaries/min and phase mix of validated core samples (no model call)."""
    from collections import Counter
    v = base.read(folder / 'validated.json'); core = set(base.read(folder / 'input.json')['core_samples'])
    obs = [o for o in v['observations'] if o['sample_index'] in core]
    changes = sum(1 for a, b in zip(obs, obs[1:]) if (a['phase'], a['occurrence_id']) != (b['phase'], b['occurrence_id']))
    return len(obs), changes, Counter(o['phase'] for o in obs), Counter(o['visibility'] for o in obs)


def compare(person):
    from collections import Counter
    groups = {}
    for name, rootdir in (('v1_console', v2.V1 / person), ('v2_clip_session', V2 / person), ('v3_chunk_session', v2.RUN / person)):
        n = ch = 0; phases = Counter(); vis = Counter(); tokens = []; secs = []
        for f in sorted(rootdir.glob('clips/*/chunks/*/validated.json')):
            d = f.parent
            if name == 'v3_chunk_session' and 'ai100-rest-v3' not in (d / 'send-intent.json').read_text('utf8'):
                continue  # copied from v1/v2
            if name != 'v1_console' and (d.parent.parent / 'carried.json').exists() and int(d.name) in base.read(d.parent.parent / 'carried.json')['chunks']:
                continue  # copied, not produced by this run
            if name == 'v2_clip_session' and (d.parent.parent / 'carried-from-v1.json').exists() and int(d.name) in base.read(d.parent.parent / 'carried-from-v1.json')['chunks']:
                continue
            a, b, ph, vi = summarize(d); n += a; ch += b; phases.update(ph); vis.update(vi)
            r = base.read(d / 'agy-result.json').get('result', {}) if (d / 'agy-result.json').exists() else {}
            if r.get('usage'): tokens.append(r['usage']['total_tokens']); secs.append(r.get('duration_seconds'))
        groups[name] = {'core_samples': n, 'changes_per_min': round(ch / n * 60, 2) if n else None,
            'uncertain_or_not_visible_share': round((vis['uncertain'] + vis['not_visible']) / n, 3) if n else None,
            'idle_share': round(phases['idle'] / n, 3) if n else None, 'top_phases': phases.most_common(8),
            'median_tokens': sorted(tokens)[len(tokens) // 2] if tokens else None,
            'median_turn_s': round(sorted(secs)[len(secs) // 2]) if secs else None, 'chunks_with_usage': len(tokens)}
    out = {'at': v2.now(), 'person': person, 'note': 'Different clips per group; descriptive drift check only, not accuracy', 'groups': groups}
    p.write(v2.root(person) / 'comparison.json', out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['prepare', 'parallel', 'worker', 'progress', 'compare', 'candidates', 'selfcheck', 'apply-assignment', 'unblock', 'test-stop-rules'])
    ap.add_argument('--person', choices=['P1', 'P2', 'P3'], required=True)
    ap.add_argument('--workers', type=int, default=3); ap.add_argument('--wid')
    ap.add_argument('--budget-tokens', type=int); ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--assignment'); ap.add_argument('--clip'); ap.add_argument('--reason')
    ap.add_argument('--park-unresolved', action='store_true'); ap.add_argument('--hold', action='store_true')
    a = ap.parse_args()
    if a.action == 'prepare': prepare(a.person, a.dry_run)
    elif a.action == 'parallel': coordinator(a.person, a.workers, a.budget_tokens)
    elif a.action == 'candidates': candidates(a.person)
    elif a.action == 'selfcheck': selfcheck(a.person)
    elif a.action == 'test-stop-rules': test_stop_rules()
    elif a.action == 'unblock': unblock(a.person, a.clip, a.reason, a.park_unresolved, a.hold)
    elif a.action == 'apply-assignment': apply_assignment(a.person, a.assignment, a.dry_run)
    elif a.action == 'worker': worker(a.person, a.wid)
    elif a.action == 'compare': compare(a.person)
    else: print(json.dumps(v2.progress(a.person), ensure_ascii=False, indent=1))
