"""Independent bounded checkpoint/final Git supervisor for the user deadline."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import continuation_runner as p
import run as base

def publish(label):
    log=p.ROOT/f'publish-{label}.log'
    for attempt in range(2):
        with log.open('ab') as out:
            r=subprocess.run([sys.executable,str(p.HERE/'publish_until1740.py')],cwd=p.REPO,
              env=dict(os.environ,PYTHONIOENCODING='utf-8'),stdout=out,stderr=subprocess.STDOUT,timeout=360,creationflags=base.CREATE_NO_WINDOW)
        if r.returncode==0:
            head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=p.REPO,text=True).strip()
            p.write(p.ROOT/f'published-{label}.json',{'at':p.now(),'head':head,'attempt':attempt+1,'published':True})
            return
        time.sleep(3)
    p.write(p.ROOT/f'publication-failure-{label}.json',{'at':p.now(),'log':str(log),'published':False})

if __name__=='__main__':
    p.write(p.ROOT/'supervisor.json',{'pid':os.getpid(),'at':p.now(),'intermediate':'2026-10-27T08:10:00+00:00',
      'final_after':'2026-10-27T08:40:20+00:00','stop_dispatch':'2026-10-27T08:25:00+00:00'})
    intermediate=False
    while p.now()<'2026-10-27T08:40:20+00:00':
        if not intermediate and p.now()>='2026-10-27T08:10:00+00:00':
            publish('1710');intermediate=True
        time.sleep(15)
    publish('final1740')
    print('FINAL_DEADLINE_GIT_CHECKPOINT_FINISHED',flush=True)
