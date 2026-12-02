"""Export only committed, image-grounded agy drafts; no human-review or API writes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from context_driver import ROOT, SESSION, CONVERSATION, read, dump


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--require-complete', action='store_true')
    args = parser.parse_args()
    p = read(ROOT / 'protocol.json')
    request = read(p['request_path'])
    progress = read(ROOT / 'progress.json')
    observations, receipts, responses = [], [], []
    for chunk in progress['chunks']:
        folder = ROOT / 'chunks' / f"{chunk['chunk_index']:03d}"
        commit = read(folder/'commit.json')
        context = read(folder/'context-receipt.json')
        values = read(folder/'validated.json')
        tools = read(folder/'image-tool-evidence.json')
        assert context['session_id'] == SESSION and context['conversation_id'] == CONVERSATION
        assert tools['inspected_frames'] == commit['validated_frames'] == len(values['observations'])
        assert hashlib.sha256((folder/'responses.jsonl').read_bytes()).hexdigest() == commit['response_sha256']
        for frame in values['observations']:
            job = request['jobs'][frame['sample_index']]
            assert frame['frame_sha256'] == job['frame_sha256']
            assert hashlib.sha256(Path(job['image_absolute_path']).read_bytes()).hexdigest() == job['frame_sha256']
            observations.append(dict(frame, normalized_pts_time_s=job['normalized_pts_time_s'],
                                     source_frame_index=job['source_frame_index'], chunk_index=chunk['chunk_index']))
        correction = read(folder/'context-correction-receipt.json') if (folder/'context-correction-receipt.json').exists() else None
        receipts.append({'chunk_index': chunk['chunk_index'], 'bridge_request_id': chunk['request_id'],
            'correction_request_id': correction['request_id'] if correction else None,
            'context_cache_key': context['context_cache_key'], 'frame_prefix_sha256': context['frame_prefix_sha256'],
            'context_summary_input_sha256': context['context_summary_input_sha256'],
            'context_summary_output_sha256': context['context_summary_output_sha256'],
            'response_sha256': context['response_sha256'], 'inspected_images': tools['inspected_frames']})
        responses.extend((folder/'responses.jsonl').read_text(encoding='utf-8').splitlines())
    assert len(observations) == progress['validated_frames']
    assert [v['sample_index'] for v in observations] == list(range(len(observations)))
    complete = len(observations) == request['total_samples']
    if args.require_complete:
        assert complete and progress['pending_request'] is None
    segments = []
    for frame in observations:
        start = frame['target_time_s']
        end = min(start+1, p['duration_s'])
        if segments and segments[-1]['label'] == frame['label'] and segments[-1]['end_s'] == start:
            segments[-1]['end_s'] = end
            segments[-1]['last_sample_index'] = frame['sample_index']
        else:
            segments.append({'start_s': start, 'end_s': end, 'label': frame['label'],
                             'first_sample_index': frame['sample_index'], 'last_sample_index': frame['sample_index'],
                             'human_reviewed': False})
    document = {'schema_version': 'robotable.contextual-label-draft.v1', 'kind': 'contextual-ai-frame-labels',
        'created_at': datetime.now(timezone.utc).isoformat(), 'status': 'complete' if complete else 'partial',
        'source': {'video_sha256': p['video_sha256'], 'duration_s': p['duration_s'],
                   'original_decoded_frames': p['source_decoded_frames'], 'time_base': p['time_base'], 'pts_origin_s': p['pts_origin_s']},
        'sampling': {'fps': 1, 'selection': p['selection'], 'validated_samples': len(observations),
                     'total_samples': request['total_samples'], 'original_pts_retained': True},
        'producer': {'provider': 'agy', 'transport': 'existing-console-axmap', 'session_id': SESSION,
                     'conversation_id': CONVERSATION, 'pid': 25144, 'requested_model': 'gemini-3.8-flash',
                     'requested_thinking_level': 'medium', 'provider_actual_model': None, 'provider_actual_thinking_level': None,
                     'selected_config_observation': p['selected_config_observation'], 'actual_provider_call_count': None,
                     'bridge_label_request_count': len(receipts), 'bridge_correction_request_count':sum(r['correction_request_id'] is not None for r in receipts), 'usage_status': 'raw_cli_records_preserved_un-normalized',
                     'billed_usage': None, 'direct_api_calls': 0, 'runpod_calls': 0, 'new_model_processes': 0},
        'annotation_policy': 'recipe-stage-events-v1', 'prompt_policy': 'agy-context-recipe-stage-events-en-v1',
        'human_reviewed': False, 'quality_evaluation_status': 'not_evaluated', 'observations': observations,
        'segments': segments, 'segment_boundary_basis': 'Nominal 1fps target-grid intervals, equal adjacent label strings only; not exact observed action boundaries. Individual original PTS remain separate. No semantic synonym merging.',
        'context_receipts': receipts,
        'integration_status': {'service_published': False, 'native_studio_import_performed': False,
            'media_analysis_result_replaced': False, 'native_context_cache_eligible': False,
            'reason': 'New AI draft domain requires separate owner-scoped service/native context provenance adapter; current media-analysis-only API remains unchanged. Source107s also exceeds current media upload60s cap; no cap bypass.'},
        'limitations': ['AI drafts are not human review, consensus or independent accuracy evaluation.',
            'Unobserved events between1fps frames may be missed; 107 samples do not equal full-frame temporal inspection.',
            'Provider actual identity/usage are unknown where runtime did not report them; selected model observation is distinct.',
            'No recipe completeness, ingredient quantity or production/native-device/EC2 claim.']}
    dump(args.out, document)
    companion = args.out.with_suffix('.responses.jsonl')
    with companion.open('x', encoding='utf-8') as f:
        for row in responses:
            f.write(row+'\n')
    print(json.dumps({'status': document['status'], 'validated_samples': len(observations),
        'equal_label_grid_segments': len(segments), 'draft_path': str(args.out),
        'sha256': hashlib.sha256(args.out.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
