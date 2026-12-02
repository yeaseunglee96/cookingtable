"""Strictly audit the completed event-first pilot and export a separate research v2 draft."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from prepare_context import WS

HERE=Path(__file__).resolve().parent
ROOT=HERE/'runs/ec1'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def dump(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)


def main():
    protocol,cursor=read(ROOT/'protocol.json'),read(ROOT/'progress.json');request=read(protocol['request_path'])
    assert cursor['validated_frames']==cursor['total_frames']==request['total_samples']==38 and cursor['pending_request'] is None
    assert sha(Path(protocol['request_path']))==protocol['request_sha256']
    assert sha(HERE/'event_context_loop.py')==protocol['code_sha256']
    assert read(ROOT/'configuration-verification.json')['root_env_matches'] is True
    observations=[];events=[];summaries=[];receipts=[];raw_responses=[];prior_hash=sha(HERE/'runs/ac1/contextual-label-draft.json')
    assert prior_hash==read(HERE/'runs/ac1/audit-final.json')['draft_sha256']
    expected_keys={'sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s','label','description'}
    for chunk in cursor['chunks']:
        folder=ROOT/'chunks'/f"{chunk['chunk_index']:03d}";value,context=read(folder/'validated.json'),read(folder/'input.json')
        receipt,proof=read(folder/'context-receipt.json'),read(folder/'image-tool-evidence.json')
        assert value['video_sha256']==request['video_sha256'] and value['event_policy_version']==protocol['prompt_policy']
        assert value['session_id']==receipt['session_id']==protocol['session_id'] and value['conversation_id']==receipt['conversation_id']==protocol['conversation_id']
        assert receipt['pid']==25144 and proof['inspected_frames']==chunk['frames']==len(value['observations'])==len(value['event_assertions'])
        accepted=read(folder/'accepted-files.json') if (folder/'accepted-files.json').exists() else {'dispatch':'dispatch.json'}
        assert receipt['bridge_request_id']==chunk['request_id']==read(folder/accepted['dispatch'])['id']
        assert [r['image_path'] for r in proof['records']]==[j['image_absolute_path'] for j in context['jobs']]
        cache_input=dict(context);cache_key=cache_input.pop('context_cache_key')
        assert hashlib.sha256(canonical(cache_input)).hexdigest()==cache_key
        assert all(value.get(k) is None for k in ['actual_model','actual_thinking_level','usage'])
        assert context['context_summary_sha256']==hashlib.sha256(context['previous_context_summary'].encode()).hexdigest()
        if summaries:assert context['previous_context_summary']==summaries[-1]
        summaries.append(value['context_summary'])
        prefix=request['jobs'][:min((chunk['chunk_index']+1)*12,38)]
        assert hashlib.sha256(canonical([{'sample_index':j['sample_index'],'frame_sha256':j['frame_sha256'],'pts':j['original_pts']} for j in prefix])).hexdigest()==context['frame_prefix_sha256']
        assert sha(folder/'responses.jsonl')==receipt['response_sha256']==read(folder/'commit.json')['response_sha256']
        for obs,event in zip(value['observations'],value['event_assertions']):
            job=request['jobs'][obs['sample_index']];assert set(obs)==expected_keys
            assert type(obs['sample_index']) is int and type(obs['original_pts']) is int and event['sample_index']==obs['sample_index']
            assert all(obs[k]==job[k] for k in expected_keys-{'label','description'}) and sha(Path(job['image_absolute_path']))==obs['frame_sha256']
            assert sha(Path(protocol['request_path']).parent/job['prompt_file'])==job['prompt_sha256']
            if event['event_kind'] in ('stage','uncertain'):assert event['event_label'] is None and obs['label']==event['stage_label']
            else:assert event['event_kind'] in ('transfer','addition','removal','control','lid','other') and obs['label']==event['event_label']
            assert event['identity_status'] in ('visually_supported','appearance_only','unknown')
            if event['identity_status']!='visually_supported':assert event['ingredient_identity'] is None
            observations.append(dict(obs,source_frame_index=job['source_frame_index'],normalized_pts_time_s=job['normalized_pts_time_s'],chunk_index=chunk['chunk_index']))
            events.append(event)
        raw_responses.extend((folder/'responses.jsonl').read_text(encoding='utf-8').splitlines())
        receipts.append({'chunk_index':chunk['chunk_index'],'bridge_request_id':chunk['request_id'],'prompt_policy':receipt['prompt_policy'],
                         'context_cache_key':receipt['context_cache_key'],'frame_prefix_sha256':receipt['frame_prefix_sha256'],
                         'context_summary_input_sha256':receipt['context_summary_input_sha256'],'context_summary_output_sha256':receipt['context_summary_output_sha256'],
                         'observations_response_sha256':receipt['response_sha256'],'validated_full_json_sha256':sha(folder/'validated.json'),
                         'actual_image_receipt_sha256':sha(folder/'image-tool-evidence.json'),'images':proof['inspected_frames'],
                         'schema_correction':accepted if 'reason' in accepted else None})
    assert [o['sample_index'] for o in observations]==[e['sample_index'] for e in events]==list(range(38))
    assert len(receipts)==4 and len({r['bridge_request_id'] for r in receipts})==4
    video=WS/'data/ai_training_100_20261021/clips'/protocol['video_sha256']/'video.mp4';assert sha(video)==protocol['video_sha256']
    groups=[]
    for obs in observations:
        at=obs['target_time_s'];end=min(at+1,protocol['duration_s'])
        if groups and groups[-1]['label']==obs['label']:groups[-1]['end_s']=end;groups[-1]['last_sample_index']=obs['sample_index']
        else:groups.append({'start_s':at,'end_s':end,'label':obs['label'],'first_sample_index':obs['sample_index'],'last_sample_index':obs['sample_index']})
    repair=ROOT/'chunks/002/schema-repair';rejected=read(repair/'rejected-attempt-evidence.json') if repair.exists() else None
    draft={'schema_version':'robotable.contextual-event-draft.v2','kind':'research-only-unreviewed-contextual-event-draft','created_at':datetime.now(timezone.utc).isoformat(),
           'run_id':protocol['run_id'],'status':'complete','source':{'video_sha256':protocol['video_sha256'],'original_sha256':protocol['original_sha256'],
              'duration_s':protocol['duration_s'],'original_time_offset_s':protocol['original_time_offset_s'],'original_decoded_frames':protocol['source_decoded_frames'],'time_base':protocol['time_base']},
           'sampling':{'fps':1,'samples':38,'original_pts_retained':True,'frame_cache_reuse':'Exact original38 JPEG/hash/PTS reused; no label cache'},
           'producer':{'provider':'agy','transport':'existing-console-axmap','session_id':protocol['session_id'],'conversation_id':protocol['conversation_id'],'pid':25144,
              'requested_model':'gemini-3.8-flash','requested_thinking_level':'medium','provider_actual_model':None,'provider_actual_thinking_level':None,'actual_provider_call_count':None,
              'accepted_batch_count':len(receipts),'bridge_total_request_count':len(receipts)+(1 if rejected else 0),
              'schema_correction_count':1 if rejected else 0,'rejected_response_image_visits':len(rejected['actual_image_reads']) if rejected else 0,
              'usage_status':'Raw CLI records retained per accepted/rejected attempt, not normalized/summed or billing','billed_usage':None,
              'direct_api_calls':0,'runpod_calls':0,'new_model_processes':0},
           'annotation_policy':'recipe-stage-events-v1','prompt_policy':protocol['prompt_policy'],'human_reviewed':False,'semantic_quality_status':'not_evaluated',
           'prior_exposure':protocol['prior_exposure'],'comparison_limit':protocol['comparison_limit'],
           'observations':observations,'event_assertions':events,'exact_string_grid_groups':groups,'context_receipts':receipts,
           'group_basis':'Exact adjacent primary label strings on nominal1s grid; not precise observed action boundaries or human review.',
           'integration_status':{'service_published':False,'native_studio_import_performed':False,'native_context_cache_eligible':False,
              'reason':'Research v2 event assertions are separate from v1 contextual draft/media-only APIs. Typed owner-scoped adoption not claimed.'}}
    dump(ROOT/'contextual-event-draft.json',draft)
    (ROOT/'legacy-envelope.responses.jsonl').write_text('\n'.join(raw_responses)+'\n',encoding='utf-8')
    result={'status':'PASS','samples':38,'image_receipts':38,'event_assertions':38,'identity_status_counts':dict(Counter(e['identity_status'] for e in events)),
            'event_kind_counts':dict(Counter(e['event_kind'] for e in events)),'raw_exact_string_groups':len(groups),'transition_times_s':[g['start_s'] for g in groups[1:]],
            'schema_corrections':1 if rejected else 0,'rejected_response_image_visits':len(rejected['actual_image_reads']) if rejected else 0,
            'same_session':protocol['session_id'],'same_conversation':protocol['conversation_id'],'strict_sha_pts_and_context_chain':True,
            'event_label_stage_relationships_verified':True,'identity_null_when_inferred_or_unknown':True,'prior_draft_sha256':prior_hash,
            'prior_draft_unchanged':sha(HERE/'runs/ac1/contextual-label-draft.json')==prior_hash,'human_reviewed':False,
            'semantic_accuracy_evaluated':False,'draft_sha256':sha(ROOT/'contextual-event-draft.json'),'code_sha256':sha(Path(__file__)),'new_model_calls_for_audit':0}
    dump(ROOT/'audit-final.json',result);print(json.dumps(result))


if __name__=='__main__':main()
