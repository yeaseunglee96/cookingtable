"""Independent deterministic invariant audit; no model calls or label edits."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from context_driver import ROOT, SESSION, CONVERSATION, canonical, read, dump


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--require-complete', action='store_true')
    args = ap.parse_args()
    protocol = read(ROOT/'protocol.json')
    request = read(protocol['request_path'])
    progress = read(ROOT/'progress.json')
    ids, seen, summaries = [], [], []
    keys = {'sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s','label','description'}
    for chunk in progress['chunks']:
        index = chunk['chunk_index']
        folder = ROOT/'chunks'/f'{index:03d}'
        value, context = read(folder/'validated.json'), read(folder/'input.json')
        receipt = read(folder/'context-receipt.json')
        bridge = read(folder/'dispatch.json')
        assert receipt['pid'] == 25144 and receipt['session_id'] == SESSION and receipt['conversation_id'] == CONVERSATION
        assert value['session_id'] == SESSION and value['conversation_id'] == CONVERSATION
        assert value['actual_model'] is None and value['actual_thinking_level'] is None and value['usage'] is None
        assert hashlib.sha256(context['previous_context_summary'].encode()).hexdigest() == context['context_summary_sha256']
        if summaries:
            assert context['previous_context_summary'] == summaries[-1], 'Context chain broken'
        summaries.append(value['context_summary'])
        prefix = request['jobs'][:min((index+1)*12, request['total_samples'])]
        assert hashlib.sha256(canonical([{'sample_index':j['sample_index'],'frame_sha256':j['frame_sha256'],'pts':j['original_pts']} for j in prefix])).hexdigest() == context['frame_prefix_sha256']
        ids.append(bridge['id'])
        for observation in value['observations']:
            assert set(observation) == keys, 'Unexpected unprojected observation fields'
            assert type(observation['sample_index']) is int
            assert type(observation['original_pts']) is int
            for name in ['target_time_s','original_pts_time_s']:
                assert type(observation[name]) in (int,float) and math.isfinite(observation[name])
            assert all(isinstance(observation[k], str) for k in ['frame_sha256','label','description'])
            job = request['jobs'][observation['sample_index']]
            assert observation['target_time_s'] == job['target_time_s'] and observation['original_pts'] == job['original_pts']
            assert observation['original_pts_time_s'] == job['original_pts_time_s']
            assert hashlib.sha256(Path(job['image_absolute_path']).read_bytes()).hexdigest() == observation['frame_sha256'] == job['frame_sha256']
            assert hashlib.sha256((Path(protocol['request_path']).parent/job['prompt_file']).read_bytes()).hexdigest() == job['prompt_sha256']
            seen.append(observation['sample_index'])
    assert seen == list(range(progress['validated_frames'])) and len(ids) == len(set(ids))
    if args.require_complete:
        assert len(seen) == request['total_samples'] == 107 and progress['pending_request'] is None
    with Path(protocol['video_path']).open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == protocol['video_sha256']
    result = {'status':'PASS', 'validated_samples':len(seen), 'completed_bridge_requests':len(ids),
        'same_session':SESSION,'same_conversation':CONVERSATION,'same_pid':25144,
        'strict_types_fields_frame_and_prompt_sha':True,'target_and_original_pts_match':True,
        'context_summary_chain_and_frame_prefix_hashes':True,'original_video_sha_unchanged':True,
        'human_reviewed':False,'provider_actual_identity_unknown':True,'model_calls_for_audit':0,
        'semantic_accuracy_evaluation':False,'native_import_performed':False}
    dump(args.out,result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
