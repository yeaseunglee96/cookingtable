"""Maintain only this running experiment's existing claim; exit with its driver."""
import ctypes
import json
import os
import pathlib
import sys
import time
from ctypes import wintypes as w

H=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(H))
from coordination import lease

state=H/'execution/lease-keeper.json';lock=H/'execution/lease-keeper.lock'
with lock.open('x') as f:f.write(str(os.getpid()))

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(x):
    temp=state.with_suffix('.tmp');temp.write_text(json.dumps(x,indent=2),encoding='utf-8');temp.replace(state)

k=ctypes.WinDLL('kernel32',use_last_error=True)
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.WaitForSingleObject.restype=w.DWORD;k.CloseHandle.argtypes=[w.HANDLE]
driver_pid=int((H/'execution/active.lock').read_text());handle=k.OpenProcess(0x100000,False,driver_pid)
next_renew=time.monotonic()+1800;attempts=0
try:
    save(dict(status='monitoring_current_experiment',pid=os.getpid(),driver_pid=driver_pid))
    while True:
        progress=read(H/'execution/status.json')
        if progress['status'] in ['complete','failed']:
            if handle:
                while k.WaitForSingleObject(handle,1000)==258:pass
            if not read(H/'execution/coordination.json').get('released'):
                result=lease('release');save(dict(status='driver_finished_release_attempted',result=result,driver_status=progress['status']))
            else:save(dict(status='driver_finished_claim_released',driver_status=progress['status']))
            break
        if handle and k.WaitForSingleObject(handle,0)==0:
            save(dict(status='driver_exited_unexpectedly_check_workers',driver_pid=driver_pid));break
        if time.monotonic()>=next_renew and progress.get('stage')=='internvideo_extraction':
            manifest=H/'features/internvideo/manifest.json';p=H/'features/internvideo/progress.json'
            remaining=21268-read(p).get('samples',0) if p.exists() else 21268
            if not manifest.exists() and remaining>500:
                result=lease('renew');attempts+=1
                save(dict(status='monitoring_current_experiment',pid=os.getpid(),driver_pid=driver_pid,renewal_attempts=attempts,last_result=result))
                next_renew=time.monotonic()+(3600 if result.get('returncode')==0 else 300)
        time.sleep(10)
finally:
    if handle:k.CloseHandle(handle)
    lock.unlink(missing_ok=True)
