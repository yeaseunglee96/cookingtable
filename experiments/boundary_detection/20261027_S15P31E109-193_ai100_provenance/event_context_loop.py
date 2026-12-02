"""Bounded event-first policy trial in the existing AGY conversation, no API calls."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

from prepare_context import OLD, ROOT as FIRST, WS, dump, sha

HERE = Path(__file__).resolve().parent
ROOT = HERE/'runs/ec1'
POLICY = 'agy-context-event-first-v2'
sys.path.insert(0,str(OLD))
import context_driver as context

context.ROOT=ROOT
import continue_labeling as controller

original_validate=context.validate


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def prepare():
    if (ROOT/'protocol.json').exists():
        assert read(ROOT/'protocol.json')['prompt_policy']==POLICY
        return
    old=read(FIRST/'protocol.json');request=read(old['request_path'])
    assert sha(Path(old['request_path']))==old['request_sha256'] and request['total_samples']==38
    for job in request['jobs']:assert sha(Path(job['image_absolute_path']))==job['frame_sha256']
    ROOT.mkdir(exist_ok=False)
    protocol=dict(old,run_id='ai100-train-ab09-event-first-v2',created_at=datetime.now(timezone.utc).isoformat(),prompt_policy=POLICY,
                  hypothesis='Explicit event-versus-stage decisions may preserve brief transfers without asserting inferred ingredient identities.',
                  phase='bounded corrective-policy pilot, not independent or blind prompt ablation',
                  prior_exposure=['ac1 complete38frames','event-audit-v1 retrospective12images in same conversation'],
                  comparison_limit='Same exact source/images and conversation, but policy and explicit audit feedback/exposure both differ; no causal prompt-only or human-accuracy claim.',
                  frame_cache_reuse=True,frame_cache_basis='Exact source/request/JPEG hash and PTS match; no label/model output cache reused.',model_cache_reuse=False,
                  max_bridge_batches=4,max_frames=38,code_sha256=sha(Path(__file__)),
                  controller_dependencies={n:sha(OLD/n) for n in ['continue_labeling.py','context_driver.py']})
    dump(ROOT/'protocol.json',protocol)
    dump(ROOT/'progress.json',{'phase':'prepared','validated_frames':0,'total_frames':38,'pending_request':None,'chunks':[]})


def make_chunk(index):
    p=read(ROOT/'protocol.json');request=read(p['request_path']);jobs=request['jobs'][index*12:(index+1)*12]
    assert jobs and 0<=index<4
    folder=ROOT/'chunks'/f'{index:03d}';folder.mkdir(parents=True,exist_ok=False)
    previous=read(ROOT/'chunks'/f'{index-1:03d}'/'validated.json')['context_summary'] if index else (
        'New bounded event-first reanalysis of the same already-seen37.5second TRAIN video, starting at sample0. '
        'Prior conversation includes a completed draft and retrospective12..23s audit, not human truth. '
        'Do not project future state back into earlier images. Observe each current image in chronological order; retain uncertainties.')
    fields=['sample_index','target_time_s','original_pts','original_pts_time_s','frame_sha256','image_absolute_path']
    value={'schema_version':'robotable-agy-context-input-v1','metadata_layout_version':3,'video_sha256':request['video_sha256'],
           'session_id':context.SESSION,'conversation_id':context.CONVERSATION,'chunk_index':index,'prompt_policy':POLICY,'sampling_fps':1,
           'previous_context_summary':previous,'context_summary_sha256':hashlib.sha256(previous.encode()).hexdigest(),
           'frame_prefix_sha256':digest([{'sample_index':j['sample_index'],'frame_sha256':j['frame_sha256'],'pts':j['original_pts']} for j in request['jobs'][:(index+1)*12]]),
           'annotation_policy':request['annotation_policy'],'policy_text':p['policy_text'],'jobs':[{k:j[k] for k in fields} for j in jobs],
           'event_policy':'Before choosing each label, explicitly distinguish underlying ongoing stage from a currently visible transfer/addition/removal/control/lid event. '
                          'A brief visible event must take the primary label while ongoing stage stays in description. Do not prolong the event after it ends. '
                          'Keep stable stage wording without swallowing distinct materials/events. When species is inferred from color/culinary expectations, '
                          'identity_status=appearance_only and ingredient_identity=null; use visible appearance in label/description, not a definite guessed ingredient. '
                          'Quantity and heat setting must remain unknown unless directly visible. AI assertions are not human review.'}
    value['context_cache_key']=digest(value);dump(folder/'input.json',value)
    schema={'schema_version':'robotable-agy-context-labels-v1','video_sha256':request['video_sha256'],'session_id':context.SESSION,
            'conversation_id':context.CONVERSATION,'chunk_index':index,'event_policy_version':POLICY,
            'observations':[{'sample_index':'exact int','frame_sha256':'exact hash','target_time_s':'exact number','original_pts':'exact int','original_pts_time_s':'exact number',
                             'label':'English primary event_label when event visible, otherwise stage_label','description':'Detailed English visible evidence and uncertainty; simultaneous actions and underlying stage'}],
            'event_assertions':[{'sample_index':'exact int','event_kind':'stage|transfer|addition|removal|control|lid|other|uncertain',
                                 'stage_label':'English underlying stage, or honest unclear stage','event_label':'English visible primary event, or null for stage/uncertain',
                                 'material_appearance':'English visible appearance, or null','ingredient_identity':'Specific identity only if visually supported, otherwise null',
                                 'identity_status':'visually_supported|appearance_only|unknown','visible_quantity':'Directly visible quantity text, otherwise null'}],
            'context_summary':'Completed sample range; current observed video state, tools, actual event transitions and uncertainties; distinguish known history from inference.',
            'actual_model':None,'actual_thinking_level':None,'usage':None}
    prompt=f'''Continue SAME existing AGY conversation; bounded corrective trial {POLICY} on ONLY video {request['video_sha256']}.
Chronological samples {jobs[0]['sample_index']}..{jobs[-1]['sample_index']}, from previously seen TRAIN37.5s clip. Old drafts stay unchanged and are not human truth. Never read old/human labels or future images.
FIRST read_file {(folder/'input.json').as_posix()}. Actually open EACH image_absolute_path in listed chronological order with read_file. Then read input metadata again before final to copy every exact hash/ID/PTS; do not guess paths, hashes or hidden ingredients/heat.
Follow recipe-stage-events-v1 and event_policy. For EACH frame provide a separate event_assertions row before deciding its label: do not let the wish for stable labels erase a distinct visible transfer/addition. If identity is inferred (e.g. species inferred from color), use generic visible appearance, identity_status appearance_only and ingredient_identity null. No assumed quantities.
Return only ONE JSON matching schema below. Exactly one observation and one event_assertions row for each supplied sample in the same order. For transfer/addition/removal/control/lid/other: observation.label MUST equal nonempty event_label. For stage/uncertain: observation.label MUST equal stage_label and event_label must be null. Both label and description English. Runtime actual model/thinking/usage remain null where unverified.
Do not write files, invoke shell/model/API, change permissions, Git or session settings. Do not create another conversation. On context compaction recover the manifest and explicit previous_context_summary, do not infer missing images. After output remain idle for the next chronological batch.
{json.dumps(schema,ensure_ascii=False)}'''
    (folder/'prompt.txt').write_text(prompt,encoding='utf-8',newline='\n')
    dump(folder/'prompt-provenance.json',{'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'input_sha256':sha(folder/'input.json'),
         'context_cache_key':value['context_cache_key'],'session_id':context.SESSION,'conversation_id':context.CONVERSATION,
         'frame_prefix_sha256':value['frame_prefix_sha256'],'context_summary_sha256':value['context_summary_sha256'],'prompt_policy':POLICY,
         'label_cache_reused':False,'prior_exposure':p['prior_exposure'],'created_at':datetime.now(timezone.utc).isoformat()})


def validate(index,path):
    answer=read(path);value=json.loads(answer['result'].strip());jobs=read(ROOT/'chunks'/f'{index:03d}'/'input.json')['jobs']
    assert value['event_policy_version']==POLICY and len(value['event_assertions'])==len(jobs)
    required={'sample_index','event_kind','stage_label','event_label','material_appearance','ingredient_identity','identity_status','visible_quantity'}
    for assertion,observation,job in zip(value['event_assertions'],value['observations'],jobs):
        assert set(assertion)==required and assertion['sample_index']==observation['sample_index']==job['sample_index']
        assert assertion['event_kind'] in ('stage','transfer','addition','removal','control','lid','other','uncertain')
        assert isinstance(assertion['stage_label'],str) and assertion['stage_label'].strip()
        if assertion['event_kind'] in ('stage','uncertain'):
            assert assertion['event_label'] is None and observation['label']==assertion['stage_label']
        else:
            assert isinstance(assertion['event_label'],str) and assertion['event_label'].strip() and observation['label']==assertion['event_label']
        assert assertion['identity_status'] in ('visually_supported','appearance_only','unknown')
        if assertion['identity_status']!='visually_supported':assert assertion['ingredient_identity'] is None
        for key in ('material_appearance','ingredient_identity','visible_quantity'):
            assert assertion[key] is None or isinstance(assertion[key],str) and assertion[key].strip()
    # Do not create validated.json before the added policy guards pass.
    return original_validate(index,path)


def main():
    prepare();controller.ROOT=ROOT;controller.REPO=WS/'S15P31E109';controller.WORKSPACE=WS
    controller.make_chunk=make_chunk;controller.validate=validate
    p=read(ROOT/'protocol.json')
    for name,expected in p['controller_dependencies'].items():assert sha(OLD/name)==expected
    guard=ROOT.parent/'existing-agy-session.lock';fd=os.open(guard,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as f:json.dump({'pid':os.getpid(),'session_id':context.SESSION,'run_id':p['run_id']},f)
        controller.run()
    finally:guard.unlink()


if __name__=='__main__':main()
