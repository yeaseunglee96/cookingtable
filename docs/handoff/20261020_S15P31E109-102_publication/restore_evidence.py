"""Restore immutable evidence without overwriting a different existing file."""
from pathlib import Path
import argparse,hashlib,json,shutil,zipfile
HERE=Path(__file__).resolve().parent
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=HERE.parents[2]);p.add_argument('--verify-only',action='store_true');p.add_argument('--select',action='append',default=[]);p.add_argument('--include-references',action='store_true')
 a=p.parse_args();root=a.root.resolve();manifest=json.loads((HERE/'evidence_manifest.json').read_text(encoding='utf-8'))
 archive=HERE.parents[2]/manifest['archive']
 if not zipfile.is_zipfile(archive):raise RuntimeError('Fetch the LFS archive first: git lfs pull --include='+manifest['archive'])
 if digest(archive)!=manifest['archive_sha256']:raise RuntimeError('Archive SHA256 mismatch')
 selected={name:m for name,m in manifest['files'].items() if not a.select or any(name.startswith(prefix.replace('\\','/')) for prefix in a.select)}
 if not selected:raise RuntimeError('No selected evidence paths')
 verified=set();restored=existing=0
 with zipfile.ZipFile(archive) as z:
  for name,m in selected.items():
   path=(root/name).resolve()
   if not path.is_relative_to(root) or '..' in Path(name).parts:raise RuntimeError('Unsafe evidence path')
   if m['sha256'] not in verified:
    h=hashlib.sha256();size=0
    with z.open('objects/'+m['sha256']) as f:
     for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block);size+=len(block)
    if h.hexdigest()!=m['sha256'] or size!=m['bytes']:raise RuntimeError('Object mismatch: '+name)
    verified.add(m['sha256'])
  if not a.verify_only:
   for name,m in selected.items():
    if m.get('external_frozen_reference') and root==HERE.parents[2].resolve() and not a.include_references:continue
    path=(root/name).resolve()
    if path.exists():
     if digest(path)!=m['sha256']:raise RuntimeError('Existing different file preserved: '+str(path))
     existing+=1;continue
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as out,z.open('objects/'+m['sha256']) as source:shutil.copyfileobj(source,out)
    if digest(path)!=m['sha256']:raise RuntimeError('Restored file mismatch: '+str(path))
    restored+=1
 print(json.dumps(dict(status='passed',verified_unique_objects=len(verified),selected_paths=len(selected),restored=restored,already_identical=existing,verify_only=a.verify_only)))
if __name__=='__main__':main()
