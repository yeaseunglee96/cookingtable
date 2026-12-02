"""Check the repository's existing Git credential path without displaying secrets."""
import json
import os
import pathlib
import subprocess
import requests

H=pathlib.Path(__file__).resolve().parents[1]
env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
p=subprocess.Popen(['git','-c','credential.interactive=false','credential','fill'],cwd=H.parents[2],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace')
result={'existing_credential_available':False}
try:
    output,error=p.communicate('url=https://lab.ssafy.com/s15-final/S15P31E109.git\n\n',timeout=15)
    if p.returncode==0:
        fields=dict(line.split('=',1) for line in output.splitlines() if '=' in line)
        if fields.get('username') and fields.get('password'):
            result['existing_credential_available']=True
            response=requests.get('https://lab.ssafy.com/s15-final/S15P31E109.git/info/refs?service=git-upload-pack',auth=(fields['username'],fields['password']),timeout=(8,12),allow_redirects=False)
            result['authenticated_git_read_status']=response.status_code
    else:result['helper_exit_code']=p.returncode
except subprocess.TimeoutExpired:
    subprocess.run(['taskkill.exe','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    p.communicate(timeout=5);result['helper_timeout']=True
except Exception as e:result['error_type']=type(e).__name__
(H/'execution/git-auth-diagnostic.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result),flush=True)
