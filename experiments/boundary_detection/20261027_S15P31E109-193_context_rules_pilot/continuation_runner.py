"""Frozen 20-original TRAIN pilot, sequential reads in the user's existing AGY.

No fresh model, direct API, automatic resend, reference-label prompts or recipe
merging. A completed chunk is accepted only after public image-tool receipts.
"""
import argparse
import bisect
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time
import run as base

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ROOT = HERE / 'runs/until1740-v1'
CONVERSATION = '3c08ffde-be94-4ef0-a132-5c2569f74f34'
AUDIT = REPO/'experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs'
CHUNK = 32
OVERLAP = 2
COLUMNS = ['sample_index','stage','phase','object_appearance','source','target','visibility','occurrence_id','description']
RUN_COLUMNS = ['first_sample','last_sample']+COLUMNS[1:]
WORKER_ID = os.environ.get('PILOT20_WORKER')


def now(): return datetime.now(timezone.utc).isoformat()
def write(p, x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    temporary=p.with_name(p.name+f'.{os.getpid()}.{time.time_ns()}.tmp')
    temporary.write_bytes((json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
    try:
        for attempt in range(10):
            try:os.replace(temporary,p);break
            except PermissionError:
                if attempt==9:raise
                time.sleep(.01)
    finally:temporary.unlink(missing_ok=True)


def worker_state(**changes):
    if not WORKER_ID:return
    path=ROOT/'worker-state'/f'{WORKER_ID}.json'
    prior=base.read(path) if path.exists() else {}
    write(path,{**prior,'worker':WORKER_ID,'controller_pid':os.getpid(),'at':now(),**changes})


def configure_worker():
    global CONVERSATION
    if not WORKER_ID:
        assert not (ROOT/'parallel-assignment.json').exists(),'Use parallel20.py or an explicit PILOT20_WORKER'
        return
    profile=base.read(ROOT/'parallel-assignment.json')['workers'][WORKER_ID]
    base.SESSION=profile['session_id'];base.PID=profile['pid']
    path=ROOT/'worker-state'/f'{WORKER_ID}.json'
    prior=base.read(path) if path.exists() else {}
    old_pid=prior.get('controller_pid')
    if old_pid and old_pid!=os.getpid():
        import ctypes
        kernel=ctypes.windll.kernel32;kernel.OpenProcess.restype=ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.CloseHandle.argtypes=[ctypes.c_void_p]
        handle=kernel.OpenProcess(0x00100000,False,old_pid)
        if handle:
            alive=kernel.WaitForSingleObject(handle,0)==258;kernel.CloseHandle(handle)
            assert not alive,'Another controller for this worker is alive; never duplicate dispatch'
    CONVERSATION=prior.get('conversation_id') or profile.get('conversation_id') or base.session().get('conversationId')
    if profile.get('conversation_id'):assert CONVERSATION==profile['conversation_id']
    worker_state(status='running',session_id=base.SESSION,pid=base.PID,conversation_id=CONVERSATION)


def assigned_clips():
    if not WORKER_ID:return all_clips()
    assignment=base.read(ROOT/'parallel-assignment.json')
    selected=base.read(ROOT/'selection.json')['originals'];by={o['ordinal']:o for o in selected}
    return [c for ordinal in assignment['workers'][WORKER_ID]['original_ordinals'] for c in by[ordinal]['clips']]


def binding_for_clip(c):
    path=ROOT/'parallel-assignment.json'
    if not path.exists():return {'session_id':base.SESSION,'pid':base.PID,'conversation_id':CONVERSATION}
    plan=base.read(path);key=plan['clip_to_worker'][c['clip_sha256']];profile=dict(plan['workers'][key])
    state=ROOT/'worker-state'/f'{key}.json'
    if state.exists():profile['conversation_id']=base.read(state).get('conversation_id') or profile.get('conversation_id')
    return profile


def select():
    assert not (ROOT/'selection.json').exists(), 'Selection already frozen'
    rows=base.read(AUDIT/'allocation_v2/allocation.json')
    inventory={r['clip_sha256']:r for r in base.read(AUDIT/'input_audit_v1/clips.json')}
    groups=defaultdict(list)
    for r in rows:
        if r['allocation']=='train':groups[r['original_sha256']].append(r)
    strata=[(0,30,5),(30,120,10),(120,300.00001,5)]
    chosen=[]
    for low,high,count in strata:
        eligible=[(oid,rs) for oid,rs in groups.items() if low<=sum(r['duration_s'] for r in rs)<high
                  and all(r['clip_sha256']!=base.SOURCE_ID for r in rs)]
        eligible.sort(key=lambda t:hashlib.sha256(('pilot20-v4-20261027:'+t[0]).encode()).hexdigest())
        assert len(eligible)>=count
        chosen.extend(eligible[:count])
    out=[]
    for n,(oid,rs) in enumerate(chosen):
        clips=[]
        for row in sorted(rs,key=lambda r:(r['original_time_offset_s'],r['clip_sha256'])):
            inv=inventory[row['clip_sha256']]
            media=Path(inv['usable_media']['path'])
            assert media.is_file() and media.stat().st_size>1024 and base.sha(media)==row['clip_sha256']
            clips.append({k:row[k] for k in ['clip_sha256','original_sha256','source_key','source_group','duration_s',
              'original_time_offset_s','original_keep','crop_xywh','labels_path','project_path','labels_sha256','project_sha256','allocation','exposure']})
            clips[-1].update(media_absolute_path=media.as_posix(),human_reviewed=False,
              sample_count=math.ceil(row['duration_s']),chunks=math.ceil(math.ceil(row['duration_s'])/CHUNK))
        out.append({'ordinal':n+1,'original_sha256':oid,'duration_s':sum(r['duration_s'] for r in rs),'clips':clips})
    assert len(out)==20 and len({x['original_sha256'] for x in out})==20
    base.dump(ROOT/'selection.json',{'created_at':now(),'originals':out,
      'selection':'TRAIN only, exclude prior ab09 correction; total retained duration strata [0,30):5,[30,120):10,[120,300]:5; seeded hash order within stratum; ALL retained clips per selected original',
      'bias':'Short/medium playlist TRAIN diagnostic; not long-video, group-diverse, blind or independent human accuracy evaluation.',
      'allocation_sha256':base.sha(AUDIT/'allocation_v2/allocation.json'),
      'manifest_sha256':base.sha(REPO/'data/ai_training_100_20261021/manifest.json'),
      'clips':sum(len(x['clips']) for x in out),'images':sum(c['sample_count'] for x in out for c in x['clips']),
      'requests':sum(c['chunks'] for x in out for c in x['clips'])})
    print(json.dumps({k:base.read(ROOT/'selection.json')[k] for k in ['clips','images','requests']}))


def all_clips():
    return [c for o in base.read(ROOT/'selection.json')['originals'] for c in o['clips']]


def clip_root(c): return ROOT/'clips'/c['clip_sha256']


def prepare(c):
    folder=clip_root(c)
    if (folder/'frames.json').exists():return
    import imageio_ffmpeg
    media=Path(c['media_absolute_path']);assert base.sha(media)==c['clip_sha256']
    frames=folder/'frames';frames.mkdir(parents=True,exist_ok=True)
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    scan=[ffmpeg,'-hide_banner','-nostdin','-threads','2','-i',str(media),'-map','0:v:0','-an','-vf','showinfo','-f','null','-']
    result=subprocess.run(scan,capture_output=True,timeout=180,creationflags=base.CREATE_NO_WINDOW)
    (folder/'source-decode.log').write_bytes(result.stderr);assert result.returncode==0
    pts=[(int(n),int(p),float(t)) for n,p,t in base.re.findall(r'\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:([\d.eE+\-]+)',result.stderr.decode('utf8',errors='replace'))]
    assert pts and abs(pts[0][2])<.05 and all(a[2]<=b[2] for a,b in zip(pts,pts[1:]))
    targets=list(range(c['sample_count']));times=[p[2] for p in pts]
    indexes=[bisect.bisect_left(times,t) for t in targets]
    assert all(i<len(pts) and 0<=pts[i][2]-t<.11 for t,i in zip(targets,indexes)), 'Missing source-frame support'
    filt='select='+'+'.join(f'eq(n\\,{i})' for i in indexes)+",scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,showinfo"
    extract=[ffmpeg,'-hide_banner','-nostdin','-threads','2','-i',str(media),'-map','0:v:0','-an','-vf',filt,'-vsync','0','-q:v','2','-start_number','0',str(frames/'%05d.jpg')]
    result=subprocess.run(extract,capture_output=True,timeout=180,creationflags=base.CREATE_NO_WINDOW)
    (folder/'extraction.log').write_bytes(result.stderr);assert result.returncode==0
    observed=[float(t) for t in base.re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',result.stderr.decode('utf8',errors='replace'))]
    assert len(observed)==len(targets) and all(abs(t-pts[i][2])<1e-4 for t,i in zip(observed,indexes))
    jobs=[]
    for n,i in enumerate(indexes):
        p=frames/f'{n:05d}.jpg'
        jobs.append({'sample_index':n,'target_time_s':n,'source_frame_index':pts[i][0],
          'original_pts':pts[i][1],'original_pts_time_s':pts[i][2],
          'image_absolute_path':p.as_posix(),'frame_sha256':base.sha(p)})
    base.dump(folder/'frames.json',{'video_sha256':c['clip_sha256'],'duration_s':c['duration_s'],'sampling_fps':1,'jobs':jobs,
      'media_sha256':base.sha(media),'commands':[scan,extract]})


def freeze():
    assert not (ROOT/'protocol.json').exists()
    s=base.session();assert s['conversationId']==CONVERSATION
    clips=all_clips()
    base.dump(ROOT/'protocol.json',{'jira':'S15P31E109-193','run':'pilot20-v4','created_at':now(),
      'user_request':'Test20 before full AI100 relabel using still-open AGY',
      'selection_sha256':base.sha(ROOT/'selection.json'),'rules_sha256':base.sha(HERE/'rules.md'),
      'runner_sha256':base.sha(__file__),'collector_sha256':base.sha(HERE/'run.py'),
      'frames_manifest_sha256':{c['clip_sha256']:base.sha(clip_root(c)/'frames.json') for c in clips},
      'session_id':base.SESSION,'pid':base.PID,'conversation_id':CONVERSATION,
      'chunk_size':CHUNK,'overlap':OVERLAP,'max_requests':sum(c['chunks'] for c in clips),
      'unique_images':sum(c['sample_count'] for c in clips),'human_reviewed':False,
      'actual_model':None,'usage':None,'billed_cost':None,'direct_api_calls':0,'new_model_processes':0,
      'reference_policy':'Existing AI100 user-authorized AI references; not human GT; labels never provided in prompts',
      'same_clip_context':'Chronological chunks with previous observations+handoff and2frame overlap; reset scene state at every new clip, even same source original after excluded interval',
      'no_recipe_merging':True,'no_review_flags_changed':True,'no_full_AI100_relabel':True,
      'execution_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
      'assessment':'Image access/schema/occurrence continuity and descriptive reference difference; no independent recall/precision/F1 or B2C latency claim'})


def split_explicit_phase_ids(value,manifest):
    """Reindex already-separated phase rows when the raw IDs denote cycles.

    Keep every physical observation and raw ID. No new boundaries are inferred.
    """
    obs=value['observations'];physical=('phase','object_appearance','source','target','visibility')
    conflicts=[{'left_sample':a['sample_index'],'right_sample':b['sample_index'],'raw_id':a['occurrence_id']}
      for a,b in zip(obs,obs[1:]) if a['occurrence_id'] is not None and a['occurrence_id']==b['occurrence_id']
      and any(a[k]!=b[k] for k in physical)]
    if not conflicts:return
    raw_ids=[o['occurrence_id'] for o in obs if o['occurrence_id'] is not None]
    assert all(type(i) is int and i>0 for i in raw_ids)
    assert all(a<=b for a,b in zip(raw_ids,raw_ids[1:])), 'Raw IDs move backwards'
    old={o['sample_index']:o for o in manifest['previous_overlap']}
    counter=manifest.get('previous_max_occurrence',0);previous=None;mapping=[]
    for o in obs:
        raw_id=o['occurrence_id'];o['raw_model_occurrence_id']=raw_id
        active=o['visibility']=='observed' and o['phase']!='idle'
        assert (type(raw_id) is int and raw_id>0) if active else raw_id is None
        if not active:canonical=None
        elif o['sample_index'] in old and all(o[k]==old[o['sample_index']][k] for k in physical):
            canonical=old[o['sample_index']]['occurrence_id'];assert type(canonical) is int
        elif previous and previous['occurrence_id'] is not None and previous['raw_model_occurrence_id']==raw_id and all(o[k]==previous[k] for k in physical):
            canonical=previous['occurrence_id']
        else:counter+=1;canonical=counter
        if canonical is not None:counter=max(counter,canonical)
        o['occurrence_id']=canonical
        mapping.append({'sample_index':o['sample_index'],'raw_id':raw_id,'phase_occurrence_id':canonical})
        previous=o
    normalization=value.setdefault('normalization',{})
    normalization['explicit_phase_id_resolution']={'reason':'Raw IDs reused across explicit different phase/source/target records; numeric unit resolution only',
      'conflicts':conflicts,'mapping':mapping,'raw_handoff_last_occurrence_id':value['handoff'].get('last_occurrence_id'),
      'physical_observations_changed':False,'additional_inference_requests':0}
    value['handoff']['last_occurrence_id']=counter or None


def validate(value, manifest):
    if value['schema_version']=='context-observable-runs-v4':
        assert value['observation_columns']==RUN_COLUMNS
        expanded=[]
        for row in value['observations']:
            assert isinstance(row,list) and len(row)==len(RUN_COLUMNS)
            first,last=row[:2]
            assert type(first) is int and type(last) is int and 0<=first<=last
            assert last-first<len(manifest['jobs']), 'Run exceeds supplied observations'
            for i in range(first,last+1):expanded.append(dict(zip(COLUMNS,[i]+row[2:])))
        value['observations']=expanded
        for o in expanded:o['action']=o['phase']
        value['normalization']={'source_schema':'context-observable-runs-v4','operation':'expand inclusive run indices; all other observation fields copied unchanged; action=phase; exact supplied coverage required'}
        value['schema_version']='context-observable-output-v4'
    if value['schema_version']=='context-observable-compact-v4':
        assert value['observation_columns']==COLUMNS
        assert all(isinstance(row,list) and len(row)==len(COLUMNS) for row in value['observations'])
        value['observations']=[dict(zip(COLUMNS,row)) for row in value['observations']]
        for o in value['observations']:o['action']=o['phase']
        value['normalization']={'source_schema':'context-observable-compact-v4','operation':'zip exact columns; action=phase; no observation or boundary changes'}
        value['schema_version']='context-observable-output-v4'
    assert value['schema_version']=='context-observable-output-v4'
    assert value['video_sha256']==manifest['video_sha256'] and value['chunk_index']==manifest['chunk_index']
    ids=[j['sample_index'] for j in manifest['jobs']]
    obs=value['observations'];assert [o['sample_index'] for o in obs]==ids
    assert value['events']==[], 'No premature recipe consolidation; observations are primary'
    split_explicit_phase_ids(value,manifest)
    previous=None
    for o in obs:
        assert o['visibility'] in ('observed','uncertain','not_visible')
        assert not (o['phase']=='uncertain' and o['visibility']=='observed')
        assert all(isinstance(o[k],str) and o[k].strip() for k in ('stage','phase','action','description'))
        for k in ('object_appearance','source','target'):assert o[k] is None or isinstance(o[k],str)
        oid=o['occurrence_id'];active=o['visibility']=='observed' and o['phase']!='idle'
        assert (type(oid) is int and oid>0) if active else oid is None
        if previous and oid is not None and previous['occurrence_id'] is not None:
            assert oid>=previous['occurrence_id'], 'Reused older occurrence'
            if oid==previous['occurrence_id']:
                assert all(o[k]==previous[k] for k in ('phase','object_appearance','source','target')), 'Merged changed action/object/source/target'
        previous=o
    seen=[]
    for o in obs:
        if o['occurrence_id'] is not None:
            if seen and o['occurrence_id']==seen[-1]:continue
            assert o['occurrence_id'] not in seen, 'Merged across intervening idle/uncertainty/action'
            seen.append(o['occurrence_id'])
        else:seen.append(None)
    overlap={o['sample_index']:o for o in manifest['previous_overlap']}
    disagreements={x['sample_index'] for x in value['overlap_disagreements']}
    assert disagreements<=set(overlap)
    for o in obs:
        if o['sample_index'] in overlap:
            old=overlap[o['sample_index']]
            if any(o[k]!=old[k] for k in ('phase','occurrence_id','visibility','object_appearance','source','target')):
                assert o['sample_index'] in disagreements,'Silent overlap rewrite'
    core=[o for o in obs if o['sample_index'] in manifest['core_samples']]
    earlier=manifest.get('previous_max_occurrence',0)
    for o in core:
        if o['occurrence_id'] is not None:
            assert o['occurrence_id']>=earlier, 'Cross-chunk reused older occurrence'
    assigned=[o['occurrence_id'] for o in obs if o['occurrence_id'] is not None]
    expected_last=max([earlier]+assigned) or None
    assert value['handoff'].get('last_occurrence_id',expected_last)==expected_last
    assert value['handoff']['last_sample_index']==manifest['core_samples'][-1]
    assert value['actual_model'] is None and value['usage'] is None


def submit(c,index):
    p=base.read(ROOT/'protocol.json')
    assert datetime.now(timezone.utc).isoformat()<p['last_dispatch_utc'], 'Deadline dispatch cutoff reached'
    amendment=base.read(ROOT/'batch-read-amendment.json') if (ROOT/'batch-read-amendment.json').exists() else None
    expected_runner=amendment['runner_sha256'] if amendment else p['runner_sha256']
    assert base.sha(HERE/'rules.md')==p['rules_sha256'] and base.sha(__file__)==expected_runner
    assert base.sha(clip_root(c)/'frames.json')==base.read(clip_root(c)/'preparation-receipt.json')['frames_manifest_sha256']
    state=next(s for s in base.bridge('status','--json') if s['id']==base.SESSION)
    assert state['fullyIdle'] and state['connection']=='connected'
    assert CONVERSATION is None or state.get('conversationId')==CONVERSATION
    for oldpath in (Path.home()/'.axmap/bridge/requests').glob('*.json'):
        old=base.read(oldpath)
        assert not(old.get('to')==base.SESSION and old.get('state') in ('sending','submitted','unknown')),'Unresolved existing request'
    folder=clip_root(c)/'chunks'/f'{index:03d}'
    assert not folder.exists(),'Existing intent/request: never resubmit automatically'
    jobs=base.read(clip_root(c)/'frames.json')['jobs'];start=index*CHUNK;end=min(start+CHUNK,len(jobs))
    previous=base.read(folder.parent/f'{index-1:03d}'/'validated.json') if index else None
    overlap=[{k:o[k] for k in COLUMNS+['action']} for o in previous['observations'][-OVERLAP:]] if previous else []
    chosen=jobs[max(0,start-OVERLAP):end]
    for j in chosen:assert base.sha(j['image_absolute_path'])==j['frame_sha256']
    manifest={'schema_version':'context-observable-input-v4','video_sha256':c['clip_sha256'],'chunk_index':index,
      'new_clip_reset':index==0,'duration_s':c['duration_s'],'sampling_fps':1,
      'core_samples':list(range(start,end)),'overlap_samples':[o['sample_index'] for o in overlap],
      'previous_overlap':overlap,'previous_handoff':previous['handoff'] if previous else None,
      'previous_max_occurrence':previous['handoff']['last_occurrence_id'] if previous and previous['handoff']['last_occurrence_id'] is not None else 0,
      'rules':(HERE/'rules.md').read_text('utf8'),'jobs':chosen}
    schema={'schema_version':'context-observable-runs-v4','video_sha256':c['clip_sha256'],'chunk_index':index,
      'observation_columns':RUN_COLUMNS,
      'observations':[['first_sample inclusive integer','last_sample inclusive integer','English broad stage','stable concrete phase or idle/uncertain',
        'stable visible object appearance or null','visible source or null','visible target or null',
        'observed|uncertain|not_visible','positive increasing occurrence_id for observed non-idle action; otherwise null',
        'short English visible evidence, maximum8words']],
      'events':[],
      'overlap_disagreements':[{'sample_index':'overlap int','reason':'English evidence for change; empty when unchanged'}],
      'handoff':{'last_sample_index':end-1,'stage':'English','ongoing_phase':'English or null',
        'last_occurrence_id':'last assigned integer or null','uncertainties':['English']},'actual_model':None,'usage':None}
    manifest['required_output_schema']=schema
    manifest['schema_instruction']='Return exactly required_output_schema. Confidence is not visibility. Do not replace observation_columns or handoff names. Run rows compress only consecutive images with identical complete observation fields; every supplied sample must be covered exactly once.'
    if (clip_root(c)/'rejected/chunk000-attempt1').exists() and index==0:
        manifest['repair_reason']='Previous attempt rejected: required visibility and other schema fields missing. Re-read these same images and follow required_output_schema; do not infer visibility from confidence.'
    base.dump(folder/'input.json',manifest)
    prompt=f'''AI100 authorized continuation, chunk{index} of clip{c['clip_sha256']}. SAME existing AGY conversation; no new process.
{'NEW CLIP: reset all previous scene/ingredient/action state; carry only the rules. Never transfer the prior video summary into this clip.' if index==0 else 'CONTINUE THIS CLIP chronologically using supplied previous handoff and overlap observations.'}
Current v4 rule: label observable action/motion phases and EVERY observed repeated occurrence separately. Same material/source/target is NOT permission to merge. S3/S4 later decide recipe-step merging. Broad cooking stage is context only. Keep one-frame events. Do not invent unseen phases/cycles between1fps images.
FIRST read_file {(folder/'input.json').as_posix()}. Then read_file EACH listed JPEG in chronological order, all{len(chosen)}; actual image-tool receipts required. Re-read manifest before final. No other files, reference labels, desired boundaries or future images. Never infer an image from name or prior context.
To reduce tool-round overhead, issue consecutive JPEG read_file calls in supported batches of up to16, in chronological order. Multiple read_file calls in one batch are supported in this session. Inspect every image; explicitly re-read a supplied image if necessary. No invented tools, shell or other agents.
Use stable phase/object/source/target wording during the SAME uninterrupted action. A visible motion-phase, material, source, destination, control or repetition change starts a NEW occurrence_id. Same phase after a different phase is a different occurrence. Do not split for elapsed seconds or synonyms. If images cannot establish the phase, visibility=uncertain, phase=uncertain, occurrence_id=null. Idle/no visible action has phase=idle and null ID. Keep uncertain/not_visible observations for downstream S3/S4.
occurrence_id means ONE PHASE occurrence, not a whole repeat cycle. pick->tear->regrip each needs a distinct ID even within one cycle. Different phase rows must never share an ID.
For overlap, retain previous observation fields and occurrence IDs unless new visual evidence requires an explicit overlap_disagreements entry. Never silently rewrite. Core occurrence IDs continue from previous clip chunk; new clip starts1.
Return ONE compact/minified JSON exactly following required_output_schema. observations are run-length-encoded positional arrays matching observation_columns. Each row covers inclusive first_sample..last_sample ONLY when ALL observation fields are identical for those consecutive images. A changed phase/object/source/target/visibility or new repetition MUST start a separate row and occurrence where appropriate. Cover EVERY supplied sample exactly once, including overlap. This lossless encoding may compress a static interval; it must never combine different actions or repeats. Keep phrases stable and evidence at most8words, uncertainty explicit. No recipe-level consolidation. read_file ONLY: no writes, shell, model/API calls, other sessions or settings changes. actual_model and usage null. Remain idle after final.
{json.dumps(schema)}'''
    (folder/'prompt.txt').write_text(prompt,encoding='utf8',newline='\n')
    base.dump(folder/'prompt-provenance.json',{'prompt_sha256':base.sha(folder/'prompt.txt'),'input_sha256':base.sha(folder/'input.json'),
      'rules_sha256':p['rules_sha256'],'session_id':base.SESSION,'conversation_id':CONVERSATION})
    base.dump(folder/'send-intent.json',{'at':now(),'max_requests':1,'prompt_sha256':base.sha(folder/'prompt.txt')})
    answer=base.bridge('send','--to',base.SESSION,'--wait-ms','1000',prompt=prompt)
    base.dump(folder/'dispatch.json',answer)
    assert answer['state'] in ('submitted','completed'),'Unknown send: do not retry'
    worker_state(status='running',active_request_id=answer['id'],active_clip=c['clip_sha256'],active_chunk=index)
    print(json.dumps({'clip':c['clip_sha256'][:8],'chunk':index,'request':answer['id'],'state':answer['state']}),flush=True)


def collect(c,index):
    global CONVERSATION
    from collect_deadline import collect as collect_with_rereads
    collect_with_rereads(clip_root(c),index,validate)
    folder=clip_root(c)/'chunks'/f'{index:03d}'
    if (folder/'validated.json').exists():
        evidence=base.read(folder/'image-tool-evidence.json')
        assert evidence['session_id']==base.SESSION and evidence['pid']==base.PID
        assert CONVERSATION is None or evidence['conversation_id']==CONVERSATION
        CONVERSATION=evidence['conversation_id']
        worker_state(conversation_id=CONVERSATION,last_completed_clip=c['clip_sha256'],last_completed_chunk=index,active_request_id=None)


def progress():
    if WORKER_ID:return
    selection=base.read(ROOT/'selection.json');done_clips=0;done_originals=0;done_images=0;done_requests=0
    for o in selection['originals']:
        complete=True
        for c in o['clips']:
            cc=0
            for i in range(c['chunks']):
                folder=clip_root(c)/'chunks'/f'{i:03d}'
                if (folder/'validated.json').exists():
                    done_requests+=1;cc+=1;done_images+=len(base.read(folder/'input.json')['core_samples'])
            done_clips+=cc==c['chunks'];complete &= cc==c['chunks']
        done_originals+=complete
    result={'at':now(),'completed_originals':done_originals,'total_originals':20,
      'completed_clips':done_clips,'total_clips':selection['clips'],'completed_requests':done_requests,'total_requests':selection['requests'],
      'completed_unique_images':done_images,'total_unique_images':selection['images']}
    path=ROOT/'progress.json';old=base.read(path) if path.exists() else {}
    if any(old.get(k)!=v for k,v in result.items() if k!='at'):write(path,result)


def run():
    clips=assigned_clips()
    for c in clips:
        for i in range(c['chunks']):
            folder=clip_root(c)/'chunks'/f'{i:03d}'
            if (folder/'validated.json').exists():continue
            if not folder.exists():submit(c,i)
            assert (folder/'dispatch.json').exists(),'Intent without receipt: manual recovery required, no resend'
            worker_state(status='running',active_request_id=base.read(folder/'dispatch.json')['id'],active_clip=c['clip_sha256'],active_chunk=i)
            while not (folder/'validated.json').exists():
                collect(c,i)
                if not (folder/'validated.json').exists():time.sleep(15)
            progress()
    worker_state(status='complete',active_request_id=None)
    print('ASSIGNED WORK COMPLETE' if WORKER_ID else 'ALL20 ORIGINALS COMPLETE',flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('action',choices=['select','prepare','freeze','run','progress']);args=a.parse_args()
    if args.action=='select':select()
    elif args.action=='prepare':
        for c in all_clips():prepare(c)
    elif args.action=='freeze':freeze()
    elif args.action=='run':
        configure_worker()
        try:run()
        except BaseException as error:
            worker_state(status='failed',error=type(error).__name__+': '+str(error))
            raise
    else:progress();print((ROOT/'progress.json').read_text('utf8'))
