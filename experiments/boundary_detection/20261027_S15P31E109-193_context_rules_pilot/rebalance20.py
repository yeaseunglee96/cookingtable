"""Move only wholly unstarted original15 to the now-idle w2 console."""
import json
import os
import subprocess
import sys
import pilot20 as p
import parallel20
import run as base

plan_path=p.ROOT/'parallel-assignment.json'
receipt=p.ROOT/'unstarted-rebalance-1.json'
assert not receipt.exists(), 'One explicit rebalance only; never replay'
plan=base.read(plan_path)
states={k:base.read(p.ROOT/'worker-state'/f'{k}.json') for k in ('w1','w2')}
assert states['w2']['status']=='complete' and not states['w2']['active_request_id']
original=next(o for o in base.read(p.ROOT/'selection.json')['originals'] if o['ordinal']==15)
assert 15 in plan['workers']['w1']['original_ordinals']
assert all(not list(p.clip_root(c).glob('chunks/*/dispatch.json')) for c in original['clips'])
assert all(not list(p.clip_root(c).glob('chunks/*/send-intent.json')) for c in original['clips'])
controller=states['w1']['controller_pid']
check=f"$taskProcess=Get-CimInstance Win32_Process -Filter 'ProcessId = {controller}'; if ($taskProcess.CommandLine -notlike '*repair_worker1_20.py*') {{throw 'Wrong controller'}}; Stop-Process -Id {controller} -ErrorAction Stop"
subprocess.run(['powershell','-NoProfile','-Command',check],check=True,creationflags=base.CREATE_NO_WINDOW)
assert all(not list(p.clip_root(c).glob('chunks/*/dispatch.json')) for c in original['clips'])
backup=p.ROOT/'parallel-assignment-before-rebalance-1.json'
assert not backup.exists()
backup.write_bytes(plan_path.read_bytes())
plan['workers']['w1']['original_ordinals'].remove(15)
plan['workers']['w2']['original_ordinals'].append(15)
for c in original['clips']:plan['clip_to_worker'][c['clip_sha256']]='w2'
plan['assignment_amendment']='unstarted-rebalance-1.json'
parallel20.validate_plan(plan,base.read(p.ROOT/'selection.json'))
p.write(plan_path,plan)
p.write(receipt,{'at':p.now(),'original_ordinal':15,'from':'w1','to':'w2',
  'reason':'Use completed w2 to reduce tail; no part of original15 has been dispatched.',
  'previous_plan_sha256':base.sha(backup),'current_plan_sha256':base.sha(plan_path),
  'stopped_local_controller_pid':controller,'native_console_processes_stopped':0,
  'preserved_inflight_request':states['w1']['active_request_id'],
  'existing_video_context_migrated':False,'new_model_processes':0,'extra_labeling_requests':0})
for key,script,args in [('w1','repair_worker1_20.py',[]),('w2','pilot20.py',['run'])]:
    log=(p.ROOT/'worker-logs'/f'{key}-rebalance.log').open('ab')
    child=subprocess.Popen([sys.executable,'-u',str(p.HERE/script),*args],cwd=p.REPO,
      env=dict(os.environ,PILOT20_WORKER=key,PYTHONIOENCODING='utf-8'),
      stdout=log,stderr=subprocess.STDOUT,creationflags=base.CREATE_NO_WINDOW)
    log.close()
    print(json.dumps({'worker':key,'new_local_controller_pid':child.pid}))
