"""One bounded retrospective image audit in the same existing conversation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import subprocess
import sys

from prepare_context import OLD, ROOT, dump, sha
sys.path.insert(0,str(OLD))
import continue_labeling as transport

FOLDER=ROOT/'event-audit-v1'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['submit','collect']);args=parser.parse_args()
    read=transport.read
    if args.action=='submit':
        assert not FOLDER.exists(), 'Audit exists; inspect it, never duplicate submission'
        state=next(s for s in transport.bridge('status','--json') if s['id']==transport.SESSION)
        assert state['connection']=='connected' and state['fullyIdle'] and state['state']=='idle'
        transport.session()
        assert not [d for p in (transport.BRIDGE/'requests').glob('*.json') if (d:=read(p)).get('to')==transport.SESSION and d.get('state') not in ('completed','failed','rejected')]
        protocol=read(ROOT/'protocol.json');request=read(protocol['request_path'])
        jobs=[{k:j[k] for k in ['sample_index','target_time_s','original_pts','original_pts_time_s','frame_sha256','image_absolute_path']} for j in request['jobs'][12:24]]
        FOLDER.mkdir()
        dump(FOLDER/'input.json',{'video_sha256':protocol['video_sha256'],'session_id':transport.SESSION,'conversation_id':transport.CONVERSATION,
             'mode':'retrospective-event-audit-not-new-forward-labeling','chunk_index':100,'jobs':jobs,'policy':protocol['policy_text'],
             'primary_draft_sha256':sha(ROOT/'contextual-label-draft.json'),'prior_draft_used_as_human_truth':False})
        prompt=f'''Same existing conversation, same37.5second video {protocol['video_sha256']}. Primary38frame draft is complete and preserved.
Perform ONE retrospective audit of target12..23s in chronological order, to check brief transfers/additions and simultaneous actions against recipe-stage-events-v1. This is not a new video or a forward continuation; do not apply the end-of-video state to these earlier images. Do not read old/human labels or unrelated files.
FIRST read_file this compact metadata/policy: {(FOLDER/'input.json').as_posix()}. Then actually read_file EVERY image_absolute_path in listed chronological order. Re-read input metadata before final JSON. Evidence must be visible in these images; item identity/quantity/heat uncertain => say uncertain. Do not invent an event just because asked to audit one. Do not merge distinct visible brief transfer/addition events merely to stabilize a stage. Current stage can continue in description during a brief event.
Return ONLY JSON schema robotable-agy-context-labels-v1 with video_sha256/session_id/conversation_id copied exactly, chunk_index100, observations exactly12: sample_index/frame_sha256/target_time_s/original_pts/original_pts_time_s copied exactly, English label and detailed description. context_summary must explain which brief event transitions you do or do not observe, their uncertainty and the scope12..23 only. actual_model/actual_thinking_level/usage null unless provider-runtime proven. No writes, shell/model/API/permission/Git operations. Your output is an unreviewed audit proposal and does not replace the saved primary draft. After output stay idle in this same conversation.'''
        (FOLDER/'prompt.txt').write_text(prompt,encoding='utf-8')
        dump(FOLDER/'idle-before-send.json',state)
        r=subprocess.run(['cmd','/c',str(transport.CLI),'bridge','send','--to',transport.SESSION,'--wait-ms','1000'],cwd=transport.REPO,input=prompt,capture_output=True,text=True,encoding='utf-8',timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
        dump(FOLDER/'dispatch.raw.json',{'returncode':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
        assert r.returncode==0, 'Refused/unknown send; no blind retry'
        dispatch=json.loads(r.stdout);dump(FOLDER/'dispatch.json',dispatch);print(json.dumps({'submitted':dispatch['id'],'images':12}));return
    dispatch=read(FOLDER/'dispatch.json');answer=transport.bridge('result',dispatch['id'],'--wait-ms','1000')
    if answer['state']!='completed':print(json.dumps({'state':answer['state']}));return
    if not (FOLDER/'bridge-result.json').exists():dump(FOLDER/'bridge-result.json',answer)
    path,entries=transport.transcript(full=True)
    finals=[e for e in entries if e.get('step_index',-1)>=dispatch['baseline'] and e.get('type')=='PLANNER_RESPONSE' and e.get('content','').strip().startswith('{')]
    assert finals
    final=finals[-1];value=json.loads(final['content']);context=read(FOLDER/'input.json')
    for k in ['video_sha256','session_id','conversation_id','chunk_index']:assert value[k]==context[k]
    assert value['schema_version']=='robotable-agy-context-labels-v1' and len(value['observations'])==12
    for frame,job in zip(value['observations'],context['jobs']):
        assert set(frame)=={'sample_index','target_time_s','original_pts','original_pts_time_s','frame_sha256','label','description'}
        assert all(frame[k]==job[k] for k in set(frame)-{'label','description'}) and sha(__import__('pathlib').Path(job['image_absolute_path']))==frame['frame_sha256']
        assert isinstance(frame['label'],str) and frame['label'].strip() and isinstance(frame['description'],str) and len(frame['description'])>=20
    assert all(value.get(k) is None for k in ['actual_model','actual_thinking_level','usage'])
    selected=[e for e in entries if dispatch['baseline']<=e.get('step_index',-1)<=final['step_index']]
    successful=[];failed=[]
    for i,e in enumerate(selected):
        calls=e.get('tool_calls',[]);outputs=[]
        if not calls:continue
        for following in selected[i+1:]:
            if following.get('type') in ('PLANNER_RESPONSE','USER_INPUT'):break
            if following.get('type')=='GENERIC':outputs.append(following)
        assert len(outputs)==len(calls), 'Tool result count differs; inspect original transcript'
        for call,o in zip(calls,outputs):
            assert call.get('name')=='read_file', 'Unexpected tool; do not accept or continue'
            p=str(call.get('args',{}).get('Path','')).strip('"')
            if p and p.lower().endswith('.jpg'):
                if 'Showing binary file of type image/jpeg' in o.get('content','') and o.get('status')=='DONE':successful.append({'path':p,'planner_step':e['step_index'],'output_step':o['step_index'],'media':o.get('media')})
                else:failed.append({'path':p,'planner_step':e['step_index']})
    normalized=lambda p:p.replace('\\','/').lower()
    assert [normalized(j['image_absolute_path']) for j in context['jobs']]==[normalized(x['path']) for x in successful], 'Actual image order/count differs; do not accept self report'
    dump(FOLDER/'validated-proposal.json',value)
    dump(FOLDER/'evidence.json',{'created_at':datetime.now(timezone.utc).isoformat(),'bridge_request_id':dispatch['id'],'session_id':transport.SESSION,'conversation_id':transport.CONVERSATION,
         'actual_image_reads':successful,'failed_image_reads':failed,'response_original_step':final['step_index'],'response_sha256':hashlib.sha256(final['content'].encode()).hexdigest(),
         'usage_raw':[{k:e.get(k) for k in ['step_index','created_at','input_tokens','cache_read_tokens','output_tokens']} for e in selected if any(k in e for k in ['input_tokens','cache_read_tokens','output_tokens'])],
         'usage_semantics':'Raw CLI counters, not billing/per-frame model calls, no sum/delta normalization','primary_draft_unchanged':sha(ROOT/'contextual-label-draft.json')==context['primary_draft_sha256'],
         'human_reviewed':False,'auto_applied_to_primary':False})
    print(json.dumps({'status':'validated-unreviewed-audit-proposal','request_id':dispatch['id'],'images':len(context['jobs']),'summary':value['context_summary']}))


if __name__=='__main__':main()
