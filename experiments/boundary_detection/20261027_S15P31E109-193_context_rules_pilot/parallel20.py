"""Use four user-opened AGY consoles; one original and its clips stay together."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pilot20 as p
import run as base

PROFILES=[('w0',23224,'63e87a0c-485d-451b-a890-3ea41d00d389'),
 ('w1',22032,'a79246a2-b11c-4bd0-ab88-43e1d84c4b1f'),
 ('w2',24884,'4a3692fa-b08a-461e-a733-8c56afb7f391'),
 ('w3',13700,'fc22c46e-7a2b-4f85-a5f5-5c7ee635cfc4')]


def validate_plan(plan,selection):
    workers=plan['workers'];assert len(workers)==4
    assert len({w['session_id'] for w in workers.values()})==4
    assert len({w['pid'] for w in workers.values()})==4
    ordinals=[n for w in workers.values() for n in w['original_ordinals']]
    assert sorted(ordinals)==sorted(o['ordinal'] for o in selection['originals']),'Missing or duplicate original assignment'
    expected={c['clip_sha256'] for o in selection['originals'] for c in o['clips']}
    assert set(plan['clip_to_worker'])==expected
    for o in selection['originals']:
        owner=next(k for k,w in workers.items() if o['ordinal'] in w['original_ordinals'])
        assert all(plan['clip_to_worker'][c['clip_sha256']]==owner for c in o['clips']),'One original split across sessions'


def prepare():
    path=p.ROOT/'parallel-assignment.json';assert not path.exists(),'Parallel assignment is immutable'
    selection=base.read(p.ROOT/'selection.json');workers={};weights={}
    for key,pid,sid in PROFILES:
        s=base.read(Path.home()/'.axmap/bridge/sessions'/f'{sid}.json')
        assert s['pid']==pid and s['transport']=='console'
        workers[key]={'session_id':sid,'pid':pid,'started_at':s['startedAt'],'conversation_id':s.get('conversationId'),
          'original_ordinals':[],'new_model_processes':0}
        weights[key]=0
    remaining=[]
    for o in selection['originals']:
        weight=sum(not (p.clip_root(c)/'chunks'/f'{i:03d}'/'validated.json').exists() for c in o['clips'] for i in range(c['chunks']))
        started=any((p.clip_root(c)/'chunks'/f'{i:03d}'/'dispatch.json').exists() for c in o['clips'] for i in range(c['chunks']))
        if started or not weight:
            workers['w0']['original_ordinals'].append(o['ordinal']);weights['w0']+=weight
        else:remaining.append((weight,o))
    for weight,o in sorted(remaining,key=lambda t:(-t[0],t[1]['ordinal'])):
        key=min(weights,key=lambda k:(weights[k],k));workers[key]['original_ordinals'].append(o['ordinal']);weights[key]+=weight
    route={c['clip_sha256']:key for key,w in workers.items() for o in selection['originals'] if o['ordinal'] in w['original_ordinals'] for c in o['clips']}
    plan={'at':p.now(),'authorization':'User opened3 additional AGY consoles and explicitly requested4 videos concurrently',
      'workers':workers,'clip_to_worker':route,'estimated_remaining_requests':weights,
      'policy':'One original, all its retained clips and chronological chunks remain in one console; no duplicate dispatch or migrating in-flight request',
      'selection_unchanged':True,'rules_unchanged':True,'request_ceiling_unchanged':77,'direct_api_calls':0,'new_model_processes':0}
    validate_plan(plan,selection)
    for c in p.all_clips():
        for folder in (p.clip_root(c)/'chunks').glob('*'):
            if (folder/'prompt-provenance.json').exists():
                assert base.read(folder/'prompt-provenance.json')['session_id']==workers[route[c['clip_sha256']]]['session_id'],'Existing clip migration prohibited'
    base.dump(path,plan)
    print(json.dumps({'remaining_requests':weights,'assignments':{k:w['original_ordinals'] for k,w in workers.items()}}))


def run():
    plan=base.read(p.ROOT/'parallel-assignment.json');validate_plan(plan,base.read(p.ROOT/'selection.json'))
    children={};logs=[]
    for key in plan['workers']:
        folder=p.ROOT/'worker-logs';folder.mkdir(exist_ok=True)
        stream=(folder/f'{key}.log').open('ab');logs.append(stream)
        env=dict(os.environ,PILOT20_WORKER=key,PYTHONIOENCODING='utf-8')
        child=subprocess.Popen([sys.executable,'-u',str(p.HERE/'pilot20.py'),'run'],cwd=p.REPO,env=env,
          stdout=stream,stderr=subprocess.STDOUT,creationflags=base.CREATE_NO_WINDOW)
        children[key]=child
    last=None
    try:
        while True:
            p.progress();progress=base.read(p.ROOT/'progress.json');states={}
            for key,child in children.items():
                path=p.ROOT/'worker-state'/f'{key}.json'
                state=base.read(path) if path.exists() else {'status':'starting','controller_pid':child.pid}
                if child.poll() is not None and not path.exists():state['status']='crashed_before_registration'
                states[key]=state
            payload={'at':p.now(),'progress':progress,'workers':states}
            p.write(p.ROOT/'parallel-progress.json',payload)
            signature=(progress['completed_requests'],tuple((k,s.get('status'),s.get('active_request_id')) for k,s in states.items()))
            if signature!=last:print(json.dumps(payload),flush=True);last=signature
            if progress['completed_originals']==20:print('ALL20 ORIGINALS COMPLETE',flush=True);break
            time.sleep(5)
    finally:
        for stream in logs:stream.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','run']);args=parser.parse_args()
    if args.action=='prepare':prepare()
    else:run()
