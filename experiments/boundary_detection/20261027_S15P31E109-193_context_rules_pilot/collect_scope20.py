"""Public-response collector with explicit supplied-image re-read accounting.

Derived from the historical collector by derive_collector20.py. Keeps raw
responses and receipts even when schema validation fails. Never accepts an
unprovided image or substitutes confidence for visibility.
"""
from run import *

def put(path,value):
    path=Path(path)
    if path.exists():
        assert read(path)==value, 'Existing evidence differs; never overwrite'
    else:dump(path,value)

def verify_reads(observed,expected):
    actual=[os.path.normcase(os.path.normpath(p)) for p in observed]
    expected=[os.path.normcase(os.path.normpath(p)) for p in expected]
    first=[]
    for path in actual:
        assert path in expected, 'Unexpected image outside supplied input'
        if path not in first:first.append(path)
    assert first==expected, 'Missing or out-of-order first image reads'
    return len(actual)-len(first)

def collect(ROOT,index,validate):
    folder=ROOT/'chunks'/f'{index:03d}';dispatch=read(folder/'dispatch.json')
    if (folder/'validated.json').exists():print('Already validated; no new request');return
    result=bridge('result',dispatch['id'],'--wait-ms','1000')
    if result['state']!='completed': print(json.dumps({'chunk':index,'state':result['state']}));return
    if not (folder/'bridge-result.json').exists():put(folder/'bridge-result.json',result)
    s=session();assert s.get('conversationId') and s.get('transcript')
    previous_folder=ROOT/'chunks'/f'{index-1:03d}'
    if index:assert read(previous_folder/'image-tool-evidence.json')['conversation_id']==s['conversationId']
    log=Path(s['transcript']).with_name('transcript_full.jsonl')
    text=log.read_text('utf8');entries=[json.loads(l) for l in text.splitlines() if l.strip()]
    marker=f"[axMap request {dispatch['id']}]"
    start=next(i for i,e in enumerate(entries) if e.get('type')=='USER_INPUT' and marker in str(e.get('content','')))
    selected=entries[start:]
    finals=[(i,e) for i,e in enumerate(selected) if e.get('type')=='PLANNER_RESPONSE' and e.get('status')=='DONE' and not e.get('tool_calls') and str(e.get('content','')).strip().startswith(('{','```'))]
    assert finals,'No full public final response in transcript'
    assert not any(e.get('type')=='USER_INPUT' for e in selected[1:finals[-1][0]+1]), 'Other user input superseded this request'
    raw=str(finals[-1][1]['content']).strip()
    assert raw[:256]==str(result['result']).strip()[:256], 'Bridge preview/full response prefix mismatch'
    original_response=raw
    if raw.startswith('```'):raw=re.sub(r'^```(?:json)?\s*|\s*```$','',raw)
    value=json.loads(raw);manifest=read(folder/'input.json')
    put(folder/'raw-output.json',value)
    put(folder/'full-public-response.json',{'request_id':dispatch['id'],'step_index':finals[-1][1].get('step_index'),
      'content':original_response,'sha256':hashlib.sha256(original_response.encode()).hexdigest(),
      'bridge_preview_chars':len(str(result['result'])),'full_public_chars':len(original_response),
      'bridge_preview_differs':original_response!=str(result['result']).strip()})
    selected=selected[:finals[-1][0]+1]
    observed=[];failed=[];metadata_reads=[]
    for i,e in enumerate(selected):
        calls=e.get('tool_calls',[])
        if not calls:continue
        following=[]
        for o in selected[i+1:]:
            if o.get('type') in ('PLANNER_RESPONSE','USER_INPUT'):break
            if o.get('type')=='GENERIC':following.append(o)
        assert len(calls)==len(following),'Cannot attribute tool responses'
        for call,output in zip(calls,following):
            assert call['name']=='read_file','Unexpected tool beyond read_file'
            path=str(call.get('args',{}).get('Path','')).strip('"')
            if path.lower().endswith('.jpg'):
                receipt={'path':path,'tool_step':e.get('step_index'),'result_step':output.get('step_index'),'status':output.get('status')}
                if output.get('status')=='DONE' and 'Showing binary file of type image/jpeg' in str(output.get('content','')):observed.append(receipt)
                else:failed.append(receipt)
            else:metadata_reads.append(path)
    norm=lambda p:os.path.normcase(os.path.normpath(p))
    expected=[norm(j['image_absolute_path']) for j in manifest['jobs']]
    rereads=verify_reads([x['path'] for x in observed],expected)
    unexpected_metadata=[p for p in metadata_reads if norm(p)!=norm(str(folder/'input.json'))]
    prior_clip=ROOT.parent/'95baae1cfdfba93f6dc9a88d1dd03cab5272076dd67e2796f78cf5bcc326d970'
    quarantined_paths={norm(s['transcript']),norm(str(prior_clip/'chunks/002/input.json')),norm(str(prior_clip/'chunks/003/input.json'))}
    assert all(norm(p) in quarantined_paths for p in unexpected_metadata), 'Unexpected external metadata/reference file'
    if unexpected_metadata:
        put(folder/'scope-violation.json',{'request_id':dispatch['id'],'status':'quarantined_input_scope_deviation',
          'unexpected_metadata_paths':unexpected_metadata,'protocol_compliant':False,'replacement_reference_eligible':False,
          'transcript_contents_not_copied':True,'additional_labeling_requests':0})
    for j in manifest['jobs']:assert sha(Path(j['image_absolute_path']))==j['frame_sha256']
    put(folder/'image-tool-evidence.json',{'request_id':dispatch['id'],'session_id':SESSION,'pid':PID,'conversation_id':s['conversationId'],
      'protocol_compliant':not bool(unexpected_metadata),'unexpected_metadata_paths':unexpected_metadata,'actual_image_reads':observed,'failed_image_reads':failed,'reread_count':rereads,'metadata_reads':metadata_reads,'public_response_sha256':hashlib.sha256(str(result['result']).encode()).hexdigest(),
      'raw_cli_counters':[{k:e.get(k) for k in ('step_index','created_at','input_tokens','cache_read_tokens','output_tokens')} for e in selected if any(k in e for k in ('input_tokens','cache_read_tokens','output_tokens'))],
      'usage_semantics':'Unnormalized CLI counters, not billed tokens or per-call usage; provider identity and bill remain unknown',
      'human_reviewed':False})
    value['protocol_compliant']=not bool(unexpected_metadata)
    value['replacement_reference_eligible']=False
    try:validate(value,manifest)
    except Exception as error:
        put(folder/'validation-error.json',{'status':'rejected_schema','error':type(error).__name__+': '+str(error),'accepted_as_label':False})
        raise
    put(folder/'validated.json',value)
    print(json.dumps({'chunk':index,'validated_images':len(observed),'events':len(value['events']),'conversation_id':s['conversationId']}))
