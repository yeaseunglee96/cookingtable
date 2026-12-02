from pathlib import Path,PurePosixPath
import hashlib,json,subprocess,tarfile
repo=Path(__file__).resolve().parents[4];root=repo/'apps/cooking_app';dest=root/'dist-native/qa-paper-snapshot-v2';commit='a6c5cb04b1eb4409c0df6c8c6377430dfd8dc76a'
if dest.exists():raise SystemExit('existing snapshot')
proc=subprocess.Popen(['git','archive','--format=tar',commit,'apps/cooking_app'],cwd=repo,stdout=subprocess.PIPE);files=[];assets=[]
with tarfile.open(fileobj=proc.stdout,mode='r|') as a:
 for entry in a:
  if not entry.isfile():continue
  rel=PurePosixPath(entry.name).relative_to('apps/cooking_app')
  if any(x in {'.git','node_modules','android','.expo','dist-native','.env'} or x.startswith('.env.') or x.endswith(('.keystore','.jks','.p12','.pem','.key')) for x in rel.parts):continue
  data=a.extractfile(entry).read();lfs=False
  if rel.parts[0]=='assets' and data.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
   f=dict(x.split(' ',1) for x in data.decode().strip().splitlines()[1:]);digest=f['oid'].removeprefix('sha256:');size=int(f['size']);data=(root/Path(*rel.parts)).read_bytes()
   if len(data)!=size or hashlib.sha256(data).hexdigest()!=digest:raise SystemExit('LFS mismatch '+str(rel))
   assets.append(str(rel));lfs=True
  out=dest/Path(*rel.parts);out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);files.append({'path':str(rel),'sha256':hashlib.sha256(data).hexdigest(),'lfs':lfs})
proc.stdout.read();assert proc.wait()==0
for rel in ['src/app/_layout.tsx','src/app/(tabs)/me.tsx','src/app/(tabs)/settings.tsx','src/app/card.tsx','src/app/login.tsx','src/app/myvoice.tsx','src/app/usage-consent.tsx','src/components/PaperTestGate.tsx','src/components/UsageConsent.tsx','src/lib/delivery.ts','src/lib/paperTestPolicy.ts']:
 data=(root/rel).read_bytes();out=dest/rel;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);files=[x for x in files if x['path']!=rel];files.append({'path':rel,'sha256':hashlib.sha256(data).hexdigest(),'overlay':True})
Path(__file__).with_name('source-manifest.json').write_text(json.dumps({'commit':commit,'files':files,'lfs':assets,'private_files_included':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('files',len(files),'lfs',len(assets),'overlays',sum(1 for x in files if x.get('overlay')))
