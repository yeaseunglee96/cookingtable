
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Lossless research asset restore and portable PostgreSQL checkpoints."""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote,urlparse

ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
REPO=ROOT if (ROOT/'db/compose.yaml').exists() else ROOT/'S15P31E109'

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()

def docker(args,**kwargs):
    cmd=['docker','compose','--project-directory',str(REPO/'db'),'-f',str(REPO/'db/compose.yaml'),'exec','-T','db',*args]
    return subprocess.run(cmd,check=True,**kwargs)

def sql(database,query):
    return docker(['psql','-X','-q','-At','-v','ON_ERROR_STOP=1','-U','robotable','-d',database],input=query,text=True,encoding='utf8',capture_output=True).stdout.strip()

def counts(database):
    names=sql(database,"SELECT table_name FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE' ORDER BY table_name;").splitlines()
    return {name:int(sql(database,'SELECT count(*) FROM recipe_pilot."'+name+'";')) for name in names}

def assets():
    index=json.loads((REPO/'research/asset_index.json').read_text(encoding='utf8'))
    cache=REPO/'research/.asset_cache';cache.mkdir(exist_ok=True)
    for filename in index['archives']:
        with zipfile.ZipFile(REPO/'research/assets'/filename) as archive:
            for member in archive.infolist():
                if not re.fullmatch('[0-9a-f]{64}',member.filename):raise ValueError('Invalid archive member')
                target=cache/member.filename
                if target.exists():continue
                with archive.open(member) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst,8*1024*1024)
                if sha(target)!=member.filename:raise ValueError('Corrupt asset: '+member.filename)
        print('Verified '+filename,flush=True)
    for relative,key in index['files'].items():
        target=Path(rebase(str(REPO/relative))).resolve()
        if not target.is_relative_to(REPO.resolve()):raise ValueError('Unsafe destination')
        if target.exists():
            if sha(target)!=key:raise ValueError('Existing asset differs: '+relative)
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        try:os.link(cache/key,target)
        except OSError:shutil.copy2(cache/key,target)
    print(f"Restored {len(index['files'])} files from {len(index['blobs'])} unique lossless assets.",flush=True)

def sheets(sample=0):
    from PIL import Image
    records=json.loads((REPO/'research/contact_sheets.json').read_text(encoding='utf8'))
    if sample>0 and sample<len(records):records=[records[i*len(records)//sample] for i in range(sample)]
    for record in records:
        path=Path(rebase(str(REPO/record['path'])))
        if path.exists() and sha(path)==record['sha256']:continue
        im=Image.new('RGB',tuple(record['size']),'black');w,h=im.width//4,im.height//2
        for i,relative in enumerate(record['frames']):
            with Image.open(Path(rebase(str(REPO/relative)))) as frame:im.paste(frame,(i%4*w,i//4*h))
        path.parent.mkdir(parents=True,exist_ok=True);im.save(path)
        if sha(path)!=record['sha256']:raise ValueError('PNG encoder differs from checkpoint; install pinned Pillow: '+record['path'])
    print(f'Regenerated and SHA256-verified {len(records)} model-input contact sheets.',flush=True)

def backup(database,folder=None):
    folder=Path(folder) if folder else REPO/'db/snapshots';folder.mkdir(parents=True,exist_ok=True)
    output=folder/(database+'.sql.gz')
    cmd=['docker','compose','--project-directory',str(REPO/'db'),'-f',str(REPO/'db/compose.yaml'),'exec','-T','db','pg_dump','-U','robotable','-d',database,'--schema=recipe_pilot','--no-owner','--no-privileges']
    table_counts={};table=None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as process,gzip.open(output,'wb',compresslevel=6) as dst:
        for line in process.stdout:
            dst.write(line)
            match=re.match(rb'COPY recipe_pilot\."?([a-z_]+)"? \(',line)
            if match:table=match.group(1).decode();table_counts[table]=0
            elif table and line==b'\\.\n':table=None
            elif table:table_counts[table]+=1
        error=process.stderr.read();status=process.wait()
        if status:raise RuntimeError(error.decode('utf8',errors='replace'))
    if len(table_counts) not in (29,30):raise ValueError('Unexpected dump table count')
    data=dict(database=database,snapshot_file=output.name,sha256=sha(output),tables=table_counts,original_workspace=str(ROOT),original_repository=str(REPO),human_ground_truth=False)
    (folder/'checkpoint.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(snapshot=str(output),bytes=output.stat().st_size,tables=data['tables']),ensure_ascii=False),flush=True)

def restore(database,checkpoint_path=None,verify_assets=True):
    if not re.fullmatch('[a-z][a-z0-9_]{0,62}',database):raise ValueError('Invalid database name')
    checkpoint_path=Path(checkpoint_path) if checkpoint_path else REPO/'db/snapshots/checkpoint.json'
    checkpoint=json.loads(checkpoint_path.read_text(encoding='utf8'))
    filename=checkpoint.get('snapshot_file','robotable_research.sql.gz')
    if Path(filename).name!=filename:raise ValueError('Snapshot filename must be local to its checkpoint')
    dump=checkpoint_path.parent/filename
    if sha(dump)!=checkpoint['sha256']:raise ValueError('Snapshot hash mismatch; run git lfs pull')
    existing=sql('postgres',"SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname='"+database+"');")
    if existing=='t':raise ValueError('Database already exists; use check-db or choose a new --database. Existing data is never overwritten.')
    sql('postgres','CREATE DATABASE "'+database+'" OWNER robotable ENCODING \'UTF8\';')
    original_uri=lambda value: PureWindowsPath(value).as_uri() if re.match(r'^[A-Za-z]:',value) else Path(value).as_uri()
    replacements=[(original_uri(checkpoint['original_repository']),REPO.as_uri()),(original_uri(checkpoint['original_workspace']),REPO.as_uri())]
    uri_map=dict(replacements);uri_pattern=re.compile('|'.join(re.escape(old) for old,new in replacements))
    cmd=['docker','compose','--project-directory',str(REPO/'db'),'-f',str(REPO/'db/compose.yaml'),'exec','-T','db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','robotable','-d',database]
    log=REPO/'research/restore.log'
    with log.open('wb') as logs,subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=logs,stderr=logs) as process,gzip.open(dump,'rt',encoding='utf8') as source:
        try:
            for line in source:
                line=uri_pattern.sub(lambda match:uri_map[match.group(0)],line)
                process.stdin.write(line.encode('utf8'))
            process.stdin.close();status=process.wait()
        except Exception:
            process.terminate();process.wait();raise
        if status:raise RuntimeError('Restore failed. Inspect research/restore.log; database retained for diagnosis.')
    check(database,checkpoint_path,verify_assets=verify_assets)

def check(database,checkpoint_path=None,verify_assets=True):
    checkpoint=json.loads((Path(checkpoint_path) if checkpoint_path else REPO/'db/snapshots/checkpoint.json').read_text(encoding='utf8'))
    actual=counts(database)
    if actual!=checkpoint['tables']:raise ValueError('Table counts differ from checkpoint')
    if not verify_assets:
        print(json.dumps(dict(database=database,status='table_counts_verified',tables=actual)),flush=True)
        return
    rows=json.loads(sql(database,"SELECT json_agg(x) FROM (SELECT uri,sha256,NULL::bigint decode_index,NULL::integer output_width_px,NULL::integer output_height_px,NULL::text color_space,NULL::text resize_method FROM recipe_pilot.video UNION ALL SELECT uri,sha256,decode_index,output_width_px,output_height_px,color_space,resize_method FROM recipe_pilot.frame_sample) x;"))
    verified={};external=0;pixel_samples={}
    for r in rows:
        if r['uri'] in verified:continue
        parsed=urlparse(r['uri'])
        if parsed.scheme!='file':external+=1;continue
        value=unquote(parsed.path);value=value.lstrip('/') if os.name=='nt' else value
        path=Path(value)
        if parsed.fragment:
            if not parsed.fragment.startswith('t=') or r['color_space']!='BGR' or 'INTER_LINEAR' not in (r['resize_method'] or ''):raise ValueError('Unsupported timestamp-linked hash domain')
            pixel_samples.setdefault(path,[]).append(r);continue
        path=Path(rebase(str(path)))
        if not path.exists() or sha(path)!=r['sha256']:raise ValueError('Missing or changed DB asset: '+r['uri'])
        verified[r['uri']]=True
    pixel_count=0
    if pixel_samples:
        import cv2
        for path,samples in pixel_samples.items():
            cap=cv2.VideoCapture(str(path));current=-1
            try:
                for record in sorted(samples,key=lambda r:r['decode_index']):
                    while current<record['decode_index']:
                        if not cap.grab():raise ValueError('Incomplete historical scan decode')
                        current+=1
                    ok,pixels=cap.retrieve()
                    if not ok:raise ValueError('Historical scan frame unavailable')
                    pixels=cv2.resize(pixels,(record['output_width_px'],record['output_height_px']),interpolation=cv2.INTER_LINEAR)
                    if hashlib.sha256(pixels.tobytes()).hexdigest()!=record['sha256']:raise ValueError('Historical BGR pixel hash differs: '+record['uri'])
                    pixel_count+=1
            finally:cap.release()
    report=dict(database=database,tables=actual,verified_unique_local_assets=len(verified),verified_historical_bgr_samples=pixel_count,external_uris=external,status='verified')
    (REPO/'research/database_restore_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['restore-assets','restore-sheets','backup-db','restore-db','check-db']);p.add_argument('--database',default='robotable_research');p.add_argument('--checkpoint',type=Path,help='Explicit checkpoint.json for an archived snapshot');p.add_argument('--sample',type=int,default=0,help='Evenly distributed contact-sheet verification sample; 0 regenerates all');a=p.parse_args()
    {'restore-assets':assets,'restore-sheets':lambda:sheets(a.sample),'backup-db':lambda:backup(a.database),'restore-db':lambda:restore(a.database,a.checkpoint),'check-db':lambda:check(a.database,a.checkpoint)}[a.action]()
