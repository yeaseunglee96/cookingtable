"""Finish the authorized detached run, render AI boundary overlays, record index."""
import argparse, csv, ctypes, datetime as dt, io, json, os, pathlib, shutil, subprocess, sys, time, traceback
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2];SESSION='codex-shape-20261023'
CLI=pathlib.Path(os.environ['APPDATA'])/'npm/node_modules/axmap-cli/bin/axmap.mjs'

def cli(args):
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
    proc=subprocess.Popen([shutil.which('node.exe'),str(CLI),*args],cwd=R,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        out,err=proc.communicate(timeout=30)
        return dict(returncode=proc.returncode,stdout=out.decode('utf-8','replace')[-2000:],stderr=err.decode('utf-8','replace')[-1000:])
    except subprocess.TimeoutExpired:
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        proc.communicate();return dict(returncode=None,timed_out=True)

def write(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)

def index(out):
    result=cli(['claim','experiments/index.csv','--session',SESSION,'--ttl','4h','--intent','Register completed signal shape benchmark'])
    if result['returncode']!=0:
        write(H/'index-pending.json',dict(status='pending',reason='Index claim unavailable; preserved without write',coordination=result,report_path=str(out/'report.html')));return
    try:
        path=R/'experiments/index.csv';before=path.read_bytes();rows=list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))));header=list(rows[0])
        key=H.name
        assert not any(row['id']==key for row in rows),'Do not overwrite an existing row'
        newline='\r\n' if b'\r\n' in before else '\n'
        record=dict(id=key,kind='experiment',family='boundary_detection',path=H.relative_to(R).as_posix(),title='AI50 신호별 시간 패턴 학습 후 attention 결합 동등조건 비교',status='completed',reference_status='unreviewed_ai_only',report_path=(out/'report.html').relative_to(R).as_posix(),depends_on='20261023_attention_transition;20261022_S15P31E109-134_ai50_best_embedding_signals',notes='Verified numeric run; AI boundary overlays rendered; unreviewed previously exposed development set; local only; Jira not issued')
        buf=io.StringIO(newline='');csv.writer(buf,lineterminator=newline).writerow([record.get(k,'') for k in header])
        updated=before+(b'' if before.endswith(b'\n') else newline.encode())+buf.getvalue().encode('utf-8')
        assert path.read_bytes()==before
        temp=H/'index-update.tmp';temp.write_bytes(updated);temp.replace(path)
        write(H/'index-registration.json',dict(status='registered',row=record))
        write(H/'index-pending.json',dict(status='resolved',report_path=record['report_path']))
    finally:cli(['release','experiments/index.csv','--session',SESSION])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pid',type=int,required=True);parser.add_argument('--run',required=True);args=parser.parse_args()
    out=H/'runs'/args.run
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_uint];kernel.OpenProcess.restype=ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint];kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.OpenProcess(0x100000,False,args.pid)
    assert handle,'Could not monitor the exact training process'
    began=time.time();next_renew=began+1800;expires=dt.datetime.fromisoformat('2026-10-23T10:39:41.259+00:00').timestamp()
    while kernel.WaitForSingleObject(handle,0)==258:
        now=time.time()
        if now>=next_renew:
            result=cli(['renew','--session',SESSION,'--ttl','4h'])
            if result['returncode']==0:expires=time.time()+4*3600;next_renew=time.time()+3600
            else:next_renew=time.time()+300
            write(H/'coordination.json',dict(status='monitoring',confirmed_expires=expires,last_renewal=result))
        if now>=expires-60:
            subprocess.run(['taskkill','/PID',str(args.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            raise RuntimeError('Stopped own training process before confirmed claim expiry')
        time.sleep(10)
    kernel.CloseHandle(handle)
    assert (out/'completion.json').exists(),'Training did not complete; inspect stderr.log and failure.json'
    assert json.loads((out/'completion.json').read_text(encoding='utf-8'))['status']=='verified_complete'
    write(H/'supervision.json',dict(status='rendering_ai_reference_overlays',utc=dt.datetime.now(dt.timezone.utc).isoformat()))
    with (H/'render.stdout.log').open('w',encoding='utf-8') as stdout,(H/'render.stderr.log').open('w',encoding='utf-8') as stderr:
        subprocess.run([sys.executable,str(H/'render_curves.py'),'--run',args.run],cwd=H,stdout=stdout,stderr=stderr,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    index(out)
    write(H/'supervision.json',dict(status='benchmark_and_reference_graphs_complete',report=str(out/'report.html'),gallery=str(out/'gallery.html'),utc=dt.datetime.now(dt.timezone.utc).isoformat()))

if __name__=='__main__':
    try:main()
    except Exception as error:
        traceback.print_exc();write(H/'supervision.json',dict(status='failed',error=type(error).__name__,message=str(error)));raise
    finally:
        result=cli(['release',H.relative_to(R).as_posix(),'--session',SESSION])
        write(H/'claim-release.json',result)
