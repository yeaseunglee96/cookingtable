"""Compare bounded read-only Git transport options; print no refs or credentials."""
import json
import os
import pathlib
import subprocess
import time

H=pathlib.Path(__file__).resolve().parents[1];env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
results=[]
for name,options in [('http1_only',['-c','http.version=HTTP/1.1']),('noninteractive_only',['-c','credential.interactive=false'])]:
    start=time.perf_counter();p=subprocess.Popen(['git',*options,'ls-remote','--heads','origin','refs/heads/axmap/claims'],cwd=H.parents[2],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        output,error=p.communicate(timeout=20);r=dict(option=name,returncode=p.returncode,timed_out=False,seconds=time.perf_counter()-start,returned_ref_count=len(output.splitlines()))
    except subprocess.TimeoutExpired:
        subprocess.run(['taskkill.exe','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10);p.communicate(timeout=5)
        r=dict(option=name,returncode=None,timed_out=True,seconds=time.perf_counter()-start)
    results.append(r);print(json.dumps(r),flush=True)
(H/'execution/git-transport-diagnostic.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
