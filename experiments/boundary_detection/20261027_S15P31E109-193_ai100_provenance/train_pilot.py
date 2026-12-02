"""Bounded second TRAIN source: same existing conversation, explicit video reset.

prepare decodes locally; run is the only opt-in bridge-sending command. No API,
new agy process, paid provider/worker invocation or customer upload/publication.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

import prepare_context as prep

HERE, WS, OLD = prep.HERE, prep.WS, prep.OLD
ROOT = HERE/'runs/c2'
VIDEO = 'cc0b550e9a9dac56038754110a063da2a3d4fa1a4b18e28389ed979f4e4feb8d'
POLICY = 'agy-context-recipe-stage-events-en-v1-new-video-guard1'
MAX_BATCHES = 3
sys.path.insert(0, str(OLD))
import context_driver as context
import continue_labeling as controller

context.ROOT = ROOT
ORIGINAL_VALIDATE = context.validate


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def dump(path, value):
    return prep.dump(path, value)


def digest(value):
    return hashlib.sha256(context.canonical(value)).hexdigest()


def prepare():
    if (ROOT/'pilot-decision.json').exists():
        assert read(ROOT/'protocol.json')['video_sha256'] == VIDEO
        return
    selection = HERE/'runs/train-source-readiness1/result.json'
    chosen = read(selection)['selected']
    assert chosen['source_sha256'] == VIDEO
    assert chosen['width'] <= 1280 and chosen['height'] <= 720 and chosen['duration_s'] <= 60
    prep.main(root=ROOT, video=VIDEO, reference_status=
              'Existing previously AI-exposed TRAIN row from pinned modular dataset; selected by duration/native bounds before reading old labels. Not an independent holdout. No validation/test media or old labels supplied to AGY.')
    # Preparation metadata is finalized before any prompt. Original completed
    # ac1/ec1/107 protocols stay unchanged; the previous preparer is snapshotted.
    protocol = read(ROOT/'protocol.json')
    request = read(protocol['request_path'])
    assert request['total_samples'] == 35
    protocol.update(prompt_policy=POLICY, pilot_code_sha256=prep.sha(Path(__file__)),
                    selection_sha256=prep.sha(selection),
                    controller_dependencies=read(HERE/'controller-dependencies.json'))
    (ROOT/'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    decision = {
        'created_at': datetime.now(timezone.utc).isoformat(), 'task': 'S15P31E109-193',
        'parent_authorization': '20261027-overnight-adaptive-loop-model, acknowledged previously; no duplicate task/run',
        'hypothesis': 'A second preselected TRAIN source can test guarded within-video continuity and observed brief-event coverage without importing state from the prior video in this same conversation.',
        'reason_for_switch': 'Fixed HSV/pixel/spatial/cached-cosine alternatives failed exposed dev3; simple union inflated false positives. Move to contextual-label consistency, not another human-dev parameter sweep.',
        'selection': 'Shortest existing TRAIN row among8..60s/32MiB/native<=1280x720; source readiness selection preceded candidate label inspection.',
        'source_sha256': VIDEO, 'samples': 35, 'max_bridge_label_requests': 3,
        'schema_correction_budget': 0, 'unknown_dispatch_auto_retry': False,
        'new_direct_API_allowance': 0, 'new_RunPod_allowance': 0,
        'subscription_route': 'Only already-open AGY session25144 /5e91924c /conversation95fc41e4; user explicitly authorized continued contextual labeling.',
        'usage': 'Preserve original raw CLI counters/unknown actual model and billing. Three bridge sends is not provider call count or a reset/increase of historical monetary/token limits.',
        'quality': 'AI unreviewed, no human/independent semantic truth. No sealed-final use. Compare old/new structure only after completion; never use old labels as prompt.',
        'customer_boundary': 'No upload/grant/publication/worker job. Native media bounds happen to fit, but this is research, not labels generated merely to satisfy a service contract.'}
    dump(ROOT/'pilot-decision.json', decision)


def make_chunk(index):
    assert 0 <= index < MAX_BATCHES, 'No additional batch/correction allowance'
    protocol, progress = read(ROOT/'protocol.json'), read(ROOT/'progress.json')
    request = read(protocol['request_path'])
    assert request['video_sha256'] == VIDEO and progress['validated_frames'] == index*12
    assert not progress.get('pending_request')
    folder = ROOT/'chunks'/f'{index:03d}'
    if (folder/'prompt.txt').exists():
        return
    folder.mkdir(parents=True, exist_ok=False)
    jobs = request['jobs'][index*12:(index+1)*12]
    previous = read(ROOT/'chunks'/f'{index-1:03d}'/'validated.json')['context_summary'] if index else (
        'NEW VIDEO: no completed frames for source '+VIDEO+'. Previous107s and ab09 videos are different inputs; their materials, cookware, dishes and event history are NOT evidence here. Reset video state only; keep this existing conversation. Inspect current images before naming anything.')
    items = [{k:j[k] for k in ['sample_index','target_time_s','original_pts','original_pts_time_s','frame_sha256','image_absolute_path']} for j in jobs]
    prefix = request['jobs'][:(index+1)*12]
    value = {'schema_version': 'robotable-agy-context-input-v1', 'metadata_layout_version': 2,
             'video_sha256': VIDEO, 'session_id': context.SESSION, 'conversation_id': context.CONVERSATION,
             'chunk_index': index, 'prompt_policy': POLICY, 'sampling_fps': 1,
             'previous_context_summary': previous, 'context_summary_sha256': context.sha(previous.encode()),
             'frame_prefix_sha256': digest([{'sample_index':j['sample_index'],'frame_sha256':j['frame_sha256'],'pts':j['original_pts']} for j in prefix]),
             'annotation_policy': request['annotation_policy'], 'policy_text': protocol['policy_text'], 'jobs': items,
             'instructions': 'Read every actual image chronologically. English stable stage wording plus observed brief addition/removal/transfer/control/lid events. Hand pauses alone do not create a new stage. Do not carry facts from other videos, infer hidden ingredients/quantities/species or burner heat, or use previous context as proof of unseen actions. No file writes or other tools beyond read_file.'}
    value['context_cache_key'] = digest(value)
    dump(folder/'input.json', value)
    schema = {'schema_version':'robotable-agy-context-labels-v1','video_sha256':VIDEO,
              'session_id':context.SESSION,'conversation_id':context.CONVERSATION,'chunk_index':index,
              'observations':[{'sample_index':'exact integer','frame_sha256':'exact64hex','target_time_s':'exact number','original_pts':'exact source integer','original_pts_time_s':'exact source seconds','label':'English stage or observed brief event, <=200characters','description':'20..2000characters English visible evidence and explicit uncertainty'}],
              'context_summary':'Current video only: completed indices, visible contents/tools, current stage, observed transfers, unresolved identity/quantity. Never import previous video facts.',
              'actual_model':None,'actual_thinking_level':None,'usage':None}
    dump(folder/'output-schema.json', schema)
    prompt = f'''Same existing AGY conversation; explicit new-video isolation. Label ONLY source {VIDEO}, chronological chunk {index}, samples{jobs[0]['sample_index']}..{jobs[-1]['sample_index']}.
Previous videos are different: do not reuse their ingredient/tool/stage history. For this video, preserve prior current-video context across chunks. The input previous_context_summary is the only permitted historical observation summary.
FIRST read_file {(folder/'output-schema.json').as_posix()} and {(folder/'input.json').as_posix()}.
Use read_file to open EACH listed image_absolute_path in exact chronological order. Actual successful JPEG read evidence is required. If unreadable, report failure; never invent observations. Follow existing recipe-stage-events-v1 policy; no guessed species/quantities/heat, no new stage merely for a hand pause.
Before final JSON re-read BOTH schema and compact input metadata. Copy hashes/IDs/target times/original integerPTS and original PTS seconds exactly. A target1second grid is not actual sourcePTS. If context compacts, recover state and uncertainty from this manifest, not memory.
Return ONLY one JSON object with EXACT schema fields, one observation per image. label<=200characters; English description20..2000characters. Actual model/thinking/usage null unless independently observable runtime/provider evidence; never identify provider from preference/selfreport. Do NOT add event_assertions or switch to the prior event-v2 format. AI drafts are not human review.
No writes, shell/API/model calls, permission/UI changes, Git, other messages or future image reads. After JSON remain idle for the next authorized chunk. Do not independently start requests or reset this conversation.
'''
    (folder/'prompt.txt').write_text(prompt, encoding='utf-8', newline='\n')
    dump(folder/'prompt-provenance.json', {'context_cache_key':value['context_cache_key'],
         'prompt_sha256':context.sha(prompt.encode()),'input_sha256':prep.sha(folder/'input.json'),
         'schema_sha256':prep.sha(folder/'output-schema.json'),'session_id':context.SESSION,
         'conversation_id':context.CONVERSATION,'frame_prefix_sha256':value['frame_prefix_sha256'],
         'context_summary_sha256':value['context_summary_sha256'],'policy':POLICY})


def validate(index, path):
    value = read(path)['result'].strip()
    parsed = json.loads(value)
    assert set(parsed) == {'schema_version','video_sha256','session_id','conversation_id','chunk_index','observations','context_summary','actual_model','actual_thinking_level','usage'}
    exact = {'sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s','label','description'}
    for row in parsed['observations']:
        assert set(row) == exact and type(row['sample_index']) is int and type(row['original_pts']) is int
        assert isinstance(row['label'],str) and 0 < len(row['label']) <= 200
        assert isinstance(row['description'],str) and 20 <= len(row['description']) <= 2000
    return ORIGINAL_VALIDATE(index, path)


def run():
    prepare()
    protocol = read(ROOT/'protocol.json')
    assert prep.sha(Path(__file__)) == protocol['pilot_code_sha256']
    for name, expected in protocol['controller_dependencies'].items():
        assert prep.sha(OLD/name) == expected
    controller.ROOT, controller.REPO, controller.WORKSPACE = ROOT, WS/'S15P31E109', WS
    controller.make_chunk, controller.validate = make_chunk, validate
    guard = ROOT.parent/'existing-agy-session.lock'
    fd = os.open(guard, os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as handle:
            json.dump({'pid':os.getpid(),'session_id':context.SESSION,'run_id':'c2','max_bridge_label_requests':3},handle)
        controller.run()  # Rechecks genuineidle/session/PID and no pending before EACH send.
    finally:
        guard.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare','run','export'])
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare()
    elif args.command == 'run':
        run()
    else:
        import audit_export
        audit_export.main(root=ROOT,video=VIDEO)


if __name__ == '__main__':
    main()
