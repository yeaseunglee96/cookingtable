"""Serial continuation of already-prepared work, never overall research completion."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime,timezone

H=Path(__file__).resolve().parent;R=H.parents[2]


def main():
    out=H/'controller/sequence001';out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ)
    for key in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','RUNPOD_API_KEY']:env.pop(key,None)
    def state(stage,**extra):
        (out/'status.json').write_text(json.dumps({'at':datetime.now(timezone.utc).isoformat(),'research_state':'active','stage':stage,**extra},indent=2),'utf-8')
    def stopped():return (H/'STOP').exists()
    parent=H/'runs/frozen_v3'
    state('waiting_for_frozen16')
    while not (parent/'completion.json').exists():
        if stopped():state('stopped_by_user');return
        if (parent/'failure.json').exists():state('parent_attempt_failed_no_retry');return
        time.sleep(2)
    stages=[('frozen_followup',[sys.executable,str(H/'frozen_followup.py'),'run']),
            ('decode_hardware_pilot',[sys.executable,str(H/'hardware_probe.py')])]
    for name,command in stages:
        if stopped():state('stopped_by_user');return
        with (out/f'{name}.stdout.log').open('wb') as stdout,(out/f'{name}.stderr.log').open('wb') as stderr:
            child=subprocess.Popen(command,cwd=R,env=env,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
            state(name,pid=child.pid,command=command)
            last=0
            while child.poll() is None:
                if stopped():
                    subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                    child.wait();state('stopped_by_user',stopped_stage=name);return
                if time.time()-last>15:state(name,pid=child.pid,command=command);last=time.time()
                time.sleep(2)
            if child.returncode:
                state('stage_failed_no_retry',failed_stage=name,exit_code=child.returncode);return
    state('prepared_sequence_complete_next_research_decision',overall_research_complete=False)


if __name__=='__main__':main()
