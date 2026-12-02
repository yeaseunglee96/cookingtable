"""Bounded sequential reads in one user-opened AGY console; never launch a model.

prepare freezes source/frames/rules; submit sends one chunk; collect verifies
image-tool receipts before allowing the next chronological chunk.
"""
import argparse
import bisect
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKSPACE = REPO.parent
SOURCE_REPO = WORKSPACE / 'S15P31E109'
SOURCE_ID = 'ab09b7ac840699431b48904af147027add2d71ee3b44cebf2c77082312c4869e'
SOURCE = SOURCE_REPO / f'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/data/media/{SOURCE_ID}.mp4'
ROOT = HERE / 'runs/rules-v3-ab09'
CLI = Path(r'C:/Users/SSAFY/Desktop/axMap/tools/bridge.mjs')
SESSION = '63e87a0c-485d-451b-a890-3ea41d00d389'
PID = 23224
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p, value):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x', encoding='utf8') as f: json.dump(value, f, ensure_ascii=False, indent=2); f.write('\n')


def bridge(*args, prompt=None):
    r = subprocess.run(['node', str(CLI), *args], cwd=SOURCE_REPO, input=prompt,
                       text=True, encoding='utf8', capture_output=True, timeout=40, creationflags=CREATE_NO_WINDOW)
    if r.returncode: raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return json.loads(r.stdout)


def session():
    s = read(Path.home()/'.axmap/bridge/sessions'/f'{SESSION}.json')
    assert s['pid'] == PID and s['transport'] == 'console', 'Existing console identity changed'
    return s


def prepare():
    assert not (ROOT/'protocol.json').exists(), 'Prepared run exists; do not overwrite/re-extract'
    assert sha(SOURCE) == SOURCE_ID
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    frames_dir = ROOT/'frames'; frames_dir.mkdir(parents=True, exist_ok=False)
    scan = [ffmpeg, '-hide_banner', '-nostdin', '-threads', '2', '-i', str(SOURCE), '-map', '0:v:0', '-an', '-vf', 'showinfo', '-f', 'null', '-']
    r = subprocess.run(scan, capture_output=True, timeout=90, creationflags=CREATE_NO_WINDOW)
    (ROOT/'source-decode.log').write_bytes(r.stderr); assert r.returncode == 0
    log = r.stderr.decode('utf8', errors='replace')
    pts = [(int(n),int(p),float(t)) for n,p,t in re.findall(r'\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:([\d.eE+\-]+)',log)]
    assert len(pts) > 1000 and pts[0][2] == 0
    targets = list(range(38)); indexes = [bisect.bisect_left([v[2] for v in pts],t) for t in targets]
    assert all(abs(pts[i][2]-t) < .04 for i,t in zip(indexes,targets))
    filt = 'select='+ '+'.join(f'eq(n\\,{i})' for i in indexes) + ",scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,showinfo"
    extract = [ffmpeg,'-hide_banner','-nostdin','-threads','2','-i',str(SOURCE),'-map','0:v:0','-an','-vf',filt,'-vsync','0','-q:v','2','-start_number','0',str(frames_dir/'%03d.jpg')]
    r = subprocess.run(extract,capture_output=True,timeout=90,creationflags=CREATE_NO_WINDOW)
    (ROOT/'extraction.log').write_bytes(r.stderr); assert r.returncode == 0
    observed = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',r.stderr.decode('utf8',errors='replace'))]
    assert len(observed)==38 and all(abs(t-pts[i][2])<1e-4 for t,i in zip(observed,indexes))
    jobs=[]
    for n,(target,i) in enumerate(zip(targets,indexes)):
        p=frames_dir/f'{n:03d}.jpg'
        jobs.append({'sample_index':n,'target_time_s':target,'source_frame_index':pts[i][0],
                     'original_pts':pts[i][1],'original_pts_time_s':pts[i][2],
                     'image_absolute_path':p.as_posix(),'frame_sha256':sha(p)})
    dump(ROOT/'frames.json',{'video_sha256':SOURCE_ID,'sampling_fps':1,'duration_s':37.5,'jobs':jobs})
    old=REPO/'experiments/boundary_detection/20261027_S15P31E109-193_ai100_provenance'
    dataset=REPO/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/data/dataset.json'
    row=next(r for r in read(dataset)['videos'] if r['id']==SOURCE_ID)
    assert row['split']=='train' and row['human_reviewed'] is False
    dump(ROOT/'protocol.json',{'jira':'S15P31E109-193','created_at':datetime.now(timezone.utc).isoformat(),
      'purpose':'Test context+brief-event rules before any AI100 full relabel; one known failure case only',
      'run_id':'rules-v3-ab09','source_sha256':SOURCE_ID,'source_workspace_relative':str(SOURCE.relative_to(WORKSPACE)),
      'source_group':row['source_group'],'source_split':row['split'],'human_reviewed':False,
      'reference_status':'AI100 user-authorized unreviewed AI references; never human GT',
      'selection':'Previously exposed TRAIN37.5s known short/material-transition failure; diagnostic selection bias explicit',
      'no_reference_labels_given_to_model':True,'dataset_sha256':sha(dataset),
      'historical_outputs':{str(p.relative_to(REPO)):sha(p) for p in [old/'runs/ac1/contextual-label-draft.json',old/'runs/ec1/contextual-event-draft.json']},
      'rules_sha256':sha(HERE/'rules.md'),'frames_manifest_sha256':sha(ROOT/'frames.json'),'runner_sha256':sha(__file__),
      'execution_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
      'git_dirty_paths':subprocess.check_output(['git','status','--short','--untracked-files=normal'],cwd=REPO,text=True).splitlines(),
      'session_id':SESSION,'pid':PID,'conversation_at_prepare':session().get('conversationId'),
      'requested_model':'existing-user-selected-AGY-session','provider_actual_model':None,'provider_actual_usage':None,
      'sampling_fps':1,'core_chunk_size':12,'overlap_frames':2,'max_labeling_requests':4,
      'direct_api_calls':0,'new_model_processes':0,'old_labels_modified':False,'sealed_inputs_used':False,
      'hypothesis':'Separate broad stages and visible concrete events prevents stable context from erasing brief material/action changes without splitting each repeated scoop',
      'assessment':'observed-event coverage/unsupported assertions/overlap stability/grouping inflation; no independent human accuracy or product latency/cost claim',
      'extraction_commands':[scan,extract]})
    print(json.dumps({'prepared_frames':38,'source_sha256':SOURCE_ID,'split':'train'}))


def make_input(index):
    p=read(ROOT/'protocol.json');assert sha(HERE/'rules.md')==p['rules_sha256']
    assert sha(ROOT/'frames.json')==p['frames_manifest_sha256']
    jobs=read(ROOT/'frames.json')['jobs'];start=index*12;end=min(start+12,38)
    assert index in range(4) and start<38
    folder=ROOT/'chunks'/f'{index:03d}'
    assert not folder.exists(), 'Chunk exists: collect it, never silently resubmit'
    previous=read(ROOT/'chunks'/f'{index-1:03d}'/'validated.json') if index else None
    selected=jobs[max(0,start-2):end]
    for j in selected:assert sha(Path(j['image_absolute_path']))==j['frame_sha256']
    value={'schema_version':'context-brief-event-input-v3','video_sha256':SOURCE_ID,'chunk_index':index,
      'sampling_fps':1,'duration_s':37.5,'core_samples':list(range(start,end)),
      'overlap_samples':list(range(max(0,start-2),start)),
      'previous_handoff':previous['handoff'] if previous else None,
      'previous_handoff_sha256':hashlib.sha256(json.dumps(previous['handoff'],sort_keys=True).encode()).hexdigest() if previous else None,
      'rules':(HERE/'rules.md').read_text('utf8'),'jobs':selected}
    dump(folder/'input.json',value)
    schema={'schema_version':'context-brief-event-output-v3','video_sha256':SOURCE_ID,'chunk_index':index,
      'observations':[{'sample_index':'exact integer, one row for EVERY supplied image including overlap','stage':'stable broad stage, English',
        'action':'concrete visible action or unclear','object_appearance':'visible appearance, not guessed identity; null if absent',
        'visibility':'observed|uncertain|not_visible','description':'English visible evidence, direction if supported, and uncertainty'}],
      'events':[{'first_sample':'integer inclusive','last_sample':'integer inclusive','kind':'transfer|addition|removal|control|lid|other',
        'action':'English','object_appearance':'English visible appearance or null','evidence_samples':['observed indices supporting this episode']}],
      'overlap_disagreements':[{'sample_index':'integer','reason':'English; empty list if none'}],
      'handoff':{'last_sample_index':end-1,'stage':'English','ongoing_action':'English or null',
        'ongoing_object_appearance':'English or null','uncertainties':['English']},
      'self_check':{'short_events_preserved':'boolean','unsupported_assertions_found':['describe any'],
        'unresolved_observations':['sample index and reason']},'actual_model':None,'usage':None}
    prompt=f'''User-authorized bounded AGY pilot. Continue this SAME console/conversation. ONLY source {SOURCE_ID}, chunk {index}.
Read ONLY this manifest first with read_file: {(folder/'input.json').as_posix()}
Read EACH listed JPEG with read_file in the given chronological order. Actual image tool results are required. No old labels, reference timestamps, other files or future chunks.
Follow its rules. Keep broad stage and concrete events separately. Do not let stage continuity swallow brief material/action changes. Do not split every repeated same-material scoop. Use uncertainty where evidence is missing. Re-read manifest metadata before final so sample IDs are exact.
Return ONE JSON object, no markdown, following the schema below. Events may include overlap indices but only supplied indices. No invented exact subsecond boundaries. The supplied previous_handoff is observed history, not proof of a new frame. Use read_file only; no writes, shell, model/API calls or permissions/settings changes. Do not reset the conversation. After final stay idle for next chronological batch.
{json.dumps(schema,ensure_ascii=False)}'''
    (folder/'prompt.txt').write_text(prompt,encoding='utf8',newline='\n')
    dump(folder/'prompt-provenance.json',{'prompt_sha256':sha(folder/'prompt.txt'),'input_sha256':sha(folder/'input.json'),
      'previous_handoff_sha256':value['previous_handoff_sha256'],'rules_sha256':p['rules_sha256'],
      'frame_hashes':[j['frame_sha256'] for j in selected],'session_id':SESSION,'pid':PID})
    return folder,prompt


def submit(index):
    state=next(s for s in bridge('status','--json') if s['id']==SESSION)
    assert state['connection']=='connected' and state['state']=='idle' and state['fullyIdle']
    session()
    requests=Path.home()/'.axmap/bridge/requests'
    if requests.exists():
        assert not [p for p in requests.glob('*.json') if (d:=read(p)).get('to')==SESSION and d.get('state') in ('sending','submitted','unknown')], 'Pending request: inspect, do not resend'
    folder,prompt=make_input(index)
    dump(folder/'idle-before-send.json',state)
    dump(folder/'send-intent.json',{'at':datetime.now(timezone.utc).isoformat(),'session_id':SESSION,'pid':PID,'prompt_sha256':sha(folder/'prompt.txt')})
    started=time.perf_counter()
    result=bridge('send','--to',SESSION,'--wait-ms','1000',prompt=prompt)
    dump(folder/'dispatch.json',result)
    dump(folder/'dispatch-timing.json',{'wall_s':time.perf_counter()-started,'scope':'console preflight/send and up-to-1s result wait'})
    assert result['state'] in ('submitted','completed'), 'Unknown delivery: no automatic retry'
    print(json.dumps({'chunk':index,'request_id':result['id'],'state':result['state']}))


def validate(value, manifest):
    assert value['schema_version']=='context-brief-event-output-v3' and value['video_sha256']==SOURCE_ID
    assert value['chunk_index']==manifest['chunk_index']
    indexes=[j['sample_index'] for j in manifest['jobs']]
    assert [o['sample_index'] for o in value['observations']]==indexes
    for o in value['observations']:
        assert set(o)=={'sample_index','stage','action','object_appearance','visibility','description'}
        assert o['visibility'] in ('observed','uncertain','not_visible')
        assert all(isinstance(o[k],str) and o[k].strip() for k in ('stage','action','description'))
        assert o['object_appearance'] is None or isinstance(o['object_appearance'],str)
    for e in value['events']:
        assert e['kind'] in ('transfer','addition','removal','control','lid','other')
        assert type(e['first_sample']) is int and type(e['last_sample']) is int
        assert indexes[0]<=e['first_sample']<=e['last_sample']<=indexes[-1]
        assert e['evidence_samples'] and all(type(i) is int and e['first_sample']<=i<=e['last_sample'] for i in e['evidence_samples'])
        assert all(next(o for o in value['observations'] if o['sample_index']==i)['visibility']=='observed' for i in e['evidence_samples'])
    assert value['handoff']['last_sample_index']==manifest['core_samples'][-1]
    assert isinstance(value['overlap_disagreements'],list) and all(x['sample_index'] in manifest['overlap_samples'] for x in value['overlap_disagreements'])
    assert value.get('actual_model') is None and value.get('usage') is None


def collect(index):
    folder=ROOT/'chunks'/f'{index:03d}';dispatch=read(folder/'dispatch.json')
    if (folder/'validated.json').exists():print('Already validated; no new request');return
    result=bridge('result',dispatch['id'],'--wait-ms','1000')
    if result['state']!='completed': print(json.dumps({'chunk':index,'state':result['state']}));return
    if not (folder/'bridge-result.json').exists():dump(folder/'bridge-result.json',result)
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
    value=json.loads(raw);manifest=read(folder/'input.json');validate(value,manifest)
    dump(folder/'full-public-response.json',{'request_id':dispatch['id'],'step_index':finals[-1][1].get('step_index'),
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
    assert [norm(x['path']) for x in observed]==expected,'Actual image tool order/count differs'
    assert all(norm(p)==norm(str(folder/'input.json')) for p in metadata_reads),'Unexpected metadata/reference read'
    for j in manifest['jobs']:assert sha(Path(j['image_absolute_path']))==j['frame_sha256']
    dump(folder/'image-tool-evidence.json',{'request_id':dispatch['id'],'session_id':SESSION,'pid':PID,'conversation_id':s['conversationId'],
      'actual_image_reads':observed,'failed_image_reads':failed,'metadata_reads':metadata_reads,'public_response_sha256':hashlib.sha256(str(result['result']).encode()).hexdigest(),
      'raw_cli_counters':[{k:e.get(k) for k in ('step_index','created_at','input_tokens','cache_read_tokens','output_tokens')} for e in selected if any(k in e for k in ('input_tokens','cache_read_tokens','output_tokens'))],
      'usage_semantics':'Unnormalized CLI counters, not billed tokens or per-call usage; provider identity and bill remain unknown',
      'human_reviewed':False})
    dump(folder/'validated.json',value)
    print(json.dumps({'chunk':index,'validated_images':len(observed),'events':len(value['events']),'conversation_id':s['conversationId']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit','collect']);p.add_argument('--chunk',type=int,default=0);a=p.parse_args()
    if a.action=='prepare':prepare()
    elif a.action=='submit':submit(a.chunk)
    else:collect(a.chunk)
