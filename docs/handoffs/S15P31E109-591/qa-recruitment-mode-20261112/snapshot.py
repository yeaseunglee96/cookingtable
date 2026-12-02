"""고정된 앱 작업 파일을 별도 QA 입력으로 복사하고 해시를 기록한다."""
import hashlib, json, subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[4]
app=repo/'apps/cooking_app'
dest=app/'dist-native/apk-20261112/source/.qa-recruitment-mode-final2'
if dest.exists(): raise SystemExit('기존 QA 입력이 있어 덮어쓰지 않습니다')
paths=subprocess.check_output(['git','ls-files','-z','--','apps/cooking_app'],cwd=repo).split(b'\0');paths.append(b'apps/cooking_app/src/lib/recruitmentMode.ts');paths.append(b'apps/cooking_app/tests/recruitmentMode.test.ts');paths=list(dict.fromkeys(paths))
manifest=[]
for raw in paths:
 if not raw:continue
 p=Path(raw.decode('utf-8'));rel=p.relative_to('apps/cooking_app')
 if any(x in {'.git','node_modules','.expo','android','dist-native'} or x=='.env' or x.startswith('.env.') or x.endswith(('.keystore','.jks','.p12','.pem','.key')) for x in rel.parts):continue
 source=repo/p
 if not source.is_file():raise SystemExit('추적 파일이 없습니다: '+str(p))
 data=source.read_bytes()
 if rel.parts[0]=='assets' and data.replace(b'\r\n',b'\n').startswith(b'version https://git-lfs.github.com/spec/v1\n'):raise SystemExit('LFS 원본이 없습니다: '+str(p))
 out=dest/rel;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
 manifest.append({'path':rel.as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)})
for item in manifest:
 data=(app/item['path']).read_bytes()
 if hashlib.sha256(data).hexdigest()!=item['sha256']:raise SystemExit('복사 중 원본이 바뀌었습니다: '+item['path'])
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,encoding='utf-8').strip()
status=subprocess.check_output(['git','status','--short','--','apps/cooking_app'],cwd=repo,encoding='utf-8')
Path(__file__).with_name('snapshot-hashes-final2.json').write_text(json.dumps({'head':head,'working_status':status,'files':manifest},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('snapshot',head,'files',len(manifest),'path',dest)
