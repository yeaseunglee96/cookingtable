"""One corrective request: retain ladle phases/repetitions for downstream S3/S4."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import run as base

HERE=Path(__file__).resolve().parent
OLD=HERE/'runs/rules-v3-ab09'
ROOT=HERE/'runs/repetition-v4-ab09'
CONVERSATION='3c08ffde-be94-4ef0-a132-5c2569f74f34'
PHASES={'ladle_fill','loaded_transport','pour','return','idle','uncertain'}
POSITIVE=PHASES-{'idle','uncertain'}
base.ROOT=ROOT


def validate(value,manifest):
    assert value['schema_version']=='context-action-occurrences-v4'
    assert value['video_sha256']==base.SOURCE_ID and value['chunk_index']==0
    ids=[j['sample_index'] for j in manifest['jobs']]
    assert [o['sample_index'] for o in value['observations']]==ids
    by_id={o['sample_index']:o for o in value['observations']}
    for o in value['observations']:
        assert o['phase'] in PHASES and o['visibility'] in ('observed','uncertain','not_visible')
        assert all(isinstance(o[k],str) and o[k].strip() for k in ('stage','action','description'))
        if o['visibility']!='observed':assert o['phase'] in ('uncertain','idle')
    covered=[]
    for n,e in enumerate(value['events'],1):
        assert e['occurrence_id']==n and e['phase'] in POSITIVE and e['kind']=='transfer'
        assert type(e['first_sample']) is int and type(e['last_sample']) is int
        assert ids[0]<=e['first_sample']<=e['last_sample']<=ids[-1]
        interval=list(range(e['first_sample'],e['last_sample']+1))
        assert e['evidence_samples']==interval
        assert all(by_id[i]['phase']==e['phase'] and by_id[i]['visibility']=='observed' for i in interval), 'Merged across a phase change'
        covered.extend(interval)
    assert sorted(covered)==[i for i in ids if by_id[i]['phase'] in POSITIVE], 'Missing or overlapping action occurrence'
    assert value['handoff']['last_sample_index']==ids[-1]
    assert value['actual_model'] is None and value['usage'] is None


def submit():
    assert not (ROOT/'protocol.json').exists(),'Corrective request already prepared; no automatic repeat'
    state=next(x for x in base.bridge('status','--json') if x['id']==base.SESSION)
    assert state['connection']=='connected' and state['fullyIdle'] and state['conversationId']==CONVERSATION
    assert base.session()['conversationId']==CONVERSATION
    for p in (Path.home()/'.axmap/bridge/requests').glob('*.json'):
        old=base.read(p)
        assert not (old.get('to')==base.SESSION and old.get('state') in ('sending','submitted','unknown'))
    jobs=[j for j in base.read(OLD/'frames.json')['jobs'] if 22<=j['sample_index']<=37]
    assert len(jobs)==16
    for j in jobs:assert base.sha(j['image_absolute_path'])==j['frame_sha256']
    folder=ROOT/'chunks/000';folder.mkdir(parents=True,exist_ok=False)
    base.dump(ROOT/'protocol.json',{'jira':'S15P31E109-193','run_id':'repetition-v4-ab09','created_at':datetime.now(timezone.utc).isoformat(),
      'source_sha256':base.SOURCE_ID,'split':'train','human_reviewed':False,'selection':'Same known TRAIN source, retrospective samples22..37 only',
      'reason':'User corrected v3: this labeling stage must retain action transitions/repetitions; downstream S3/S4 decide merging.',
      'prior_exposure':'Same AGY conversation already labeled full38 under v3; corrective trial is not blind or independent.',
      'previous_run_summary_sha256':base.sha(OLD/'summary.json'),'superseded_rules_sha256':base.sha(HERE/'rules-v3-superseded.md'),
      'current_rules_sha256':base.sha(HERE/'rules.md'),'runner_sha256':base.sha(__file__),'collector_sha256':base.sha(HERE/'run.py'),
      'session_id':base.SESSION,'conversation_id':CONVERSATION,'pid':base.PID,'max_requests':1,
      'new_model_processes':0,'direct_api_calls':0,'actual_model':None,'usage':None})
    manifest={'schema_version':'context-action-input-v4','video_sha256':base.SOURCE_ID,'chunk_index':0,
      'mode':'retrospective corrective re-read of samples22..37; not forward continuation after37',
      'core_samples':list(range(22,38)),'overlap_samples':[], 'rules':(HERE/'rules.md').read_text('utf8'),
      'jobs':jobs,'active_policy':'v4; explicitly supersedes previous rule5 and its same-material episode merging. Do not carry the old end-of-video state into earlier images.'}
    base.dump(folder/'input.json',manifest)
    schema={'schema_version':'context-action-occurrences-v4','video_sha256':base.SOURCE_ID,'chunk_index':0,
      'observations':[{'sample_index':'exact int22..37 once each','stage':'English auxiliary broad stage',
        'phase':'ladle_fill|loaded_transport|pour|return|idle|uncertain','action':'English observed action',
        'object_appearance':'Visible appearance, not inferred exact ingredients or clarity','visibility':'observed|uncertain|not_visible',
        'description':'English evidence for phase; explicitly say uncertain if unsupported'}],
      'events':[{'occurrence_id':'1-based increasing int','first_sample':'inclusive int','last_sample':'inclusive int',
        'kind':'transfer','phase':'ladle_fill|loaded_transport|pour|return','action':'English concrete phase',
        'object_appearance':'Visible appearance','evidence_samples':'ALL consecutive observed sample indices for this phase occurrence'}],
      'overlap_disagreements':[], 'handoff':{'last_sample_index':37,'stage':'English','uncertainties':['English']},
      'self_check':{'same_material_merging_applied':False,'missing_phase_changes':['unresolved cases only, never invent actions']},
      'actual_model':None,'usage':None}
    prompt=f'''User correction in this SAME existing AGY conversation. Perform ONE retrospective corrective pass on ONLY samples22..37 of source {base.SOURCE_ID}.
Earlier v3 rule5 and its single broth episode were WRONG for this task. Current labeling must PRESERVE observed filling/loaded transport/pouring/return transitions and repeated occurrences, even for the same material/source/target. S3/S4 later decide whether to merge them into a cooking step. Do not reuse the old merged result. Do not split an unchanged phase simply because another second elapsed.
FIRST read_file {(folder/'input.json').as_posix()}. Then actually read_file EACH listed JPEG in chronological order;16 image tool receipts are required. No other files/old labels/future images. Re-read manifest before final. Only observed evidence may establish phase; if 1fps or occlusion makes it unclear, use uncertain rather than imagining a full cycle. Do not invent boundaries or exact ingredient/appearance properties.
Return ONE JSON matching the schema below. One observation per image. Each contiguous observed phase occurrence gets its own event row. The same phase after an intervening phase has a new occurrence_id. Do not create any event row spanning a different phase. Keep all source observations for downstream S3/S4; no same-material consolidation, no minimum-duration smoothing. Source ranges are sample indices, not exact onset/end timestamps.
read_file ONLY; no writes, shell/model/API calls, new sessions or permissions/settings changes. Runtime model and usage stay null unless externally verified. After final remain idle in the same conversation.
{json.dumps(schema,ensure_ascii=False)}'''
    (folder/'prompt.txt').write_text(prompt,encoding='utf8',newline='\n')
    base.dump(folder/'prompt-provenance.json',{'prompt_sha256':base.sha(folder/'prompt.txt'),'input_sha256':base.sha(folder/'input.json'),
      'rules_sha256':base.sha(HERE/'rules.md'),'session_id':base.SESSION,'conversation_id':CONVERSATION,'source_frame_hashes':[j['frame_sha256'] for j in jobs]})
    base.dump(folder/'send-intent.json',{'at':datetime.now(timezone.utc).isoformat(),'max_requests':1,'prompt_sha256':base.sha(folder/'prompt.txt')})
    answer=base.bridge('send','--to',base.SESSION,'--wait-ms','1000',prompt=prompt)
    base.dump(folder/'dispatch.json',answer)
    assert answer['state'] in ('submitted','completed'),'Unknown: do not resend'
    print(json.dumps({'request_id':answer['id'],'state':answer['state'],'images':16}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['submit','collect']);args=p.parse_args()
    if args.action=='submit':submit()
    else:
        base.validate=validate
        base.collect(0)
