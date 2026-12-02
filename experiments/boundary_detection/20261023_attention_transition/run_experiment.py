"""Sequential local execution with stage logs, sleep inhibition, and failure receipts."""
import argparse
import ctypes
import json
import pathlib
import subprocess
import sys
import time
import os
import html
import threading
import datetime as dt
from ctypes import wintypes as w

H=pathlib.Path(__file__).resolve().parent

def read(p):return json.loads(p.read_text(encoding='utf-8'))

def dump(p,x):
    temp=p.with_suffix('.tmp');temp.write_text(json.dumps(x,indent=2),encoding='utf-8');temp.replace(p)
    if p.name=='status.json':
        parts=[]
        for encoder in ['gemma','internvideo']:
            manifest=H/'features'/encoder/'manifest.json';progress=H/'features'/encoder/'progress.json'
            data=read(manifest) if manifest.exists() else read(progress) if progress.exists() else {}
            done=data.get('samples',0);total=21268;percent=min(100,100*done/total)
            label='추출 완료' if data.get('status')=='READY' else f'{done:,} / {total:,} 프레임'
            parts.append(f'<h2>{encoder}</h2><p>{label}</p><progress max="100" value="{percent}"></progress>')
        stage={'waiting_existing_gemma_extraction':'Gemma attention 추출','gemma_extraction':'Gemma attention 추출','internvideo_extraction':'InternVideo attention 추출','benchmark':'경계 예측기·곡선 재학습 비교','verification':'수치·입력·추론 결과 검증','report':'보고서·그래프 생성'}.get(x.get('stage'),x.get('stage',''))
        status={'running':'실행 중','failed':'확인 필요','complete':'완료'}.get(x['status'],x['status'])
        report='<p><a href="../runs/attention_v1/report.html">결과 보고서 열기</a></p>' if x['status']=='complete' else ''
        page=f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta http-equiv="refresh" content="15"><title>S1 실험 진행</title><style>body{{max-width:760px;margin:60px auto;padding:20px;font:18px/1.6 system-ui;background:#f5f8f4;color:#21483d}}progress{{width:100%;height:24px}}h2{{font-size:20px;margin-top:32px}}</style><h1>S1 attention 실험 · {status}</h1><p>{html.escape(str(stage))}</p>'+''.join(parts)+f'<p>마지막 갱신: {time.strftime("%Y-%m-%d %H:%M:%S")}</p><p>추출 → TCN·KTS 비교 → 곡선 재학습 → 검증 → 보고서 생성</p><p>AI 라벨은 미검수 상태를 유지합니다. 추출 진행률은 학습까지 포함한 전체 진행률이 아닙니다.</p>{report}</html>'
        (p.parent/'progress.html').write_text(page,encoding='utf-8')

def ledger(action):
    from coordination import lease
    return lease(action)

def guard_lease(process,finished):
    while not finished.wait(5):
        coordination=read(H/'execution/coordination.json')
        deadline=dt.datetime.fromisoformat(coordination['confirmed_lease_expires_utc'])
        if dt.datetime.now(dt.timezone.utc)>=deadline-dt.timedelta(seconds=60) and process.poll() is None:
            dump(H/'execution/lease-stop.json',dict(status='stopped_before_confirmed_lease_expiry',child_pid=process.pid,deadline=deadline.isoformat(),reason='Renewal not confirmed; preserve completed data and stop further writes'))
            subprocess.run(['taskkill.exe','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
            return

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--wait-gemma-pid',type=int);parser.add_argument('--run',default='attention_v1');a=parser.parse_args()
    logs=H/'execution';logs.mkdir(exist_ok=True);state=logs/'status.json'
    lock=logs/'active.lock'
    with lock.open('x',encoding='utf-8') as f:f.write(str(__import__('os').getpid()))
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.SetThreadExecutionState.argtypes=[w.DWORD];k.SetThreadExecutionState.restype=w.DWORD
    assert k.SetThreadExecutionState(0x80000001),'Could not prevent system sleep for this experiment'
    began=time.perf_counter();stage='initializing'
    try:
        gemma_manifest=H/'features/gemma/manifest.json'
        if a.wait_gemma_pid and not gemma_manifest.exists():
            k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
            k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.WaitForSingleObject.restype=w.DWORD;k.CloseHandle.argtypes=[w.HANDLE]
            handle=k.OpenProcess(0x100000,False,a.wait_gemma_pid)
            if handle:
                stage='waiting_existing_gemma_extraction'
                try:
                    while k.WaitForSingleObject(handle,10000)==258:
                        progress=H/'features/gemma/progress.json'
                        value=read(progress) if progress.exists() else {}
                        dump(state,dict(status='running',stage=stage,existing_pid=a.wait_gemma_pid,progress=value,elapsed_s=time.perf_counter()-began))
                finally:k.CloseHandle(handle)
        stages=[]
        if not gemma_manifest.exists() or read(gemma_manifest).get('status')!='READY':stages.append(('gemma_extraction',['extract.py','--encoder','gemma','--batch','8']))
        ivn=H/'features/internvideo/manifest.json'
        if not ivn.exists() or read(ivn).get('status')!='READY':stages.append(('internvideo_extraction',['extract.py','--encoder','internvideo','--batch','4']))
        stages.extend([('benchmark',['benchmark.py','--run',a.run]),('verification',['verify.py','--run',a.run]),('report',['report.py','--run',a.run])])
        for stage,command in stages:
            ledger('renew')
            dump(state,dict(status='running',stage=stage,elapsed_s=time.perf_counter()-began))
            print('STAGE_START',stage,flush=True)
            logfile=logs/(stage+'.log')
            with logfile.open('a',encoding='utf-8') as output:
                process=subprocess.Popen([sys.executable,str(H/command[0]),*command[1:]],cwd=H.parents[2],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
                finished=threading.Event();watchdog=threading.Thread(target=guard_lease,args=(process,finished),daemon=True);watchdog.start()
                dump(state,dict(status='running',stage=stage,child_pid=process.pid,elapsed_s=time.perf_counter()-began))
                for line in process.stdout:
                    output.write(line);output.flush();print(line.rstrip(),flush=True)
                    dump(state,dict(status='running',stage=stage,child_pid=process.pid,elapsed_s=time.perf_counter()-began))
                code=process.wait()
                finished.set();watchdog.join(timeout=6)
            if code:raise RuntimeError(f'{stage} exited with {code}; see {logfile.name}')
        dump(state,dict(status='complete',run=a.run,elapsed_s=time.perf_counter()-began,report=str(H/'runs'/a.run/'report.html')))
        print('EXPERIMENT_COMPLETE',flush=True)
    except BaseException as error:
        dump(state,dict(status='failed',stage=stage,error=str(error),elapsed_s=time.perf_counter()-began));raise
    finally:
        k.SetThreadExecutionState(0x80000000)
        lock.unlink(missing_ok=True)
        ledger('release')

if __name__=='__main__':main()
