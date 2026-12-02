"""Guarded prompt construction/validation for one existing agy conversation.
This module never starts agy and never edits its runtime state or permissions.
"""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent / 'runs/agy-1fps-001'
SESSION = '5e91924c-fd8c-4f2b-a494-26fd4aa2e810'
CONVERSATION = '95fc41e4-28c9-4627-8939-14e784aa27e6'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def dump(p, x):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False, indent=2)
        f.write('\n')


def make_chunk(index):
    protocol = read(ROOT / 'protocol.json')
    request = read(protocol['request_path'])
    progress = read(ROOT / 'progress.json')
    if progress['validated_frames'] != index * 12:
        raise ValueError('Only next sequential chunk may be prepared')
    if progress.get('pending_request'):
        raise ValueError('Unresolved request exists; do not duplicate')
    folder = ROOT / 'chunks' / f'{index:03d}'
    if (folder / 'prompt.txt').exists():
        print(folder / 'prompt.txt'); return
    folder.mkdir(parents=True, exist_ok=False)
    jobs = request['jobs'][index * 12:(index + 1) * 12]
    assert jobs
    prefix = request['jobs'][:(index + 1) * 12]
    previous = read(ROOT / 'chunks' / f'{index-1:03d}' / 'validated.json')['context_summary'] if index else 'No completed frames. Do not infer ingredients, quantities, tools or stages before seeing images. Only this already-exposed development video will be labeled.'
    model_jobs = [{k:j[k] for k in ['sample_index','target_time_s','original_pts','original_pts_time_s','frame_sha256','image_absolute_path']} for j in jobs]
    context = {'schema_version': 'robotable-agy-context-input-v1', 'metadata_layout_version': 2, 'video_sha256': request['video_sha256'],
        'session_id': SESSION, 'conversation_id': CONVERSATION, 'chunk_index': index,
        'prompt_policy': 'agy-context-recipe-stage-events-en-v1', 'sampling_fps': 1,
        'previous_context_summary': previous, 'context_summary_sha256': sha(previous.encode()),
        'frame_prefix_sha256': sha(canonical([{'sample_index': j['sample_index'], 'frame_sha256': j['frame_sha256'], 'pts': j['original_pts']} for j in prefix])),
        'annotation_policy': request['annotation_policy'], 'policy_text': protocol['policy_text'], 'jobs': model_jobs,
        'instructions': 'Read EACH actual image path using read_file. English label and detailed description per frame. Same cooking stage wording remains stable, but preserve additions/removals/transfers/stove/lid events. Previous context is wording/observational history, never proof of unseen contents. Describe uncertain identity/quantity in description; no invented material/amount. Use all chronological images in this chunk, no unseen future frames. Return AI drafts only, not human reviewed. Do not edit any file.'}
    context['context_cache_key'] = sha(canonical(context))
    dump(folder / 'input.json', context)
    schema = {'schema_version': 'robotable-agy-context-labels-v1', 'video_sha256': request['video_sha256'],
        'session_id': SESSION, 'conversation_id': CONVERSATION, 'chunk_index': index,
        'observations': [{'sample_index': '<exact int>', 'frame_sha256': '<exact hash>', 'target_time_s': '<exact number>',
            'original_pts': '<exact source integer>', 'original_pts_time_s': '<exact source number>',
            'label': '<English stable cooking stage or brief event>', 'description': '<Detailed English visible evidence; uncertainties in prose>'}],
        'context_summary': '<compact state: completed sample range; visible contents/utensils; ongoing stage; additions/events observed; unresolved identity and quantities. Explicitly distinguish observed history from inference.>',
        'actual_model': None, 'actual_thinking_level': None, 'usage': None}
    prompt = f'''Continue the SAME existing agy conversation and ONLY video {request['video_sha256']}.
This is chronological chunk {index}, sample indices {jobs[0]['sample_index']}..{jobs[-1]['sample_index']}, 1fps target grid; original PTS are separate exact metadata.
FIRST use read_file to read this input manifest: {(folder/'input.json').as_posix()}
Then use read_file to actually open EVERY image_absolute_path listed there, in chronological order. Actual image tool evidence is required; never pretend to inspect an image. If an image cannot be read, report that failure rather than invent a label.
Copy every64hex frame_sha256 exactly from the input; never reconstruct/guess hashes. If a read_file result is truncated, read the missing line range. Do not assert a burner heat level unless a visible control/readout establishes it.
Before emitting final JSON, re-read the compact input.json metadata so hashes/PTS are copied from the file rather than memory. If context compression occurs, recover completed state/uncertainties from previous_context_summary and this manifest; never reconstruct paths/hashes or invent unseen observations.
Maintain prior video state in this same conversation, but do not promote uncertain ingredients/quantities to fact. Follow recipe-stage-events-v1 policy in input.json. No file writes, shell/model/API calls, permission changes, Git changes, other messages, or future image reads. Codex writes validated outputs.
Return ONLY ONE JSON object matching this schema, exactly one observation per supplied image, copying IDs/hashes/PTS exactly from input.json. Both label and description must be English. No markdown fence or prose. Actual provider model/thinking/usage remain null unless runtime/provider evidence explicitly reports them; do not infer them from selected preference or self-identity.
{json.dumps(schema, ensure_ascii=False)}
After output, remain idle for the next chronological chunk; do not reset the conversation or independently start another request.
'''
    (folder / 'prompt.txt').write_text(prompt, encoding='utf-8', newline='\n')
    dump(folder / 'prompt-provenance.json', {'context_cache_key': context['context_cache_key'],
        'prompt_sha256': sha(prompt.encode()), 'input_sha256': sha((folder/'input.json').read_bytes()),
        'session_id': SESSION, 'conversation_id': CONVERSATION, 'frame_prefix_sha256': context['frame_prefix_sha256'],
        'context_summary_sha256': context['context_summary_sha256'], 'created_at': datetime.now(timezone.utc).isoformat()})
    print(folder / 'prompt.txt')


def validate(index, bridge_result):
    folder = ROOT / 'chunks' / f'{index:03d}'
    context = read(folder / 'input.json')
    bridge = read(bridge_result)
    assert bridge['to'] == SESSION and bridge['state'] == 'completed'
    text = bridge['result'].strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    value = json.loads(text)
    for key in ['video_sha256', 'session_id', 'conversation_id', 'chunk_index']:
        assert value[key] == context[key], key
    assert value['schema_version'] == 'robotable-agy-context-labels-v1'
    observations = value['observations']
    assert len(observations) == len(context['jobs'])
    for got, expected in zip(observations, context['jobs']):
        for key in ['sample_index', 'frame_sha256', 'target_time_s', 'original_pts', 'original_pts_time_s']:
            assert got[key] == expected[key], (key, got.get(key), expected[key])
        for key in ['label', 'description']:
            assert isinstance(got[key], str) and got[key].strip()
            assert not re.search('[\uac00-\ud7af]', got[key])
        assert len(got['label']) <= 2000 and len(got['description']) >= 20
    assert isinstance(value['context_summary'], str) and len(value['context_summary']) >= 30
    # Actual runtime/provider identities never accepted merely from self-description.
    assert value.get('actual_model') is None and value.get('actual_thinking_level') is None and value.get('usage') is None
    dump(folder / 'validated.json', value)
    return value


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['make', 'validate'])
    p.add_argument('index', type=int)
    p.add_argument('--result', type=Path)
    a = p.parse_args()
    make_chunk(a.index) if a.command == 'make' else validate(a.index, a.result)
