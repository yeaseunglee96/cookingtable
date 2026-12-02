"""AI100 remaining-original relabel, split across three people, no deadline.

Wraps continuation_runner (unchanged) with a per-person ROOT so the until1740
deadline protocol is never reused. Each person writes only runs/ai100-rest-v1/<P>/.
No fresh model, direct API, automatic resend or review-flag change.
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
RUN = HERE / 'runs/ai100-rest-v1'
PEOPLE = ('P1', 'P2', 'P3')
# String comparison in continuation_runner.submit; the run stops by STOP file instead of a clock.
NO_DEADLINE = '9999-12-31T00:00:00+00:00'


def person_root(person):
    assert person in PEOPLE, person
    return RUN / person


def load_runner(person):
    import continuation_runner as p
    p.ROOT = person_root(person)
    return p


def resolve_media(base, row, inventory):
    """Exact-OID media on this PC: packaged file, LFS object store, then recorded path."""
    digest = row['clip_sha256']
    common = Path(subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], cwd=base.REPO, text=True).strip())
    if not common.is_absolute():
        common = base.REPO / common
    candidates = [base.REPO / row['video_path'], common / 'lfs/objects' / digest[:2] / digest[2:4] / digest]
    recorded = (inventory.get(digest) or {}).get('usable_media') or {}
    if recorded.get('path'):
        candidates.append(Path(recorded['path']))
    for path in candidates:
        # LFS pointers are ~130 bytes; hash check below is the real guard.
        if path.is_file() and path.stat().st_size > 1024 and base.sha(path) == digest:
            return path.as_posix()
    raise FileNotFoundError(f'No verified media for {digest}; git lfs pull this clip first')


def freeze(draft):
    """Freeze the shared assignment once from the coordination draft."""
    import run as base
    target = RUN / 'assignment.json'
    assert not target.exists(), 'Assignment already frozen; write a new version instead of editing'
    value = base.read(draft)
    value['_meta'] = {**value.get('_meta', {}), 'frozen_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'draft_sha256': base.sha(draft), 'jira': 'S15P31E109-193', 'human_reviewed': False,
        'manifest_sha256': base.sha(base.REPO / 'data/ai_training_100_20261021/manifest.json')}
    base.dump(target, value)
    print(json.dumps({p: len(value[p]) for p in PEOPLE}))


def prepare(person, sessions):
    import run as base
    p = load_runner(person)
    root = person_root(person)
    assert not (root / 'protocol.json').exists(), 'Person run already prepared'
    plan = base.read(RUN / 'assignment.json')
    audit = base.REPO / 'experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs'
    if not audit.exists():
        audit = p.AUDIT
    rows = {r['clip_sha256']: r for r in base.read(audit / 'allocation_v2/allocation.json')}
    inventory = {r['clip_sha256']: r for r in base.read(audit / 'input_audit_v1/clips.json')}
    keys = ['clip_sha256', 'original_sha256', 'source_key', 'source_group', 'duration_s', 'original_time_offset_s',
            'original_keep', 'crop_xywh', 'labels_path', 'project_path', 'labels_sha256', 'project_sha256', 'allocation', 'exposure']
    originals = []
    for ordinal, item in enumerate(plan[person], 1):
        clips = []
        for planned in item['clips']:
            row = rows[planned['clip_sha256']]
            assert row['allocation'] != 'test', 'Sealed test originals are excluded by user decision'
            c = {k: row[k] for k in keys}
            c.update(media_absolute_path=resolve_media(base, row, inventory), human_reviewed=False,
                     sample_count=math.ceil(c['duration_s']), chunks=math.ceil(math.ceil(c['duration_s']) / p.CHUNK),
                     prior_state=planned['prior_state'])
            clips.append(c)
        originals.append({'ordinal': ordinal, 'original_sha256': item['original_sha256'],
                          'duration_s': sum(c['duration_s'] for c in clips), 'clips': clips})
    base.dump(root / 'selection.json', {'created_at': p.now(), 'person': person, 'originals': originals,
        'clips': sum(len(o['clips']) for o in originals), 'images': sum(c['sample_count'] for o in originals for c in o['clips']),
        'requests': sum(c['chunks'] for o in originals for c in o['clips']), 'assignment_sha256': base.sha(RUN / 'assignment.json')})
    workers, route = {}, {}
    for n, sid in enumerate(sessions):
        s = base.read(Path.home() / '.axmap/bridge/sessions' / f'{sid}.json')
        assert s['provider'] == 'agy' and s['transport'] == 'console', sid
        workers[f'c{n}'] = {'session_id': sid, 'pid': s['pid'], 'started_at': s['startedAt'],
                            'conversation_id': s.get('conversationId'), 'original_ordinals': [], 'new_model_processes': 0}
    for o in originals:
        key = f'c{(o["ordinal"] - 1) % len(workers)}'
        workers[key]['original_ordinals'].append(o['ordinal'])
        for c in o['clips']:
            route[c['clip_sha256']] = key
    base.dump(root / 'parallel-assignment.json', {'at': p.now(), 'workers': workers, 'clip_to_worker': route,
        'policy': 'Round-robin over short-first order; one original fixed to one console; no in-flight migration.'})
    base.dump(root / 'protocol.json', {'created_at': p.now(), 'jira': 'S15P31E109-193', 'person': person,
        'user_authorization': '2026-10-28 coordination lane C: continue AI100 relabel on user-opened AGY consoles; scope-deviation clips re-read; test excluded.',
        'last_dispatch_utc': NO_DEADLINE, 'stop_policy': f'Create {root.as_posix()}/STOP to stop new dispatch; in-flight request is still collected. Never resend.',
        'runner_sha256': base.sha(HERE / 'continuation_runner.py'), 'controller_sha256': base.sha(Path(__file__)),
        'collector_sha256': base.sha(HERE / 'collect_deadline.py'), 'rules_sha256': base.sha(HERE / 'rules.md'),
        'selection_sha256': base.sha(root / 'selection.json'),
        'frames_policy': 'Unchanged continuation_runner.prepare: 1fps, original PTS, core32+overlap2, <=16 images per batch.',
        'scope_policy': 'read_file of supplied input/images only; other reads rejected and worker stops. No reviewed flags changed.',
        'actual_model': None, 'usage': None, 'billed_cost': None, 'new_model_processes': 0, 'direct_api_calls': 0,
        'human_reviewed': False, 'no_recipe_merging': True, 'no_training_or_evaluation': True})
    print(json.dumps({'person': person, 'originals': len(originals), 'consoles': len(workers),
                      'images': sum(c['sample_count'] for o in originals for c in o['clips'])}))


def progress(person):
    import run as base
    p = load_runner(person)
    root = person_root(person)
    selection = base.read(root / 'selection.json')
    originals = clips = requests = images = 0
    current = []
    for o in selection['originals']:
        complete = True
        for c in o['clips']:
            n = 0
            for i in range(c['chunks']):
                folder = root / 'clips' / c['clip_sha256'] / 'chunks' / f'{i:03d}'
                if (folder / 'validated.json').exists():
                    n += 1; requests += 1; images += len(base.read(folder / 'input.json')['core_samples'])
            clips += n == c['chunks']; complete &= n == c['chunks']
        originals += complete
    for path in (root / 'worker-state').glob('*.json'):
        s = base.read(path)
        current.append({k: s.get(k) for k in ['worker', 'status', 'active_clip', 'active_chunk', 'active_request_id', 'error']})
    result = {'at': p.now(), 'person': person, 'completed_originals': originals, 'total_originals': len(selection['originals']),
              'completed_clips': clips, 'total_clips': selection['clips'], 'completed_requests': requests,
              'total_requests': selection['requests'], 'completed_images': images, 'total_images': selection['images'],
              'workers': current, 'stop_file': (root / 'STOP').exists()}
    p.write(root / 'progress.json', result)
    return result


def worker(person):
    import run as base
    p = load_runner(person)
    root = person_root(person)
    p.configure_worker()
    protocol = base.read(root / 'protocol.json')
    assert base.sha(Path(__file__)) == protocol['controller_sha256']
    assert base.sha(HERE / 'collect_deadline.py') == protocol['collector_sha256']
    stop = lambda: (root / 'STOP').exists()
    try:
        for c in p.assigned_clips():
            if stop():
                break
            p.worker_state(status='preparing', active_clip=c['clip_sha256'], active_request_id=None)
            p.prepare(c)
            receipt = p.clip_root(c) / 'preparation-receipt.json'
            if not receipt.exists():
                base.dump(receipt, {'at': p.now(), 'frames_manifest_sha256': base.sha(p.clip_root(c) / 'frames.json'),
                                    'media_sha256': c['clip_sha256'], 'human_reviewed': False})
            for i in range(c['chunks']):
                folder = p.clip_root(c) / 'chunks' / f'{i:03d}'
                if (folder / 'validated.json').exists():
                    continue
                if not folder.exists():
                    if stop():
                        break
                    p.submit(c, i)
                assert (folder / 'dispatch.json').exists(), 'Intent without receipt; manual recovery, no resend'
                p.worker_state(status='running', active_request_id=base.read(folder / 'dispatch.json')['id'],
                               active_clip=c['clip_sha256'], active_chunk=i)
                while not (folder / 'validated.json').exists():
                    p.collect(c, i)
                    if not (folder / 'validated.json').exists():
                        time.sleep(8)
                p.worker_state(status='ready', active_request_id=None)
            else:
                continue
            break
        p.worker_state(status='stopped_by_file' if stop() else 'assigned_complete', active_request_id=None)
    except BaseException as e:
        p.worker_state(status='failed', error=type(e).__name__ + ': ' + str(e))
        raise


def coordinator(person):
    import run as base
    root = person_root(person)
    children = []
    for key in base.read(root / 'parallel-assignment.json')['workers']:
        folder = root / 'worker-logs'; folder.mkdir(exist_ok=True)
        stream = (folder / f'{key}.log').open('ab')
        child = subprocess.Popen([sys.executable, '-u', str(Path(__file__)), 'worker', '--person', person], cwd=base.REPO,
            env=dict(os.environ, PILOT20_WORKER=key, PYTHONIOENCODING='utf-8'), stdout=stream, stderr=subprocess.STDOUT,
            creationflags=base.CREATE_NO_WINDOW)
        stream.close(); children.append(child)
    base.dump(root / f'coordinator-{int(time.time())}.json', {'pid': os.getpid(), 'children': [c.pid for c in children]})
    while not all(c.poll() is not None for c in children):
        progress(person); time.sleep(15)
    print('AI100_REST_STOPPED', json.dumps(progress(person), ensure_ascii=False), flush=True)


def quarantine(person, clip, chunk):
    """Move a rejected chunk aside so the next run sends it once more; evidence is kept, never deleted."""
    import run as base
    folder = person_root(person) / 'clips' / clip / 'chunks' / f'{chunk:03d}'
    assert folder.exists() and not (folder / 'validated.json').exists(), 'Only unvalidated chunks can be quarantined'
    dispatch = base.read(folder / 'dispatch.json') if (folder / 'dispatch.json').exists() else None
    if dispatch:
        state = base.bridge('result', dispatch['id'], '--wait-ms', '1000')['state']
        assert state == 'completed', f'Request {dispatch["id"]} is {state}; wait or check ax_result, never resend'
    rejected = folder.parent.parent / 'rejected'
    n = 1
    while (rejected / f'chunk{chunk:03d}-attempt{n}').exists():
        n += 1
    rejected.mkdir(exist_ok=True)
    shutil.move(str(folder), str(rejected / f'chunk{chunk:03d}-attempt{n}'))
    print(json.dumps({'quarantined': f'chunk{chunk:03d}-attempt{n}', 'request_id': dispatch and dispatch['id']}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['freeze', 'prepare', 'run', 'worker', 'progress', 'quarantine'])
    ap.add_argument('--person', choices=PEOPLE)
    ap.add_argument('--draft', type=Path)
    ap.add_argument('--session', action='append', default=[], help='agy console session UUID; repeat for more consoles')
    ap.add_argument('--clip'); ap.add_argument('--chunk', type=int)
    a = ap.parse_args()
    if a.action == 'freeze': freeze(a.draft)
    elif a.action == 'prepare': prepare(a.person, a.session)
    elif a.action == 'run': coordinator(a.person)
    elif a.action == 'worker': worker(a.person)
    elif a.action == 'progress': print(json.dumps(progress(a.person), ensure_ascii=False, indent=1))
    else: quarantine(a.person, a.clip, a.chunk)
