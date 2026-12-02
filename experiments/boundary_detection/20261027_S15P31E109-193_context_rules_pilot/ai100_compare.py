"""Controlled same-chunk comparison for the v3 drift (2026-10-28, user decision (a) + ledger variant).

Why: v3 (fresh session per chunk) showed ~+40% label changes/min vs v1/v2, but on different
clips. Here the SAME chunks already validated by v1/v2 are re-read with the byte-identical
input.json the original run received, under two conditions:
  v3        - fresh headless session, original input.json (previous handoff + 2 overlap frames)
  v3_ledger - same, plus `video_ledger` in input.json and one prompt line to reuse ledger names
The ledger before the target chunk is computed (no model call) from the source run's validated
chunks 0..k-1 of the same clip, so both conditions see the same history; the ledger after the
chunk is saved too. v1/v2 outputs are reused, never re-run. Rejections are counted, NOT retried
(token budget ~720k for 6 calls). Results go to runs/ai100-rest-v3/P1/controlled-compare/.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import threading
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai100_rest_v3 as v3  # noqa: E402  (sets v2.RUN to the v3 run)
import ai100_rest_v2 as v2  # noqa: E402
import continuation_runner as p  # noqa: E402
import run as base  # noqa: E402

OUT = HERE / 'runs/ai100-rest-v3/P1/controlled-compare'
BUDGET_TOKENS = 720_000
LEDGER_LINE = ('LEDGER: input.json has video_ledger (labels used so far in this video, ongoing stage/phase with start second, alternating phase pairs). '
               'For the SAME action reuse the existing phase name from video_ledger.label_counts exactly; introduce a new phase name only for a genuinely new action. '
               'This concerns names only; occurrence_id and repetition rules are unchanged.')
# Chosen before any send; reasons in selection.json.
TARGETS = [
    {'run': 'v1', 'root': v2.V1 / 'P1', 'clip': '358e2b6408a2', 'chunk': 8,
     'why': 'v1 console, mid-clip (chunk 8 of 10), 11.2 changes/min ~ v1 average 11.95, 7 phases, no uncertain'},
    {'run': 'v2', 'root': v3.V2 / 'P1', 'clip': 'adef4ef8b4ba', 'chunk': 5,
     'why': 'v2 clip session, mid-clip (chunk 5; v3 later continued this clip), 11.2 changes/min, 3rd v2 turn at normal 112k tokens (before the token blow-up turns)'},
    {'run': 'v2', 'root': v3.V2 / 'P1', 'clip': 'e4242272ac90', 'chunk': 1,
     'why': 'v2 clip session, continuation chunk (chunk 1, prior chunk 0 exists), 9.4 changes/min, 2nd v2 turn; third distinct clip'},
]
CONDITIONS = ('v3', 'v3_ledger')


def src_dir(t):
    clip = next((t['root'] / 'clips').glob(t['clip'] + '*'))
    return clip, clip / 'chunks' / f"{t['chunk']:03d}"


def core_obs(chunk_dir):
    core = set(base.read(chunk_dir / 'input.json')['core_samples'])
    return [o for o in base.read(chunk_dir / 'validated.json')['observations'] if o['sample_index'] in core]


def ledger_from(obs):
    """Video-level running ledger from chronological core observations (no model call)."""
    counts = {}
    prev = None
    for o in obs:
        c = counts.setdefault(o['phase'], {'occurrences': 0, 'samples': 0})
        c['samples'] += 1
        if prev is None or (prev['phase'], prev['occurrence_id']) != (o['phase'], o['occurrence_id']):
            c['occurrences'] += 1
        prev = o
    last = obs[-1] if obs else None
    def start_of(key):
        s = last['sample_index']
        for o in reversed(obs):
            if o[key] != last[key]: break
            s = o['sample_index']
        return s
    # Runs of non-idle phases in the last 60 s; A,B,A,B... with >=3 alternations is a repeating pair.
    runs = []
    for o in obs[-60:]:
        if o['phase'] in ('idle', 'uncertain'): continue
        if not runs or runs[-1][0] != o['phase']: runs.append([o['phase'], o['sample_index'], o['occurrence_id']])
    pairs = []
    k = len(runs) - 1
    while k >= 3:
        a, b = runs[k][0], runs[k - 1][0]
        j = k
        while j >= 2 and runs[j - 2][0] == runs[j][0]: j -= 1
        n = k - j + 2
        if n >= 4 and a != b:
            seg = runs[j - 1:k + 1]
            pairs.append({'phases': sorted({a, b}), 'alternations': n, 'since_s': seg[0][1],
                          'distinct_occurrence_ids': len({r[2] for r in seg}) == len(seg),
                          'note': 'pair is kept as separate phases with a new occurrence_id each time' if len({r[2] for r in seg}) == len(seg) else 'some alternations share an occurrence_id'})
            break
        k -= 1
    return {'label_counts': dict(sorted(counts.items(), key=lambda kv: -kv[1]['samples'])),
            'distinct_labels': len(counts),
            'ongoing': None if last is None else {'stage': last['stage'], 'stage_start_s': start_of('stage'),
                                                 'phase': last['phase'], 'phase_start_s': start_of('phase'),
                                                 'last_sample_index': last['sample_index']},
            'alternating_pairs': pairs, 'sampling_fps': 1,
            'provenance': 'computed from validated AI-only observations of earlier chunks; not human-reviewed'}


def history(clip_dir, k):
    obs = []
    for i in range(k):
        obs += core_obs(clip_dir / 'chunks' / f'{i:03d}')
    return obs


def prepare():
    OUT.mkdir(parents=True, exist_ok=False)
    rows = []
    for t in TARGETS:
        clip_dir, src = src_dir(t)
        hist = history(clip_dir, t['chunk'])
        for cond in CONDITIONS:
            d = OUT / cond / f"{clip_dir.name[:12]}-chunk{t['chunk']:03d}"
            d.mkdir(parents=True)
            m = base.read(src / 'input.json')
            if cond == 'v3':
                shutil.copy2(src / 'input.json', d / 'input.json')
            else:
                m['video_ledger'] = ledger_from(hist)
                base.dump(d / 'input.json', m)
                base.dump(d / 'ledger-before.json', m['video_ledger'])
            rows.append({'condition': cond, 'folder': str(d.relative_to(OUT)), 'source_run': t['run'], 'clip_sha256': clip_dir.name, 'source_clip_dir': str(clip_dir),
                         'chunk': t['chunk'], 'source_input_sha256': base.sha(src / 'input.json'), 'input_sha256': base.sha(d / 'input.json')})
    base.dump(OUT / 'selection.json', {'at': v2.now(), 'jira': 'S15P31E109-193', 'person': 'P1',
        'decision': '2026-10-28 coordination session relaying user: (a) controlled same-chunk comparison + v3 ledger variant, budget ~720k tokens',
        'targets': [{k: str(v) if isinstance(v, Path) else v for k, v in t.items()} for t in TARGETS], 'jobs': rows,
        'ledger_source': 'source run validated chunks 0..k-1 (same history for both conditions); no extra model calls for history',
        'retry_policy': 'none - a rejection is counted as an outcome', 'budget_tokens': BUDGET_TOKENS,
        'model_requested': v2.MODEL, 'controller_sha256': base.sha(Path(__file__)), 'human_reviewed': False})
    print(json.dumps(rows, indent=1))


lock = threading.Lock()
spent = {'tokens': 0}


def stopped(): return (OUT / 'STOP').exists()


def halt(info):
    with lock:
        if not stopped(): base.dump(OUT / 'STOP', {'at': v2.now(), **info})


def one(job):
    d = OUT / job['folder']
    if (d / 'send-intent.json').exists() or stopped(): return
    with lock:
        if spent['tokens'] + 120_000 > BUDGET_TOKENS + 60_000:
            base.dump(d / 'not-sent.json', {'at': v2.now(), 'reason': 'token budget', 'spent': spent['tokens']}); return
    m = base.read(d / 'input.json')
    c = {'clip_sha256': job['clip_sha256']}
    marker = f'[ai100-rest-v3 controlled-compare {job["condition"]} request {uuid.uuid4()}]'
    prompt = v2.build_prompt(c, job['chunk'], d, m['jobs'], m['required_output_schema'], marker).replace('AI100 relabel v2,', 'AI100 relabel v3,', 1).replace(
        'Headless session dedicated to THIS CLIP ONLY.', 'Fresh headless session for THIS CHUNK ONLY.', 1)
    if job['condition'] == 'v3_ledger':
        prompt = prompt.replace('\nCurrent v4 rule:', '\n' + LEDGER_LINE + '\nCurrent v4 rule:', 1)
    (d / 'prompt.txt').write_text(prompt, encoding='utf8', newline='\n')
    base.dump(d / 'send-intent.json', {'at': v2.now(), 'marker': marker, 'max_requests': 1, 'session_scope': 'chunk',
        'prompt_sha256': base.sha(d / 'prompt.txt'), 'input_sha256': base.sha(d / 'input.json')})
    s = v2.Session('P1', job['clip_sha256'], d / 'agy-logs')
    try:
        result = s.turn(prompt)
    finally:
        code = s.close()
    base.dump(d / 'turn-end.json', {'at': v2.now(), 'event': result.get('event'), 'conversation_id': s.conversation, 'exit_code': code})
    base.dump(d / 'agy-result.json', result)
    r = result.get('result') if isinstance(result.get('result'), dict) else {}
    with lock: spent['tokens'] += (r.get('usage') or {}).get('total_tokens') or 0
    if result.get('event') != 'result' or r.get('status') != 'SUCCESS':
        halt({'reason': 'non-SUCCESS agy turn (possible quota)', 'job': job['folder'], 'event': result.get('event'), 'status': r.get('status')}); return
    try:
        v2.collect('P1', c, job['chunk'], d, m, s.conversation, marker, result)
    except Exception as error:
        ev = base.read(d / 'image-tool-evidence.json') if (d / 'image-tool-evidence.json').exists() else {}
        if ev and not ev.get('protocol_compliant', True):
            halt({'reason': 'out-of-scope tool or file', 'job': job['folder'], 'non_read_file_tool_calls': ev.get('non_read_file_tool_calls'), 'metadata_reads': ev.get('metadata_reads')})
        base.dump(d / 'rejected.json', {'at': v2.now(), 'error': f'{type(error).__name__}: {error}', 'accepted_as_label': False, 'retried': False})
        return
    if job['condition'] == 'v3_ledger':
        clip_dir = Path(job['source_clip_dir'])
        core = set(m['core_samples'])
        new = [o for o in base.read(d / 'validated.json')['observations'] if o['sample_index'] in core]
        base.dump(d / 'ledger-after.json', ledger_from(history(clip_dir, job['chunk']) + new))
    print(json.dumps({'job': job['folder'], 'ok': True}), flush=True)


def run(workers):
    sel = base.read(OUT / 'selection.json')
    queue = list(sel['jobs'])
    def loop():
        while True:
            with lock:
                if not queue: return
                job = queue.pop(0)
            if stopped(): return
            one(job)
    ts = [threading.Thread(target=loop) for _ in range(workers)]
    for t in ts: t.start()
    for t in ts: t.join()
    print('CONTROLLED_COMPARE_DONE', spent, 'STOP' if stopped() else '', flush=True)


def metrics(chunk_dir, prior_names, result_file=None):
    """Descriptive metrics over core samples; tokens/time only when an agy result exists."""
    if not (chunk_dir / 'validated.json').exists():
        return {'validated': False, 'rejected': (chunk_dir / 'rejected.json').exists()}
    obs = core_obs(chunk_dir)
    n = len(obs)
    changes = sum(1 for a, b in zip(obs, obs[1:]) if (a['phase'], a['occurrence_id']) != (b['phase'], b['occurrence_id']))
    vis = Counter(o['visibility'] for o in obs)
    names = {o['phase'] for o in obs}
    rf = result_file or chunk_dir / 'agy-result.json'
    r = (base.read(rf).get('result') or {}) if rf.exists() else {}
    return {'validated': True, 'core_samples': n, 'changes_per_min': round(changes / n * 60, 2),
            'uncertain_or_not_visible_share': round((vis['uncertain'] + vis['not_visible']) / n, 3),
            'idle_share': round(sum(o['phase'] == 'idle' for o in obs) / n, 3),
            'distinct_labels': len(names), 'new_labels_vs_history': len(names - prior_names),
            'labels': sorted(names),
            'tokens': (r.get('usage') or {}).get('total_tokens'), 'turn_s': r.get('duration_seconds')}


def report():
    sel = base.read(OUT / 'selection.json')
    table = []
    for t in TARGETS:
        clip_dir, src = src_dir(t)
        prior = {o['phase'] for o in history(clip_dir, t['chunk'])}
        name = f"{clip_dir.name[:12]}-chunk{t['chunk']:03d}"
        row = {'chunk': name, 'source_run': t['run'], 'history_labels': len(prior)}
        for run_name in ('v1', 'v2'):
            row[run_name] = metrics(src, prior) if t['run'] == run_name else 'not read by this run'
        if t['run'] == 'v1': row['v1']['tokens_note'] = 'v1 console usage not recorded (unmeasured, not zero)'
        for cond in CONDITIONS:
            row[cond] = metrics(OUT / cond / name, prior)
        table.append(row)
    out = {'at': v2.now(), 'selection_sha256': base.sha(OUT / 'selection.json'), 'table': table,
           'note': 'Same chunk, same input.json bytes (ledger adds one key). Descriptive only: AI-only labels, no human reference, 3 chunks.',
           'stop': base.read(OUT / 'STOP') if stopped() else None}
    p.write(OUT / 'comparison.json', out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['prepare', 'run', 'report'])
    ap.add_argument('--workers', type=int, default=3)
    a = ap.parse_args()
    {'prepare': prepare, 'run': lambda: run(a.workers), 'report': report}[a.action]()
