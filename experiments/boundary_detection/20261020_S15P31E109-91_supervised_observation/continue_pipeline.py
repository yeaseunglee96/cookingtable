"""Run authorized full-cohort stages after ongoing feature acquisitions finish."""
from datetime import datetime,timezone
import json
import subprocess
import sys
import time
import zipfile
from run import ROOT,HERE,sha,dump

OUT=HERE/'runs/20261020_full40_pipeline_v1'


def record(stage,status,**extra):
    value=dict(jira='S15P31E109-91',stage=stage,status=status,time_utc=datetime.now(timezone.utc).isoformat(),**extra)
    with (OUT/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(value,ensure_ascii=False)+'\n')
    dump(OUT/'status.json',value);print(json.dumps(value,ensure_ascii=True),flush=True)


def wait(run):
    protocol=HERE/'runs'/run/'protocol.json';started=time.monotonic();last=-1
    while True:
        if protocol.exists():
            data=json.loads(protocol.read_text(encoding='utf-8'))
            if data.get('status')=='completed':return
            if data.get('status')=='failed':raise RuntimeError('Dependency failed: '+run)
        elapsed=int(time.monotonic()-started)
        if elapsed>7200:raise TimeoutError(run)
        if elapsed//60!=last:record(run,'waiting',wait_seconds=elapsed);last=elapsed//60
        time.sleep(5)


def run(stage,command):
    record(stage,'running',command=command)
    with (OUT/(stage+'.log')).open('wb') as log:
        result=subprocess.run([sys.executable]+command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    record(stage,'completed' if result.returncode==0 else 'failed',exit_code=result.returncode)
    if result.returncode:raise RuntimeError(stage+' failed; see '+str(OUT/(stage+'.log')))


def main():
    if OUT.exists():raise RuntimeError('Pipeline run already exists')
    OUT.mkdir(parents=True)
    source=list(HERE.glob('*.py'))+list(HERE.glob('*.yaml'))+[HERE/'README.md',HERE/'environment-lock-windows.txt']
    with zipfile.ZipFile(OUT/'source_snapshot.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in source:z.write(p,p.name)
    dump(OUT/'source_sha256.json',{p.name:sha(p) for p in source})
    rel=HERE.relative_to(ROOT).as_posix()
    try:
        wait('20261020_features_mobile_diff_remaining_v1')
        receipts=['runs/20261020_features_mobile_diff_cached_v1/receipts.json','runs/20261020_features_mobile_diff_remaining_v1/receipts.json']
        run('train_mobile',[rel+'/train.py','--run','20261020_full40_mobile_v1','--receipts']+receipts)
        wait('20261020_dino40_extension_v1')
        run('train_dino',[rel+'/train.py','--run','20261020_full40_dino_v1','--receipts']+receipts+['--vector-receipts','runs/20261020_dino40_extension_v1/receipts.json'])
        wait('20261020_nonlearned_dino_rbf_v1')
        run('report',[rel+'/report.py'])
        record('pipeline','completed',report='runs/20261020_full40_comparison_v1/report.md')
    except Exception as e:
        record('pipeline','failed',error=repr(e));raise


if __name__=='__main__':main()
