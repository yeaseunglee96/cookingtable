"""원시 호출을 다시 조립하고 기존 경계가 하나도 달라지지 않았는지 확인한다."""
import argparse,json,hashlib
from pathlib import Path
from core import chunks,stitch,save
HERE=Path(__file__).parent

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='v6');a=ap.parse_args();out=HERE/'runs'/a.run/'pod/out';data=json.loads((HERE/'dev_inputs.json').read_text())['clips'];backup=HERE/'runs'/a.run/'recipes_before_continuation_fix.jsonl'
 if backup.exists():raise ValueError('Existing before artifact preserved')
 before=[];checked=[]
 for arm in ['base','ep1','ep2']:
  for clip,d in data.items():
   p=out/'recipes'/arm/(clip+'.json');raw=p.read_bytes();old=json.loads(raw);before.append(json.dumps({'path':p.relative_to(out).as_posix(),'sha256':hashlib.sha256(raw).hexdigest(),'record':old},ensure_ascii=False,separators=(',',':')))
   if old.get('failed'):continue
   parts=[(c,json.loads(json.loads((out/'s4_calls'/arm/clip/(str(c['start'])+'.json')).read_text())['raw'])) for c in chunks(d['rows'],d['n'])];new=stitch(parts,d['n'])
   assert [s['start'] for s in new['steps']]==[s['start'] for s in old['steps']]
   assert new['raw_boundary_starts']==old['raw_boundary_starts'] and new['normalization']==old['normalization']
   new.update({k:old[k] for k in ['clip','arm','elapsed_s','fresh_calls','reused_calls']});save(p,new);checked.append({'arm':arm,'clip':clip,'boundary_starts_unchanged':True,'summary_parts':sum(len(x['summary_parts']) for x in new['steps'])})
 backup.write_text('\n'.join(before)+'\n');save(HERE/'continuation_fix_validation.json',{'run':a.run,'recipes_checked':len(checked),'fresh_inference_calls':0,'unchanged_boundary_arrays':True,'details':checked})
 print(json.dumps({'recipes_reassembled':len(checked),'boundaries_unchanged':True,'fresh_inference_calls':0}))
if __name__=='__main__':main()
