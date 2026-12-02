"""Bounded noninteractive axMap commands; never extend an unconfirmed lease."""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import time

H=pathlib.Path(__file__).resolve().parent
STATE=H/'execution/coordination.json'

def write(x):
    temp=STATE.with_suffix('.tmp');temp.write_text(json.dumps(x,indent=2),encoding='utf-8');temp.replace(STATE)

def execute(arguments,timeout=25):
    node=shutil.which('node.exe');script=pathlib.Path(os.environ['APPDATA'])/'npm/node_modules/axmap-cli/bin/axmap.mjs'
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
    start=time.perf_counter()
    process=subprocess.Popen([node,str(script),*arguments],cwd=H.parents[2],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace')
    try:
        process.communicate(timeout=timeout)
        return dict(returncode=process.returncode,timed_out=False,seconds=time.perf_counter()-start)
    except subprocess.TimeoutExpired:
        # This PID is the process created above, never a guessed or unrelated app.
        subprocess.run(['taskkill.exe','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,timeout=10)
        process.communicate(timeout=5)
        return dict(returncode=None,timed_out=True,seconds=time.perf_counter()-start)

def lease(action):
    state=json.loads(STATE.read_text(encoding='utf-8'))
    args=[action,'--session','codex-attention-20261023']
    if action=='renew':args.extend(['--ttl','4h'])
    else:args.insert(1,'experiments/boundary_detection/20261023_attention_transition')
    try:result=execute(args)
    except Exception as e:result=dict(returncode=None,timed_out=False,error=type(e).__name__)
    now=dt.datetime.now(dt.timezone.utc)
    state['last_action']=action;state['last_result']=result;state['last_attempt_utc']=now.isoformat()
    if result.get('returncode')==0:
        if action=='renew':state['confirmed_lease_expires_utc']=(now+dt.timedelta(hours=4)).isoformat()
        else:state['released']=True
    write(state)
    if action=='renew' and now>=dt.datetime.fromisoformat(state['confirmed_lease_expires_utc']):
        raise RuntimeError('Confirmed axMap lease expired; stop writes and re-claim before resuming')
    return result
