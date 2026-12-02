"""Update only this experiment's index row under an axMap claim.

Coordination failure is recorded separately and never changes numeric results.
"""
import csv
import io
import json
import os
import pathlib
import subprocess
from extract import H,dump,sha
from coordination import execute

def update(run):
    root=H.parents[2];index=root/'experiments/index.csv';key='20261023_attention_transition'
    cli=pathlib.Path(os.environ['APPDATA'])/'npm/axmap.cmd';session='codex-attention-20261023';claimed=False
    try:
        claim=execute(['claim','experiments/index.csv','--session',session,'--intent','Record verified attention benchmark report','--ttl','4h'])
        if claim['returncode']!=0:raise RuntimeError('Index claim unavailable; no index write')
        claimed=True;before=index.read_bytes();lines=before.splitlines(keepends=True)
        found=[j for j,line in enumerate(lines) if line.startswith((key+',').encode())]
        if len(found)!=1:raise RuntimeError('Expected exactly one existing local experiment row')
        header=next(csv.reader([lines[0].decode('utf-8-sig')]));row=next(csv.reader([lines[found[0]].decode('utf-8')]))
        values=dict(zip(header,row));values.update(status='completed',report_path=f'experiments/boundary_detection/{key}/runs/{run}/report.html',notes='Verified local experiment; unreviewed AI references; previously exposed development test; Jira key not issued; no push or Jira publication')
        buf=io.StringIO(newline='');writer=csv.writer(buf,lineterminator='\r\n' if lines[found[0]].endswith(b'\r\n') else '\n');writer.writerow([values[k] for k in header])
        lines[found[0]]=buf.getvalue().encode('utf-8')
        if index.read_bytes()!=before:raise RuntimeError('Index changed during read; preserved without write')
        temp=H/'execution/index-update.csv.tmp';temp.write_bytes(b''.join(lines));temp.replace(index)
        status=dict(status='updated',experiment=key,run=run,index_sha256=sha(index))
    except Exception as error:
        status=dict(status='pending',experiment=key,run=run,error=str(error),report_path=f'runs/{run}/report.html')
        dump(H/'index-pending.json',status)
    finally:
        if claimed:
            try:execute(['release','experiments/index.csv','--session',session])
            except Exception:pass
    dump(H/'index-update.json',status)
    return status
