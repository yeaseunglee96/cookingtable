"""Supervise the owned runner and publish existing-run checkpoints, no AI calls."""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
import pilot20 as p
import run as base

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--pid',required=True,type=int);args=parser.parse_args()
    kernel=ctypes.windll.kernel32
    kernel.OpenProcess.restype=ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.OpenProcess(0x00100000,False,args.pid)
    assert handle,'Owned runner not found'
    state_path=p.REPO/'.axmap/pilot20-monitor.json';published=5;last_renew=0;last_progress=None
    env=dict(os.environ,AXMAP_AGENT='context-rules-193',AXMAP_SESSION='context-rules-pilot20-20261027')
    try:
        while True:
            status=base.read(p.ROOT/'progress.json')
            if status!=last_progress:print(json.dumps(status),flush=True);last_progress=status
            if time.monotonic()-last_renew>600:
                r=subprocess.run(['node',r'C:/Users/SSAFY/Desktop/axMap/bin/axmap.mjs','renew'],cwd=p.REPO,env=env,capture_output=True)
                assert r.returncode==0,'Claim renewal failed'
                last_renew=time.monotonic()
            done=status['completed_originals']
            threshold=max((n for n in [5,10,15,20] if n<=done),default=0)
            if threshold>published:
                r=subprocess.run([sys.executable,str(p.HERE/'publish20_checkpoint.py')],cwd=p.REPO,capture_output=True)
                if r.returncode:
                    p.write(state_path,{'at':p.now(),'status':'publication_failed','stdout':r.stdout.decode('utf8',errors='replace')[-1200:],'stderr':r.stderr.decode('utf8',errors='replace')[-1500:]})
                    raise RuntimeError('Checkpoint publication failed; inspect local monitor state')
                print(r.stdout.decode('utf8',errors='replace'),flush=True);published=threshold
            running=kernel.WaitForSingleObject(handle,0)==258
            state={'at':p.now(),'status':'complete' if done==20 else ('running' if running else 'runner_exited'),
              'owned_runner_pid':args.pid,'completed_originals':done,'published_threshold':published}
            p.write(state_path,state)
            if done==20 or not running:print(json.dumps(state),flush=True);break
            time.sleep(30)
    finally:kernel.CloseHandle(handle)
