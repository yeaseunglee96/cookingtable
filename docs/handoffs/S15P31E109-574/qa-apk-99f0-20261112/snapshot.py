"""고정 커밋의 앱 파일을 별도 입력으로 복사하고 LFS 원본을 검증한다."""
import hashlib,json,subprocess,tarfile
from pathlib import Path,PurePosixPath
repo=Path(__file__).resolve().parents[4]
commit='99f0d1463582a9a45a7cc135b2b8d3a48e97e196'
root=repo/'apps/cooking_app'
dest=root/'dist-native/apk-20261112/source/.candidate-99f0-v2'
if dest.exists(): raise SystemExit('기존 후보 입력을 덮어쓰지 않습니다')
proc=subprocess.Popen(['git','archive','--format=tar',commit,'apps/cooking_app'],cwd=repo,stdout=subprocess.PIPE)
manifest=[];assets=[];excluded=[]
with tarfile.open(fileobj=proc.stdout,mode='r|') as archive:
 for entry in archive:
  if not entry.isfile(): continue
  name=PurePosixPath(entry.name);rel=name.relative_to('apps/cooking_app')
  if any(x in {'.git','node_modules','android','.expo','dist-native','.env'} or x.startswith('.env.') or x.endswith(('.keystore','.jks','.p12','.pem','.key')) for x in rel.parts):
   excluded.append(rel.as_posix());continue
  data=archive.extractfile(entry).read();lfs=None
  if rel.parts[0]=='assets' and data.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
   fields=dict(x.split(' ',1) for x in data.decode('ascii').strip().splitlines()[1:]);oid=fields['oid'].removeprefix('sha256:');size=int(fields['size']);local=root/Path(*rel.parts)
   if not local.is_file():raise SystemExit('LFS 원본 없음: '+str(rel))
   data=local.read_bytes();actual=hashlib.sha256(data).hexdigest()
   if len(data)!=size or actual!=oid:raise SystemExit('LFS 원본 불일치: '+str(rel))
   lfs={'oid':oid,'size':size};assets.append({'path':rel.as_posix(),**lfs})
  output=dest/Path(*rel.parts);output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(data)
  manifest.append({'path':rel.as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'size':len(data),'lfs':lfs is not None})
proc.stdout.read()
if proc.wait()!=0:raise SystemExit('커밋 보관본 읽기 실패')
for x in manifest:
 if hashlib.sha256((dest/Path(*PurePosixPath(x['path']).parts)).read_bytes()).hexdigest()!=x['sha256']:raise SystemExit('복사 후 불일치: '+x['path'])
report={'commit':commit,'files':manifest,'lfs':assets,'excluded':excluded,'private_files_included':False}
Path(__file__).with_name('source-manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('고정 커밋',commit,'파일',len(manifest),'LFS',len(assets),'제외',len(excluded))
