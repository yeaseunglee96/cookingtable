"""One explicit bounded schema correction, preserving the rejected original receipt."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

import event_context_loop as trial

C=trial.controller
ROOT=trial.ROOT
FOLDER=ROOT/'chunks/002'
REPAIR=FOLDER/'schema-repair'
read=trial.read


def dump(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)


def output_schema(index):
    context=read(ROOT/'chunks'/f'{index:03d}'/'input.json')
    string={'type':'string','minLength':1};nullable={'type':['string','null']}
    obs={'sample_index':{'type':'integer'},'frame_sha256':{'type':'string','pattern':'^[0-9a-f]{64}$'},'target_time_s':{'type':'number'},
         'original_pts':{'type':'integer'},'original_pts_time_s':{'type':'number'},'label':string,'description':{'type':'string','minLength':20}}
    events={'sample_index':{'type':'integer'},'event_kind':{'enum':['stage','transfer','addition','removal','control','lid','other','uncertain']},
            'stage_label':string,'event_label':nullable,'material_appearance':nullable,'ingredient_identity':nullable,
            'identity_status':{'enum':['visually_supported','appearance_only','unknown']},'visible_quantity':nullable}
    properties={k:{'const':v} for k,v in {'schema_version':'robotable-agy-context-labels-v1','video_sha256':context['video_sha256'],
                'session_id':context['session_id'],'conversation_id':context['conversation_id'],'chunk_index':index,'event_policy_version':trial.POLICY}.items()}
    properties.update(observations={'type':'array','minItems':len(context['jobs']),'maxItems':len(context['jobs']),
                                    'items':{'type':'object','properties':obs,'required':list(obs),'additionalProperties':False}},
                      event_assertions={'type':'array','minItems':len(context['jobs']),'maxItems':len(context['jobs']),
                                        'items':{'type':'object','properties':events,'required':list(events),'additionalProperties':False}},
                      context_summary={'type':'string','minLength':30},actual_model={'type':'null'},actual_thinking_level={'type':'null'},usage={'type':'null'})
    return {'$schema':'https://json-schema.org/draft/2020-12/schema','type':'object','properties':properties,'required':list(properties),'additionalProperties':False}


def strict_validate(index,path):
    v=json.loads(read(path)['result']);schema=output_schema(index)
    assert set(v)==set(schema['required']), 'Root fields drifted; no guessed alias mapping'
    return trial.validate(index,path)


def tool_evidence(dispatch,final_step):
    _,entries=C.transcript(full=True);selected=[e for e in entries if dispatch['baseline']<=e.get('step_index',-1)<=final_step]
    pictures=[]
    for i,e in enumerate(selected):
        calls=e.get('tool_calls',[]);outputs=[]
        if not calls:continue
        for next_event in selected[i+1:]:
            if next_event.get('type') in ('PLANNER_RESPONSE','USER_INPUT'):break
            if next_event.get('type')=='GENERIC':outputs.append(next_event)
        assert len(calls)==len(outputs)
        for call,result in zip(calls,outputs):
            assert call['name']=='read_file'
            name=str(call.get('args',{}).get('Path','')).strip('"')
            if name.lower().endswith('.jpg') and result.get('status')=='DONE':
                assert 'Showing binary file of type image/jpeg' in result.get('content','')
                pictures.append({'path':name,'tool_step':e['step_index'],'result_step':result['step_index'],'media':result.get('media')})
    return {'actual_image_reads':pictures,'checkpoint_steps':[e['step_index'] for e in selected if e.get('type')=='CHECKPOINT'],
            'raw_usage':[{k:e.get(k) for k in ['step_index','created_at','input_tokens','cache_read_tokens','output_tokens']} for e in selected if any(k in e for k in ['input_tokens','cache_read_tokens','output_tokens'])],
            'scope':'Original raw CLI fields; no hidden reasoning copied, counters not normalized/summed, billing unknown.'}


def submit():
    assert not REPAIR.exists(), 'Existing repair; collect its request, never duplicate'
    old=read(FOLDER/'dispatch.json');answer=C.bridge('result',old['id'],'--wait-ms','1000');assert answer['state']=='completed'
    assert read(ROOT/'progress.json')['validated_frames']==24 and not (FOLDER/'validated.json').exists()
    state=next(s for s in C.bridge('status','--json') if s['id']==trial.context.SESSION)
    assert state['connection']=='connected' and state['fullyIdle'] and state['state']=='idle';C.session()
    assert not [v for p in (C.BRIDGE/'requests').glob('*.json') if (v:=read(p)).get('to')==trial.context.SESSION and v.get('state') not in ('completed','failed','rejected')]
    REPAIR.mkdir();schema=output_schema(2);dump(REPAIR/'output-schema.json',schema)
    original=read(FOLDER/'validation-result.json')
    dump(REPAIR/'decision.json',{'created_at':datetime.now(timezone.utc).isoformat(),'reason':'Completed original response drifted to another root/event schema; strict validator rejected before commit.',
         'original_protocol_sha256':trial.sha(ROOT/'protocol.json'),'original_max_bridge_batches':4,
         'bounded_addendum':{'accepted_label_batches':4,'maximum_schema_corrections':1,'maximum_total_bridge_sends':5},
         'not_a_budget_reset':'One bounded correction within user-authorized existing subscription labeling route; no API/RunPod/new model process. Original plan and raw cumulative counters preserved, billing unknown.',
         'original_dispatch_id':old['id'],'original_response_sha256':hashlib.sha256(original['result'].encode()).hexdigest(),
         'new_code_sha256':trial.sha(Path(__file__)),'image_plan':'Reread same12 actual images for correction; unique target count remains38, repeated visits recorded separately.',
         'causality':'Checkpoint occurrence, if present, is temporal evidence only; schema drift cause not established.'})
    dump(REPAIR/'rejected-attempt-evidence.json',tool_evidence(old,original['result_source']['step_index']))
    prompt=f'''Same existing conversation and same video. Your COMPLETE response to request {old['id']} for samples24..35 was preserved but REJECTED: you returned a different root/event schema (event_type/quantity/materials_involved etc). No frame in that batch was committed; do not claim36complete.
This is ONE bounded schema correction, not a new video/run. FIRST read_file exact JSON Schema {(REPAIR/'output-schema.json').as_posix()} and original compact input {(FOLDER/'input.json').as_posix()}. Actually reread EACH of its12 image_absolute_path values in chronological order, then reread schema and metadata before final. If any display is truncated use line ranges; never guess field names, hashes/PTS or paths.
Return JSON matching that exact schema: only12 root keys and exactly8keys per event_assertions object. Use event_kind, material_appearance, visible_quantity; no alias fields, confidence, heat_setting or provider_reported fields. The schema is authoritative. Copy IDs/hash/PTS exactly from input. actual_model/actual_thinking_level/usage must be null; provider actual remains unverified.
Preserve recipe-stage-events-v1 and event-first-v2 semantics: label=event_label for current visible transfer/addition/removal/control/lid/other, otherwise label=stage_label and event_label=null. Uncertain ingredient species => appearance_only/ingredient_identity=null and generic visible appearance language. Never assert hidden heat/quantity. Detailed English description and context_summary24..35 only. Old/human labels are not truth; do not read them or future frames36..37.
No file edits/shell/API/model/session/permission/Git operations. Output JSON only, then stay idle; Codex will validate and request final2frames separately.'''
    (REPAIR/'prompt.txt').write_text(prompt,encoding='utf-8',newline='\n')
    r=subprocess.run(['cmd','/c',str(C.CLI),'bridge','send','--to',trial.context.SESSION,'--wait-ms','1000'],cwd=C.REPO,input=prompt,capture_output=True,text=True,encoding='utf-8',timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
    dump(REPAIR/'dispatch.raw.json',{'returncode':r.returncode,'stdout':r.stdout,'stderr':r.stderr});assert r.returncode==0,'Refused/uncertain send; no blind retry'
    dispatch=json.loads(r.stdout);dump(REPAIR/'dispatch.json',dispatch);print(json.dumps({'schema_correction_submitted':dispatch['id'],'total_bridge_limit':5}))


def safe_make(index):
    assert index==3, 'Only final2 new frames authorized by this recovery helper'
    trial.make_chunk(index);folder=ROOT/'chunks'/f'{index:03d}'
    dump(folder/'output-schema.json',output_schema(index))
    for name in ['input.json','prompt-provenance.json']:
        (folder/('pre-schema-'+name)).write_bytes((folder/name).read_bytes())
    context=read(folder/'input.json');context.pop('context_cache_key')
    context.update(output_schema_path=(folder/'output-schema.json').as_posix(),output_schema_sha256=trial.sha(folder/'output-schema.json'),transport_schema_version=1)
    context['context_cache_key']=trial.digest(context)
    (folder/'input.json').write_text(json.dumps(context,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
    p=folder/'prompt.txt';(folder/'pre-schema-prompt.txt').write_bytes(p.read_bytes())
    extra=f'\nIMPORTANT transport schema recovery: also read_file {(folder/"output-schema.json").as_posix()} before images and again before final. It is the authoritative exact12root/8event-key schema. Do not invent aliases from compressed context. All other policy/image/identity requirements above remain in force.\n'
    p.write_text(p.read_text(encoding='utf-8')+extra,encoding='utf-8',newline='\n')
    provenance=read(folder/'prompt-provenance.json');provenance.update(prompt_sha256=trial.sha(p),input_sha256=trial.sha(folder/'input.json'),
        context_cache_key=context['context_cache_key'],transport_schema_sha256=trial.sha(folder/'output-schema.json'))
    (folder/'prompt-provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
    dump(folder/'transport-schema-addendum.json',{'code_sha256':trial.sha(Path(__file__)),'output_schema_sha256':trial.sha(folder/'output-schema.json'),
          'effective_prompt_sha256':trial.sha(p),'base_prompt_sha256':trial.sha(folder/'pre-schema-prompt.txt'),'changed_before_first_send':True})


def collect_and_finish():
    dispatch=read(REPAIR/'dispatch.json');answer=C.bridge('result',dispatch['id'],'--wait-ms','1000')
    if answer['state']!='completed':print(json.dumps({'state':answer['state']}));return
    assert not (FOLDER/'validated.json').exists(), 'Repair already committed; inspect cursor rather than repeating'
    dump(REPAIR/'bridge-result.json',answer);path,entries=C.transcript(full=True)
    candidates=[e for e in entries if e.get('step_index',-1)>=dispatch['baseline'] and e.get('type')=='PLANNER_RESPONSE' and e.get('content','').strip().startswith('{')]
    assert candidates;final=candidates[-1];json.loads(final['content']);answer['result']=final['content']
    answer['result_source']={'kind':'original transcript_full response','transcript':str(path),'step_index':final['step_index'],'sha256':hashlib.sha256(final['content'].encode()).hexdigest()}
    dump(REPAIR/'validation-result.json',answer);strict_validate(2,REPAIR/'validation-result.json')
    dump(REPAIR/'collection-code.json',{'code_sha256':trial.sha(Path(__file__)),'submitted_code_sha256':read(REPAIR/'decision.json')['new_code_sha256'],
         'scope':'Final2 prompt assembly gains schema reference before first send; original correction submission source retained separately.'})
    # The rejected original dispatch/result stay at their original paths. This explicit
    # accepted-source pointer selects the corrected attempt for receipt generation.
    dump(FOLDER/'accepted-files.json',{'dispatch':'schema-repair/dispatch.json','validation_result':'schema-repair/validation-result.json',
         'reason':'One schema correction; rejected original files immutable.','rejected_dispatch_sha256':trial.sha(FOLDER/'dispatch.json'),
         'rejected_validation_result_sha256':trial.sha(FOLDER/'validation-result.json')})
    original_read=C.read
    def accepted_read(p):
        resolved=Path(p).resolve()
        if resolved==(FOLDER/'dispatch.json').resolve():return original_read(REPAIR/'dispatch.json')
        if resolved==(FOLDER/'validation-result.json').resolve():return original_read(REPAIR/'validation-result.json')
        return original_read(p)
    C.read=accepted_read;C.ROOT=ROOT;C.REPO=trial.WS/'S15P31E109';C.WORKSPACE=trial.WS
    C.finalize(2)
    C.make_chunk=safe_make;C.validate=strict_validate
    C.run()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['submit','collect-finish']);args=p.parse_args()
    guard=ROOT.parent/'existing-agy-session.lock';fd=os.open(guard,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as f:json.dump({'pid':os.getpid(),'session_id':trial.context.SESSION,'action':'bounded-schema-recovery'},f)
        submit() if args.action=='submit' else collect_and_finish()
    finally:guard.unlink()
