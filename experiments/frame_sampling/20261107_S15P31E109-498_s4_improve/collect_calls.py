"""개별 원시 호출을 손실 없이 JSONL로 묶거나 복원한다. 네트워크·모델 호출 없음."""
import argparse,json,hashlib
from pathlib import Path
HERE=Path(__file__).parent

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--restore',action='store_true');a=ap.parse_args();run=HERE/'runs'/a.run;root=run/'pod/out';bundle=run/'calls.jsonl'
 if a.restore:
  count=0
  for line in bundle.read_text().splitlines():
   d=json.loads(line);rel=Path(d['path']);assert not rel.is_absolute() and '..' not in rel.parts and rel.parts[0] in ['s3_raw','s4_calls'];b=json.dumps(d['record'],ensure_ascii=False,indent=1).encode();assert hashlib.sha256(b).hexdigest()==d['sha256'];p=root/rel
   if p.exists() and p.read_bytes()!=b:raise ValueError('Existing differing record preserved: '+str(rel))
   p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);count+=1
 else:
  files=sorted((root/'s3_raw').glob('*.json'))+sorted((root/'s4_calls').glob('*/*/*.json'));lines=[]
  if not files:raise ValueError('No raw calls; existing bundle preserved')
  for p in files:
   b=p.read_bytes();record=json.loads(b);assert json.dumps(record,ensure_ascii=False,indent=1).encode()==b
   lines.append(json.dumps({'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(b).hexdigest(),'record':record},ensure_ascii=False,separators=(',',':')))
  bundle.write_text('\n'.join(lines)+'\n');count=len(lines)
 print(json.dumps({'run':a.run,'records':count,'restored':a.restore}))
if __name__=='__main__':main()
