"""Reproducible entry points; original media/labels remain untouched."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def dump(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')


def fetch(args):
    cohort_path=HERE/'runs/20261020_cohort_audit_v1/cohort.json'
    c=json.loads(cohort_path.read_text(encoding='utf-8'))
    selected=[v for v in c['videos'] if not (ROOT/v['cache_path']).is_file()]
    out=HERE/'runs'/args.run
    if out.exists():
        raise RuntimeError('Run already exists')
    out.mkdir(parents=True)
    command=['git','lfs','fetch','origin','--include='+','.join(v['path'] for v in selected),'--exclude=']
    receipt=dict(jira='S15P31E109-91',status='running',started_utc=datetime.now(timezone.utc).isoformat(),
                 cohort_sha256=sha(cohort_path),script_sha256=sha(__file__),command=command,selected_oids=[v['oid'] for v in selected],
                 selected_bytes=sum(v['file_size'] for v in selected),original_worktree_untouched=True)
    dump(out/'receipt.json',receipt)
    if selected:
        with (out/'fetch.log').open('wb') as log:
            result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        code=result.returncode
    else:
        code=0
    missing=[v['oid'] for v in c['videos'] if not (ROOT/v['cache_path']).is_file() or (ROOT/v['cache_path']).stat().st_size!=v['file_size']]
    receipt.update(status='completed' if code==0 and not missing else 'failed',exit_code=code,missing_oids=missing,finished_utc=datetime.now(timezone.utc).isoformat())
    dump(out/'receipt.json',receipt)
    print(json.dumps(dict(status=receipt['status'],fetched_candidates=len(selected),missing=len(missing))),flush=True)
    return code or bool(missing)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['fetch'])
    p.add_argument('--run',default='20261020_selected_lfs_fetch_v1')
    sys.exit(fetch(p.parse_args()))
