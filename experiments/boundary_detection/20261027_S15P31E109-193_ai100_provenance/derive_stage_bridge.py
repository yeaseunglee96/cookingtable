"""One conservative interval-grouping candidate; original AI observations stay intact."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'runs/ec1'
ROOT=HERE/'runs/bridge1'


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,d):
    with p.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)


def freeze():
    if (ROOT/'protocol.json').exists():print('Existing frozen rule, no duplicate condition');return
    cursor=read(SOURCE/'progress.json');ROOT.mkdir(exist_ok=False)
    dump(ROOT/'protocol.json',{'created_at':datetime.now(timezone.utc).isoformat(),'run_id':'stage-consistency-bridge-v1',
         'question':'Can exact-evidence continuity remove a short stage gap between identical transfer groups without altering any recognized addition/control event?',
         'rule':{'max_stage_gap_frames':2,'endpoint_event_kind':'transfer','gap_event_kind':'stage',
                 'same_nonempty_endpoint_fields':['event_label','material_appearance'],
                 'same_endpoint_fields':['ingredient_identity','identity_status'],
                 'same_stage_label_at_endpoints_and_all_gap_frames':True},
         'source_run':'ai100-train-ab09-event-first-v2','source_protocol_sha256':sha(SOURCE/'protocol.json'),
         'exposure':{'completed_frames_available_at_rule_freeze':cursor['validated_frames'],'inspected_before_design':'First12 v2 frames; one-frame stage gap between identical white-piece transfers observed. Not a blind rule choice.',
                     'prefix_validated_sha256':{str(c['chunk_index']):sha(SOURCE/'chunks'/f"{c['chunk_index']:03d}"/'validated.json') for c in cursor['chunks']}},
         'code_sha256':sha(Path(__file__)),'new_model_calls':0,'new_training_fits':0,
         'meaning':'Derived interval-grouping proposal only, not a replacement frame observation, semantic/human truth, or new model label.',
         'limits':'Single frozen2frame rule, no parameter sweep. No bridging unknown/addition/removal/control/lid/other gaps, different materials or different stages.'})
    print('Frozen2frame same-stage/identical-transfer grouping rule; first12frames informed design')


def derive():
    protocol=read(ROOT/'protocol.json');cursor=read(SOURCE/'progress.json');assert cursor['validated_frames']==cursor['total_frames']==38 and cursor['pending_request'] is None
    assert sha(SOURCE/'protocol.json')==protocol['source_protocol_sha256']
    start=time.perf_counter();obs=[];events=[];hashes={}
    for chunk in cursor['chunks']:
        p=SOURCE/'chunks'/f"{chunk['chunk_index']:03d}"/'validated.json';d=read(p);hashes[str(chunk['chunk_index'])]=sha(p);obs.extend(d['observations']);events.extend(d['event_assertions'])
    assert [x['sample_index'] for x in obs]==[x['sample_index'] for x in events]==list(range(38))
    for k,v in protocol['exposure']['prefix_validated_sha256'].items():assert hashes[k]==v
    grouping=[o['label'] for o in obs];changes=[]
    for left,a in enumerate(events[:-2]):
        if a['event_kind']!='transfer':continue
        right=left+1
        while right<len(events) and events[right]['event_kind']=='stage':right+=1
        gap=right-left-1
        if not 1<=gap<=protocol['rule']['max_stage_gap_frames'] or right>=len(events):continue
        b=events[right]
        if b['event_kind']!='transfer':continue
        if not all(a[k] and a[k]==b[k] for k in protocol['rule']['same_nonempty_endpoint_fields']):continue
        if not all(a[k]==b[k] for k in protocol['rule']['same_endpoint_fields']):continue
        if not all(e['stage_label']==a['stage_label'] for e in events[left:right+1]):continue
        for i in range(left+1,right):
            assert events[i]['event_kind']=='stage'
            changes.append({'sample_index':i,'before_group_label':grouping[i],'after_group_label':a['event_label'],
                            'left_transfer_frame':left,'right_transfer_frame':right,'underlying_stage':a['stage_label'],
                            'scope':'Grouping proposal spans pause; original frame observation remains stage, not asserted to be a visible transfer.'})
            grouping[i]=a['event_label']
    def groups(labels):
        values=[]
        for i,label in enumerate(labels):
            if values and values[-1]['label']==label:values[-1]['end_s']=min(i+1,37.5);values[-1]['last_sample_index']=i
            else:values.append({'start_s':float(i),'end_s':min(i+1,37.5),'label':label,'first_sample_index':i,'last_sample_index':i})
        return values
    for i,e in enumerate(events):
        if e['event_kind']!='stage':assert grouping[i]==obs[i]['label'], 'Recognized event altered'
    original=groups([o['label'] for o in obs]);candidate=groups(grouping)
    value={'schema_version':'robotable.context-stage-bridge-candidate.v1','created_at':datetime.now(timezone.utc).isoformat(),
           'source_video_sha256':read(SOURCE/'protocol.json')['video_sha256'],'source_run':'ai100-train-ab09-event-first-v2',
           'source_validated_chunk_sha256':hashes,'rule_protocol_sha256':sha(ROOT/'protocol.json'),
           'raw_exact_string_groups':original,'derived_interval_groups':candidate,'grouping_changes':changes,
           'recognized_event_frame_labels_unchanged':True,'original_frame_observations_edited':False,'human_reviewed':False,
           'raw_groups_count':len(original),'derived_groups_count':len(candidate),'new_model_calls':0,
           'measured_seconds':time.perf_counter()-start,'measured_scope':'Read validated JSON/hash/derive interval groups only; no decode/model/service clock.',
           'limitations':['Model supplied event/stage/material assertions remain unreviewed and may be wrong.','Rule designed after viewing first12frames; exposed development corrective proposal, not independent generalization.',
                          'Fewer groups is not evidence of higher semantic accuracy. No source label or model observation overwritten.']}
    dump(ROOT/'result.json',value);print(json.dumps({k:value[k] for k in ['raw_groups_count','derived_groups_count','grouping_changes','measured_seconds']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['freeze','derive']);a=p.parse_args();freeze() if a.action=='freeze' else derive()
