"""Serial existing-console bridge controller; no agy process/permission manipulation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from context_driver import ROOT, SESSION, CONVERSATION, read, dump, make_chunk, validate

WORKSPACE = ROOT.parents[5]
REPO = WORKSPACE / 'S15P31E109'
CLI = Path(os.environ['APPDATA']) / 'npm/axmap.cmd'
BRIDGE = Path.home() / '.axmap/bridge'


def bridge(*args):
    r = subprocess.run(['cmd', '/c', str(CLI), 'bridge', *args], cwd=REPO, capture_output=True,
                       text=True, encoding='utf-8', timeout=25,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return json.loads(r.stdout)


def session():
    value = read(BRIDGE / 'sessions' / f'{SESSION}.json')
    assert value['pid'] == 25144 and value['conversationId'] == CONVERSATION
    return value


def transcript(full=False):
    p = Path(session()['transcript'])
    if full:
        p = p.with_name('transcript_full.jsonl')
    # Last record may be in flight; never parse/rewrite partial source records.
    text = p.read_text(encoding='utf-8')
    lines = text.splitlines() if text.endswith('\n') else text.splitlines()[:-1]
    return p, [json.loads(line) for line in lines if line.strip()]


def persist_progress(value):
    # This is a mutable run cursor, not historical model output.
    temp = ROOT / 'progress.tmp.json'
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(ROOT / 'progress.json')


def finalize(index):
    folder = ROOT / 'chunks' / f'{index:03d}'
    if (folder / 'commit.json').exists():
        return
    context = read(folder / 'input.json')
    result = read(folder / 'validated.json')
    dispatch = read(folder / 'dispatch.json')
    p, entries = transcript(full=True)
    original_end = read(folder/'validation-result.json')['result_source']['step_index']
    selected = [e for e in entries if dispatch['baseline'] <= e.get('step_index', -1) <= original_end]
    tools, failed_reads = [], []
    for i, entry in enumerate(selected):
        calls = entry.get('tool_calls', [])
        outputs = []
        if calls:
            for candidate in selected[i+1:]:
                if candidate.get('type') in ('PLANNER_RESPONSE','USER_INPUT'):
                    break
                if candidate.get('type') == 'GENERIC':
                    outputs.append(candidate)
            assert len(outputs) == len(calls), 'Tool result count does not match calls'
        for tc, next_event in zip(calls, outputs):
            if tc.get('name') != 'read_file':
                raise ValueError('Unexpected tool beyond authorized read_file; inspect before next batch')
            name = str(tc.get('args', {}).get('Path', '')).strip('"')
            if name.lower().endswith('.jpg'):
                if next_event.get('status') == 'ERROR':
                    failed_reads.append({'tool_step':entry['step_index'],'image_path':name,
                                         'result_step':next_event['step_index'],'status':'ERROR'})
                    continue
                assert next_event.get('type') == 'GENERIC' and next_event.get('status') == 'DONE'
                assert 'Showing binary file of type image/jpeg' in next_event.get('content', '')
                tools.append({'tool_step': entry['step_index'], 'name': 'read_file', 'image_path': name,
                              'result_step': next_event['step_index'], 'binary_type': 'image/jpeg', 'media': next_event.get('media')})
    expected = [j['image_absolute_path'] for j in context['jobs']]
    assert [t['image_path'] for t in tools] == expected, 'Actual tool image order/count does not match requested frames'
    request = read(read(ROOT / 'protocol.json')['request_path'])
    rows = []
    for observed in result['observations']:
        job = request['jobs'][observed['sample_index']]
        assert hashlib.sha256(Path(job['image_absolute_path']).read_bytes()).hexdigest() == job['frame_sha256']
        rows.append({'batch_id': request['batch_id'], 'video_sha256': request['video_sha256'],
            'prompt_version': request['prompt_version'], 'sampling_fps': 1.0,
            'requested_model': request['requested_model'], 'requested_thinking_level': request['requested_thinking_level'],
            'model': None, 'thinking_level': None, 'sample_index': observed['sample_index'],
            'time_s': job['time_s'], 'frame_sha256': job['frame_sha256'], 'prompt_sha256': job['prompt_sha256'],
            'label': observed['label'], 'description': observed['description'],
            'agy_context_receipt': f'chunks/{index:03d}/context-receipt.json'})
    with (folder / 'responses.jsonl').open('x', encoding='utf-8') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    dump(folder / 'image-tool-evidence.json', {'session_id': SESSION, 'conversation_id': CONVERSATION,
        'bridge_request_id': dispatch['id'], 'records': tools, 'inspected_frames': len(tools),
        'failed_reads':failed_reads,'checkpoint_steps':[e['step_index'] for e in selected if e.get('type')=='CHECKPOINT'],
        'self_report_only': False})
    counters = [{k: e.get(k) for k in ['step_index', 'created_at', 'input_tokens', 'cache_read_tokens', 'output_tokens']}
                for e in selected if any(k in e for k in ['input_tokens', 'cache_read_tokens', 'output_tokens'])]
    dump(folder / 'usage.raw.json', {'source_transcript': str(p), 'records': counters,
        'counter_semantics': 'Original CLI fields, no summation/delta/billing claim; absent unknown. No copied per-frame call totals.',
        'provider_model': None, 'provider_thinking': None, 'billing': None})
    correction = read(folder/'repair-provenance.json') if (folder/'repair-provenance.json').exists() else None
    dump(folder / 'context-receipt.json', {'schema_version': 'robotable-agy-context-receipt-v1', 'provider': 'agy',
        'session_id': SESSION, 'conversation_id': CONVERSATION, 'pid': 25144, 'chunk_index': index,
        'bridge_request_id': dispatch['id'], 'context_cache_key': context['context_cache_key'],
        'context_summary_input_sha256': context['context_summary_sha256'],
        'context_summary_output_sha256': hashlib.sha256(result['context_summary'].encode()).hexdigest(),
        'frame_prefix_sha256': context['frame_prefix_sha256'], 'prompt_policy': context['prompt_policy'],
        'response_sha256': hashlib.sha256((folder/'responses.jsonl').read_bytes()).hexdigest(),
        'original_pts_retained': True, 'human_reviewed': False, 'native_studio_import_performed': False,
        'native_studio_limit': 'Existing importer envelope only; provider/context/PTS provenance sidecar must remain attached. Not automatically eligible for native stateless cache.',
        'actual_provider_model': None, 'actual_provider_usage': None})
    if correction:
        # Separate immutable correction receipt; original image/usage evidence remains unchanged.
        dump(folder/'context-correction-receipt.json', correction)
    dump(folder / 'commit.json', {'validated_frames': len(rows), 'at': datetime.now(timezone.utc).isoformat(),
        'response_sha256': hashlib.sha256((folder/'responses.jsonl').read_bytes()).hexdigest()})
    progress = read(ROOT / 'progress.json')
    assert progress['validated_frames'] == index * 12
    progress['validated_frames'] += len(rows)
    progress['pending_request'] = None
    progress['phase'] = 'chunk_validated'
    progress['chunks'].append({'chunk_index': index, 'request_id': dispatch['id'], 'frames': len(rows)})
    persist_progress(progress)
    print(json.dumps({'event': 'validated', 'chunk': index, 'completed_frames': progress['validated_frames'],
                      'total_frames': request['total_samples'], 'image_tool_receipts': len(tools)}), flush=True)


def run():
    assert REPO.is_dir(), REPO
    # A second queued copy must not become another controller or run.
    lock = ROOT / 'controller.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump({'pid': os.getpid(), 'task': '20261026-agy-persistent-context-1fps-labeling'}, f)
        while True:
            progress = read(ROOT / 'progress.json')
            if progress['validated_frames'] == progress['total_frames']:
                print('All chronological frames validated', flush=True)
                return
            index = progress['validated_frames'] // 12
            folder = ROOT / 'chunks' / f'{index:03d}'
            if (folder / 'validated.json').exists():
                finalize(index)
                continue
            if not (folder / 'dispatch.json').exists():
                if (ROOT / 'STOP').exists():
                    print('Stopped at user-controlled between-chunk boundary', flush=True); return
                make_chunk(index)
                state = next(s for s in bridge('status', '--json') if s['id'] == SESSION)
                if not (state.get('fullyIdle') and state.get('connection') == 'connected' and state['state'] == 'idle'):
                    raise RuntimeError('Genuine idle guard not satisfied; no prompt sent')
                session()
                pending = [x for p in (BRIDGE/'requests').glob('*.json')
                           if (x := read(p)).get('to') == SESSION and x.get('state') not in ('completed', 'failed', 'rejected')]
                assert not pending, 'Unresolved request exists; never duplicate/force input'
                dump(folder / 'idle-before-send.json', state)
                prompt = (folder/'prompt.txt').read_text(encoding='utf-8')
                r = subprocess.run(['cmd','/c',str(CLI),'bridge','send','--to',SESSION,'--wait-ms','1000'], cwd=REPO,
                    input=prompt, capture_output=True, text=True, encoding='utf-8', timeout=25,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                dump(folder / 'dispatch.raw.json', {'returncode': r.returncode, 'stdout': r.stdout, 'stderr': r.stderr})
                if r.returncode:
                    raise RuntimeError('Bridge refused send; do not force or blindly retry')
                dispatched = json.loads(r.stdout)
                dump(folder / 'dispatch.json', dispatched)
                progress['pending_request'] = dispatched['id']
                progress['phase'] = 'chunk_submitted'
                persist_progress(progress)
                print(json.dumps({'event': 'submitted', 'chunk': index, 'request_id': dispatched['id']}), flush=True)
            dispatch = read(folder / 'dispatch.json')
            while True:
                answer = bridge('result', dispatch['id'], '--wait-ms', '1000')
                if answer['state'] == 'completed':
                    if not (folder/'bridge-result.json').exists(): dump(folder/'bridge-result.json', answer)
                    p, entries = transcript(full=True)
                    # Exact original response rather than display-truncated bridge text.
                    candidates = [e for e in entries if e.get('step_index', -1) >= dispatch['baseline'] and
                                  e.get('type') == 'PLANNER_RESPONSE' and e.get('content','').strip().startswith('{')]
                    assert candidates, 'No original JSON response available'
                    raw = candidates[-1]['content']
                    json.loads(raw)  # No silent correction of generated JSON.
                    answer['result'] = raw
                    answer['result_source'] = {'kind':'original transcript_full response', 'transcript':str(p),
                        'step_index':candidates[-1]['step_index'], 'sha256':hashlib.sha256(raw.encode()).hexdigest()}
                    dump(folder/'validation-result.json', answer)
                    validate(index, folder/'validation-result.json')
                    finalize(index)
                    break
                if answer['state'] not in ('submitted', 'sending', 'unknown'):
                    raise RuntimeError('Bridge request failed; inspect preserved request before any further send')
                time.sleep(5)
    finally:
        lock.unlink()


if __name__ == '__main__':
    run()
