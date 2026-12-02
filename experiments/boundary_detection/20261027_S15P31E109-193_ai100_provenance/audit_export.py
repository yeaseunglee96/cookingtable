"""Independently verify and export an owned contextual draft; never edit labels."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from prepare_context import ROOT, VIDEO, WS, dump, sha


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def main(*, root=None, video=None):
    ROOT = Path(root) if root is not None else globals()['ROOT']
    VIDEO = video if video is not None else globals()['VIDEO']
    protocol, progress = read(ROOT/'protocol.json'), read(ROOT/'progress.json')
    request = read(Path(protocol['request_path']))
    total = request['total_samples']
    assert progress['validated_frames']==progress['total_frames']==total
    assert progress['pending_request'] is None and sha(Path(protocol['request_path']))==protocol['request_sha256']
    observations, receipts, responses, summaries = [], [], [], []
    exact={'sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s','label','description'}
    for chunk in progress['chunks']:
        folder=ROOT/'chunks'/f"{chunk['chunk_index']:03d}"
        context, result=read(folder/'input.json'),read(folder/'validated.json')
        receipt, tools=read(folder/'context-receipt.json'),read(folder/'image-tool-evidence.json')
        assert result['video_sha256']==request['video_sha256']==VIDEO
        assert result['session_id']==receipt['session_id']==protocol['session_id']
        assert result['conversation_id']==receipt['conversation_id']==protocol['conversation_id']
        assert result['actual_model'] is None and result['actual_thinking_level'] is None and result['usage'] is None
        assert receipt['pid']==25144 and tools['inspected_frames']==chunk['frames']==len(result['observations'])
        if summaries: assert context['previous_context_summary']==summaries[-1]
        assert hashlib.sha256(context['previous_context_summary'].encode()).hexdigest()==context['context_summary_sha256']
        prefix=request['jobs'][:min((chunk['chunk_index']+1)*12,total)]
        assert hashlib.sha256(canonical([{'sample_index':j['sample_index'],'frame_sha256':j['frame_sha256'],'pts':j['original_pts']} for j in prefix])).hexdigest()==context['frame_prefix_sha256']
        assert sha(folder/'responses.jsonl')==read(folder/'commit.json')['response_sha256']==receipt['response_sha256']
        for frame in result['observations']:
            assert set(frame)==exact and type(frame['sample_index']) is int and type(frame['original_pts']) is int
            job=request['jobs'][frame['sample_index']]
            assert all(frame[k]==job[k] for k in exact-{'label','description'})
            assert sha(Path(job['image_absolute_path']))==frame['frame_sha256']
            assert sha(Path(protocol['request_path']).parent/job['prompt_file'])==job['prompt_sha256']
            observations.append(dict(frame,normalized_pts_time_s=job['normalized_pts_time_s'],source_frame_index=job['source_frame_index'],chunk_index=chunk['chunk_index']))
        receipts.append({'chunk_index':chunk['chunk_index'],'bridge_request_id':chunk['request_id'],
                         'context_cache_key':context['context_cache_key'],'frame_prefix_sha256':context['frame_prefix_sha256'],
                         'context_summary_input_sha256':context['context_summary_sha256'],
                         'context_summary_output_sha256':hashlib.sha256(result['context_summary'].encode()).hexdigest(),
                         'response_sha256':receipt['response_sha256'],'inspected_images':tools['inspected_frames']})
        summaries.append(result['context_summary'])
        responses.extend((folder/'responses.jsonl').read_text(encoding='utf-8').splitlines())
    assert [f['sample_index'] for f in observations]==list(range(total))
    media=Path(protocol['video_path']) if protocol.get('video_path') else WS/'data/ai_training_100_20261021/clips'/VIDEO/'video.mp4'
    assert sha(media)==VIDEO
    segments=[]
    for frame in observations:
        start,end=frame['target_time_s'],min(frame['target_time_s']+1,protocol['duration_s'])
        if segments and segments[-1]['label']==frame['label'] and segments[-1]['end_s']==start:
            segments[-1]['end_s']=end;segments[-1]['last_sample_index']=frame['sample_index']
        else: segments.append(dict(start_s=start,end_s=end,label=frame['label'],first_sample_index=frame['sample_index'],last_sample_index=frame['sample_index'],human_reviewed=False))
    draft={'schema_version':'robotable.contextual-label-draft.v1','kind':'contextual-ai-frame-labels','created_at':datetime.now(timezone.utc).isoformat(),
           'run_id':protocol['run_id'],'status':'complete','source':{'video_sha256':VIDEO,'original_sha256':protocol['original_sha256'],
             'original_time_offset_s':protocol['original_time_offset_s'],'duration_s':protocol['duration_s'],'original_decoded_frames':protocol['source_decoded_frames'],'time_base':protocol['time_base'],'pts_origin_s':protocol['pts_origin_s']},
           'sampling':{'fps':1,'selection':protocol['selection'],'validated_samples':total,'total_samples':total,'original_pts_retained':True},
           'producer':{'provider':'agy','transport':'existing-console-axmap','session_id':protocol['session_id'],'conversation_id':protocol['conversation_id'],'pid':25144,
             'requested_model':'gemini-3.8-flash','requested_thinking_level':'medium','provider_actual_model':None,'provider_actual_thinking_level':None,
             'selected_config_observation':'Root console observed Gemini3.8Flash/medium before original107 run; provider identity not established.',
             'bridge_label_request_count':len(receipts),'actual_provider_call_count':None,'usage_status':'raw_cli_records_preserved_un-normalized','billed_usage':None,
             'direct_api_calls':0,'runpod_calls':0,'new_model_processes':0},
           'annotation_policy':'recipe-stage-events-v1','prompt_policy':protocol.get('prompt_policy','agy-context-recipe-stage-events-en-v1'),'human_reviewed':False,'quality_evaluation_status':'not_evaluated',
           'observations':observations,'segments':segments,'context_receipts':receipts,
           'segment_boundary_basis':'Nominal target-grid intervals, equal adjacent label strings only; not precise action boundaries or synonym merging.',
           'integration_status':{'service_published':False,'native_studio_import_performed':False,'native_context_cache_eligible':False,
             'reason':'Separate context draft domain. Existing media-analysis-only results and native provider identity formats remain unchanged.'},
           'limitations':['No human review, semantic accuracy or recipe completeness claim.','Same source as old AI draft, but output granularity/encoding/provider provenance differ.','No blind isolated-frame cache reuse; context/prefix/policy/session hashes retained per batch.']}
    dump(ROOT/'contextual-label-draft.json',draft)
    (ROOT/'contextual-label-draft.responses.jsonl').write_text('\n'.join(responses)+'\n',encoding='utf-8')
    old_path=WS/'S15P31E109/data/ai_training_100_20261021/clips'/VIDEO/'project.ai.json'
    comparison={'status':'not_applicable','reason':'No original AI100 project for this exact source; evaluate exposed-development references separately, never feed them into labeling.'}
    if old_path.is_file():
        old_segments=read(old_path)['segments'];old_edges=[s['start_s'] for s in old_segments[1:]];new_edges=[s['start_s'] for s in segments[1:]]
        comparison={'old_segments':len(old_segments),'new_equal_string_segments':len(segments),'old_edges_s':old_edges,'new_edges_s':new_edges,
                    'old_computational_seam30_present':30 in old_edges,'new_transition_at30_present':30 in new_edges,
                    'interpretation':'Descriptive structural difference only; no human truth, synonym/semantic quality or false-positive claim. Existing old masks remain unchanged;30s seam diagnostics only apply where present.'}
    audit={'status':'PASS','validated_samples':total,'image_tool_receipts':total,'same_session':protocol['session_id'],'same_conversation':protocol['conversation_id'],
           'strict_identity_frame_prompt_sha_and_pts':True,'context_chain_verified':True,'original_video_sha_unchanged':True,'human_reviewed':False,
           'model_calls_for_audit':0,'draft_sha256':sha(ROOT/'contextual-label-draft.json'),'code_sha256':sha(Path(__file__)),
           'same_clip_old_new_comparison':comparison}
    dump(ROOT/'audit-final.json',audit)
    print(json.dumps(audit))


if __name__=='__main__':
    main()
