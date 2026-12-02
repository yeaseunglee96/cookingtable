"""Collect a submitted same-conversation correction; never sends a new prompt."""
import hashlib
import time
from pathlib import Path
from context_driver import ROOT, SESSION, CONVERSATION, read, dump, validate
from continue_labeling import bridge, transcript, persist_progress


def main():
    folder = ROOT/'chunks/006'
    repair = folder/'repair'
    dispatch = read(repair/'dispatch.json')
    while True:
        response = bridge('result',dispatch['id'],'--wait-ms','1000')
        if response['state']=='completed':
            break
        if response['state'] not in ('submitted','sending','unknown'):
            raise RuntimeError('Correction request failed; preserve record and inspect')
        time.sleep(5)
    dump(repair/'bridge-result.json',response)
    path, entries = transcript(full=True)
    selected = [e for e in entries if e.get('step_index',-1)>=dispatch['baseline']]
    final = next(e for e in reversed(selected) if e.get('type')=='PLANNER_RESPONSE' and e.get('content','').strip().startswith('{'))
    response['result']=final['content']
    response['result_source']={'kind':'original transcript_full correction','transcript':str(path),
        'step_index':final['step_index'],'sha256':hashlib.sha256(final['content'].encode()).hexdigest()}
    dump(repair/'validation-result.json',response)
    result=validate(6,repair/'validation-result.json')
    frame82=next(r for r in result['observations'] if r['sample_index']==82)
    assert 'medium heat' not in frame82['description'].lower()
    tools=[]
    for i,e in enumerate(selected):
        for tc in e.get('tool_calls',[]):
            assert tc['name']=='read_file'
            name=str(tc.get('args',{}).get('Path','')).strip('"')
            next_event=selected[i+1] if i+1<len(selected) else {}
            tools.append({'step':e['step_index'],'path':name,'result_step':next_event.get('step_index'),
                'jpeg_binary_result':'Showing binary file of type image/jpeg' in next_event.get('content',''),
                'media':next_event.get('media')})
    context=read(folder/'input.json')
    image82=context['jobs'][10]['image_absolute_path']
    assert any(t['path']==image82 and t['jpeg_binary_result'] for t in tools)
    assert any(t['path']==(repair/'metadata-table.json').as_posix() for t in tools)
    dump(repair/'tool-evidence.json',{'request_id':dispatch['id'],'session_id':SESSION,'conversation_id':CONVERSATION,'tools':tools})
    counters=[{k:e.get(k) for k in ['step_index','created_at','input_tokens','cache_read_tokens','output_tokens']}
        for e in selected if any(k in e for k in ['input_tokens','cache_read_tokens','output_tokens'])]
    dump(repair/'usage.raw.json',{'records':counters,'semantics':'Original CLI records only; not normalized/summed/billed; unknown remains null'})
    dump(folder/'repair-provenance.json',{'request_id':dispatch['id'],'session_id':SESSION,'conversation_id':CONVERSATION,'pid':25144,
        'reason':'Four generated SHA copies failed exact identity validation; unsupported medium-heat assertion in frame82 required reassessment.',
        'original_rejected_result':'validation-result.json','corrected_result':'repair/validation-result.json',
        'source_sha256':response['result_source']['sha256'],'actual_reinspection':'frame82 read_file JPEG tool result',
        'labels_changed_by_codex':False,'human_reviewed':False})
    progress=read(ROOT/'progress.json');progress.update(phase='correction_validated_ready_to_commit',pending_request=None);persist_progress(progress)
    print('Same-session correction validated; original rejection preserved. Ready to commit chunk6 and continue.',flush=True)


if __name__=='__main__':
    main()
