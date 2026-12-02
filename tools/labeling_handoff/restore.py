"""Restore a private working copy beside this repo. No model calls or automatic jobs."""
import argparse,hashlib,json,os,shutil,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=Path,default=REPO.parent);ap.add_argument('--verify-only',action='store_true');args=ap.parse_args()
 workspace=args.workspace.resolve();mapping=json.loads((HERE/'media-map.json').read_text(encoding='utf-8'));old=mapping['original_workspace']
 if args.verify_only:
  bad=[]
  for item in mapping['items']:
   p=REPO/item['repository_media']
   if not p.is_file() or p.stat().st_size!=item['bytes'] or digest(p)!=item['sha256']:bad.append(item['repository_media'])
  if bad:raise SystemExit('Missing or wrong media (run targeted git lfs pull): '+str(bad[:5]))
  print('Verified',len(mapping['items']),'media OIDs; no jobs started.');return
 archive=HERE/'state';paths=json.loads((HERE/'snapshot-files.json').read_text(encoding='utf-8'))['files']
 for item in paths:
  if digest(archive/item['path'])!=item['sha256']:raise SystemExit('Archive hash mismatch: '+item['path'])
 def rebase(text):
  return text.replace(old,str(workspace)).replace(old.replace('\\','/'),workspace.as_posix())
 def convert(obj):
  if isinstance(obj,str):return rebase(obj)
  if isinstance(obj,list):return [convert(x) for x in obj]
  if isinstance(obj,dict):return {k:convert(v) for k,v in obj.items()}
  return obj
 planned={}
 for item in paths:
  rel=Path(item['path']);source=archive/rel;target=workspace/rel;content=source.read_bytes()
  if rel.suffix in ('.py','.mjs','.ps1'):
   text=rebase(content.decode('utf-8-sig'));agy=shutil.which('agy')
   if agy:text=text.replace('C:/Users/SSAFY/AppData/Local/agy/bin/agy.exe',agy.replace('\\','/'))
   if REPO.name!='S15P31E109':text=text.replace("ROOT / 'S15P31E109/", "ROOT / '"+REPO.name+'/').replace("ROOT/'S15P31E109'", "ROOT/'"+REPO.name+"'")
   content=text.encode('utf-8')
  elif rel.suffix=='.json' and not rel.name.endswith(('.raw.json','.agy.json','.input.json')):
   try:content=json.dumps(convert(json.loads(content.decode('utf-8-sig'))),ensure_ascii=False,indent=2).encode('utf-8')
   except ValueError:pass
  elif rel.name=='ready.jsonl':
   content=('\n'.join(json.dumps(convert(json.loads(line)),ensure_ascii=False) for line in content.decode('utf-8-sig').splitlines() if line.strip())+'\n').encode('utf-8')
  if target.exists() and target.read_bytes()!=content:raise SystemExit('Refusing to overwrite existing workspace state: '+str(target)+'; use a fresh --workspace')
  planned[target]=content
 # Prevent old session IDs and process locks from being treated as live on a new PC.
 for target,content in planned.items():
  target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():target.write_bytes(content)
 for item in mapping['items']:
  source=REPO/item['repository_media']
  if source.stat().st_size!=item['bytes']:raise SystemExit('LFS media missing: '+str(source))
  oldpaths=[item['media']]
  # Recreate all hardlink aliases referenced by any archived runtime JSON.
  oldpaths+=json.loads((HERE/'media-aliases.json').read_text(encoding='utf-8')).get(item['sha256'],[])
  for previous in set(oldpaths):
   target=Path(rebase(previous));target.parent.mkdir(parents=True,exist_ok=True)
   if target.exists():
    if target.stat().st_size!=source.stat().st_size:raise SystemExit('Existing media conflict: '+str(target))
    continue
   try:os.link(source,target)
   except OSError:shutil.copy2(source,target)
 for lane in ['','screened-v2','video-screening-v4','video-processing-v3','agy-labeling-v3','coordination-dispatch-v4','pipeline-health-v4']:
  stopped=workspace/'review-output/gemini-annotation-20261021'/lane/'STOP';stopped.parent.mkdir(parents=True,exist_ok=True);stopped.touch(exist_ok=True)
 # STOP deliberately remains: inspect statuses and clear only the lane being resumed.
 print('Restored private runtime at',workspace)
 print('Historical byte-exact archive remains in tools/labeling_handoff/state. No model calls made.')
 print('Old interactive/managed session UUIDs are NOT portable. Reconnect agy and reset dispatcher only after checking receipts.')
 print('Install dependencies and confirm paths before removing the intended lane STOP file; see handoff document.')
if __name__=='__main__':main()
