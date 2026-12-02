"""Record incomplete image reads; never fill missing observations by inference."""
from pathlib import Path
import os
import continuation_runner as p
import run as base

def main():
    state=base.read(p.ROOT/'worker-state/w0.json')
    assert state['active_request_id']=='c74de842-3a25-4bf7-80f3-0c811dfff360'
    profile=base.read(p.ROOT/'parallel-assignment.json')['workers']['w0']
    session=base.read(Path.home()/'.axmap/bridge/sessions'/f"{profile['session_id']}.json")
    entries=[base.json.loads(x) for x in Path(session['transcript']).with_name('transcript_full.jsonl').read_text('utf8').splitlines() if x.strip()]
    marker='[axMap request '+state['active_request_id']+']'
    start=next(i for i,e in enumerate(entries) if e.get('type')=='USER_INPUT' and marker in str(e.get('content','')))
    selected=entries[start:];seen=[];reads=[]
    for i,e in enumerate(selected):
        calls=e.get('tool_calls',[])
        if not calls:continue
        following=[]
        for after in selected[i+1:]:
            if after.get('type') in ('PLANNER_RESPONSE','USER_INPUT'):break
            if after.get('type')=='GENERIC':following.append(after)
        assert len(calls)==len(following)
        for call,out in zip(calls,following):
            path=str(call.get('args',{}).get('Path','')).strip('"')
            if call['name']=='read_file' and path.lower().endswith('.jpg') and out.get('status')=='DONE' and 'Showing binary file of type image/jpeg' in str(out.get('content','')):
                reads.append(path)
                if path not in seen:seen.append(path)
    folder=p.ROOT/'clips'/state['active_clip']/'chunks'/str(state['active_chunk']).zfill(3)
    manifest=base.read(folder/'input.json');norm=lambda v:os.path.normcase(os.path.normpath(v))
    expected=[j['image_absolute_path'] for j in manifest['jobs']]
    actual={norm(x) for x in seen}
    missing=[j['sample_index'] for j in manifest['jobs'] if norm(j['image_absolute_path']) not in actual]
    assert [norm(x) for x in seen]!=[norm(x) for x in expected]
    p.write(folder/'image-coverage-rejection.json',{'at':p.now(),'request_id':state['active_request_id'],
      'status':'rejected_image_coverage_or_order','expected_images':len(expected),'actual_successful_image_reads':len(reads),
      'first_unique_successful_reads':seen,'missing_sample_indices':missing,
      'all_expected_images_read':not bool(missing),'first_read_order_matches':False,
      'accepted_as_label':False,'human_reviewed':False,'new_model_requests':0,'missing_frames_not_inferred':True})
    p.write(p.ROOT/'w2-recovery-attempts.json',{'at':p.now(),'request_id':'66967924-7fcc-4a38-b484-c108113f2871',
      'attempts':[{'stage':'helper parse','result':'SyntaxError in quoted expected-command literal; no model/tool command executed; corrected'},
                  {'stage':'strict own-history-only recovery','result':'Rejected additional previous same-clip chunks/002/input.json read; derived source preserved'},
                  {'stage':'exact own-history plus prior-input quarantine','result':'Structure recovered;protocol_compliant false;no normal reference approval'}],
      'new_model_requests':0,'shell_command_replayed':False,'raw_labels_changed':False})
    print('w0 rejected;missing sample indices',missing,'expected',len(expected),'actual reads',len(reads))

if __name__=='__main__':main()
