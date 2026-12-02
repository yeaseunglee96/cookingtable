import hashlib,json,subprocess,tarfile
from pathlib import Path,PurePosixPath
root=Path(__file__).resolve().parents[4]
report=json.loads(Path(__file__).with_name('source-manifest.json').read_text(encoding='utf-8'))
items={i['path']:i for i in report['files']}
proc=subprocess.Popen(['git','archive','--format=tar',report['commit'],'apps/cooking_app'],cwd=root,stdout=subprocess.PIPE)
count=0; failures=[]
with tarfile.open(fileobj=proc.stdout,mode='r|') as archive:
 for entry in archive:
  if not entry.isfile(): continue
  rel=PurePosixPath(entry.name).relative_to('apps/cooking_app').as_posix(); raw=archive.extractfile(entry).read()
  if rel not in items: failures.append(rel+':missing');continue
  expected=items[rel]
  if expected['lfs']:
   fields=dict(x.split(' ',1) for x in raw.decode('ascii').strip().splitlines()[1:]); digest=fields['oid'].removeprefix('sha256:'); size=int(fields['size'])
  else: digest=hashlib.sha256(raw).hexdigest();size=len(raw)
  if digest!=expected['sha256'] or size!=expected['size']: failures.append(rel+':mismatch')
  count+=1
proc.stdout.read();code=proc.wait()
result={'source_commit':report['commit'],'compared_files':count,'manifest_files':len(items),'git_archive_exit':code,'mismatches':failures}
Path(__file__).with_name('source-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False));raise SystemExit(bool(code or failures or count!=len(items)))
