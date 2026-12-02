"""Bounded four-console continuation; no new dispatch after17:25, stop17:40KST."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import continuation_runner as p
import run as base

LAST='2026-10-27T08:25:00+00:00'
STOP='2026-10-27T08:40:00+00:00'

def prepare():
    assert not (p.ROOT/'protocol.json').exists()
    prior=base.read(p.HERE/'runs/pilot20-v4/parallel-assignment.json')
    done={o['original_sha256'] for o in base.read(p.HERE/'runs/pilot20-v4/selection.json')['originals']}
    rows=base.read(p.AUDIT/'allocation_v2/allocation.json')
    inventory={r['clip_sha256']:r for r in base.read(p.AUDIT/'input_audit_v1/clips.json')}
    groups=defaultdict(list)
    for r in rows:
        if r['original_sha256'] not in done:groups[r['original_sha256']].append(r)
    out=[]
    order=sorted(groups.items(),key=lambda x:(min({'train':0,'validation':1,'test':2}.get(r['allocation'],3) for r in x[1]),sum(r['duration_s'] for r in x[1]),x[0]))
    for ordinal,(oid,rs) in enumerate(order,1):
        cs=[]
        for row in sorted(rs,key=lambda r:(r['original_time_offset_s'],r['clip_sha256'])):
            c={k:row[k] for k in ['clip_sha256','original_sha256','source_key','source_group','duration_s','original_time_offset_s','original_keep','crop_xywh','labels_path','project_path','labels_sha256','project_sha256','allocation','exposure']}
            c.update(media_absolute_path=inventory[c['clip_sha256']]['usable_media']['path'].replace('\\','/'),
              human_reviewed=False,sample_count=math.ceil(c['duration_s']),chunks=math.ceil(math.ceil(c['duration_s'])/32))
            cs.append(c)
        out.append({'ordinal':ordinal,'original_sha256':oid,'duration_s':sum(c['duration_s'] for c in cs),'clips':cs})
    assert len(out)==80
    base.dump(p.ROOT/'selection.json',{'created_at':p.now(),'originals':out,'excluded_completed_originals':sorted(done),
      'selection':'Remaining AI100 originals;TRAIN then validation then test,short retained duration first;all clips of one original chronological in same console. Strong short/TRAIN early-stop bias; no quality/generalization benchmark.',
      'clips':sum(len(o['clips']) for o in out),'images':sum(c['sample_count'] for o in out for c in o['clips']),
      'requests':sum(c['chunks'] for o in out for c in o['clips']),
      'manifest_sha256':base.sha(p.REPO/'data/ai_training_100_20261021/manifest.json'),
      'allocation_sha256':base.sha(p.AUDIT/'allocation_v2/allocation.json')})
    workers={};route={}
    for key,old in prior['workers'].items():
        s=base.read(Path.home()/'.axmap/bridge/sessions'/f"{old['session_id']}.json")
        assert s['pid']==old['pid'] and s['startedAt']==old['started_at']
        workers[key]={**old,'conversation_id':s['conversationId'],'original_ordinals':[]}
    for o in out:
        key=f"w{(o['ordinal']-1)%4}";workers[key]['original_ordinals'].append(o['ordinal'])
        for c in o['clips']:route[c['clip_sha256']]=key
    base.dump(p.ROOT/'parallel-assignment.json',{'at':p.now(),'workers':workers,'clip_to_worker':route,
      'policy':'Fixed round-robin over short-first order; no in-flight migration;one original per native console until complete or cutoff.'})
    base.dump(p.ROOT/'protocol.json',{'created_at':p.now(),'jira':'S15P31E109-193','user_authorization':'Four user AGY sessions until17:40KST;then Git cleanup before18:00.',
      'last_dispatch_utc':LAST,'stop_utc':STOP,'runner_sha256':base.sha(p.HERE/'continuation_runner.py'),
      'controller_sha256':base.sha(Path(__file__)),'collector_sha256':base.sha(p.HERE/'collect_deadline.py'),
      'rules_sha256':base.sha(p.HERE/'rules.md'),'selection_sha256':base.sha(p.ROOT/'selection.json'),
      'frames_policy':'On-demand per-clip decode+PTS+SHA verification;freeze preparation-receipt before first dispatch;never provide labels.',
      'frame_extraction':'Unchanged pilot20.prepare;1fps32core+2overlap,batches<=16;full clip extraction only when assigned.',
      'scope_policy':'Read_file only,supplied images/input only. Own-public-history deviations quarantined;other external files rejected and worker stops. No reviewed flags changed.',
      'deadline_policy':'Stop new dispatch17:25 for15min drain;poll existing request until17:40 then persist unresolved UUID and stop controller. Never resend. Native consoles remain open.',
      'actual_model':None,'usage':None,'billed_cost':None,'new_model_processes':0,'direct_api_calls':0,
      'human_reviewed':False,'no_recipe_merging':True,'no_training_or_evaluation':True})
    progress()
    print('PREPARED80 remaining originals;cutoff17:25/drain17:40',flush=True)

def progress():
    selection=base.read(p.ROOT/'selection.json');requests=images=clips=originals=scope_bad=0;active=[]
    for o in selection['originals']:
        complete=True
        for c in o['clips']:
            n=0
            for i in range(c['chunks']):
                folder=p.clip_root(c)/'chunks'/f'{i:03d}'
                if (folder/'validated.json').exists():
                    requests+=1;n+=1;images+=len(base.read(folder/'input.json')['core_samples'])
                    scope_bad+=base.read(folder/'image-tool-evidence.json').get('protocol_compliant') is False
            clips+=n==c['chunks'];complete &= n==c['chunks']
        originals+=complete
    for path in (p.ROOT/'worker-state').glob('*.json'):
        s=base.read(path)
        active.append({k:s.get(k) for k in ['worker','status','active_request_id','active_clip','active_chunk','error']})
    result={'at':p.now(),'completed_originals':originals,'total_originals':80,'completed_clips':clips,
      'total_clips':selection['clips'],'completed_requests':requests,'completed_unique_images':images,
      'scope_deviation_chunks':scope_bad,'workers':active,'last_dispatch_utc':LAST,'stop_utc':STOP}
    p.write(p.ROOT/'progress.json',result);return result

def worker():
    p.configure_worker();protocol=base.read(p.ROOT/'protocol.json')
    assert base.sha(Path(__file__))==protocol['controller_sha256']
    assert base.sha(p.HERE/'collect_deadline.py')==protocol['collector_sha256']
    try:
        for c in p.assigned_clips():
            if p.now()>=LAST:break
            p.worker_state(status='preparing',active_clip=c['clip_sha256'],active_request_id=None)
            p.prepare(c)
            receipt=p.clip_root(c)/'preparation-receipt.json'
            if not receipt.exists():base.dump(receipt,{'at':p.now(),'frames_manifest_sha256':base.sha(p.clip_root(c)/'frames.json'),'media_sha256':c['clip_sha256'],'human_reviewed':False})
            for i in range(c['chunks']):
                folder=p.clip_root(c)/'chunks'/f'{i:03d}'
                if (folder/'validated.json').exists():continue
                if not folder.exists():
                    if p.now()>=LAST:break
                    p.submit(c,i)
                assert (folder/'dispatch.json').exists(),'Intent without receipt;no resend'
                p.worker_state(status='running',active_request_id=base.read(folder/'dispatch.json')['id'],active_clip=c['clip_sha256'],active_chunk=i)
                while not (folder/'validated.json').exists():
                    if p.now()>=STOP:
                        p.worker_state(status='deadline_unresolved');return
                    p.collect(c,i)
                    if not (folder/'validated.json').exists():time.sleep(8)
                p.worker_state(status='ready',active_request_id=None)
                if p.now()>=LAST:break
            if p.now()>=LAST:break
        p.worker_state(status='deadline_stopped' if p.now()>=LAST else 'assigned_complete',active_request_id=None)
    except BaseException as e:
        p.worker_state(status='failed',error=type(e).__name__+': '+str(e));raise

def coordinator():
    children=[]
    for key in base.read(p.ROOT/'parallel-assignment.json')['workers']:
        folder=p.ROOT/'worker-logs';folder.mkdir(exist_ok=True)
        stream=(folder/f'{key}.log').open('ab')
        child=subprocess.Popen([sys.executable,'-u',str(Path(__file__)),'worker'],cwd=p.REPO,
          env=dict(os.environ,PILOT20_WORKER=key,PYTHONIOENCODING='utf-8'),stdout=stream,stderr=subprocess.STDOUT,creationflags=base.CREATE_NO_WINDOW)
        stream.close();children.append(child)
    p.write(p.ROOT/'coordinator.json',{'pid':os.getpid(),'children':[c.pid for c in children],'at':p.now()})
    while p.now()<STOP:
        value=progress()
        if all(c.poll() is not None for c in children):break
        time.sleep(10)
    print('CONTINUATION_STOPPED',progress(),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','run','worker','progress']);a=ap.parse_args()
    if a.action=='prepare':prepare()
    elif a.action=='run':coordinator()
    elif a.action=='worker':worker()
    else:print(progress())
