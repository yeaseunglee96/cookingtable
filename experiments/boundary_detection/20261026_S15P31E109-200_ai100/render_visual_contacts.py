"""Presentation-only v2 from immutable raw PNG; no re-decode or policy change."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from PIL import Image,ImageDraw,ImageFont
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 parent=H/'runs/linear_union_visual_cases_v1';assert read(parent/'completion.json')['status']=='COMPLETE';out=H/'runs/linear_union_visual_layout_v2';out.mkdir(exist_ok=False)
 font=ImageFont.truetype(str(R/'docs/visualizations/20261021_tcn_kts/fonts/Pretendard-Regular.ttf'),16);header=ImageFont.truetype(str(R/'docs/visualizations/20261021_tcn_kts/fonts/Pretendard-Regular.ttf'),19);contacts=[];checks=0
 for case in read(parent/'cases.json'):
  im=Image.new('RGB',(960,786),'white');d=ImageDraw.Draw(im);lines=[f"{case['case_id']} | clip {case['clip_sha256'][:16]} | 원본 {case['original_sha256'][:16]}",f"후보 clip {case['at_clip_s']:.3f}초 → 원본 {case['at_original_s']:.3f}초 · 실제9장 · AI참조/사람검수아님"]
  for j,line in enumerate(lines):assert d.textbbox((0,0),line,font=header if j==0 else font)[2]<936;d.text((12,8+27*j),line,font=header if j==0 else font,fill='#493255')
  for j,frame in enumerate(case['frames']):
   p=R/frame['PNG_path'];assert sha(p)==frame['PNG_sha256'];x=j%3*320;y=72+j//3*238
   with Image.open(p) as raw:assert hashlib.sha256(raw.convert('RGB').tobytes()).hexdigest()==frame['source_rgb_sha256'];im.paste(raw,(x,y))
   for k,line in enumerate([f"clip 실제 {frame['actual_clip_s']:.6f}s",f"원본(mapped) {frame['mapped_original_s']:.6f}s"]):assert d.textbbox((0,0),line,font=font)[2]<=310;d.text((x+6,y+183+k*22),line,font=font,fill='#44324e');checks+=1
   if j==case['center_slot']:d.rectangle((x+2,y+2,x+317,y+177),outline='#773dac',width=4)
  target=out/(case['case_id']+'.png');im.save(target);contacts.append({'case_id':case['case_id'],'path':target.relative_to(R).as_posix(),'sha256':sha(target),'source_contact_v1_path':case['contact_path'],'source_contact_v1_sha256':case['contact_sha256']})
 boards=[]
 for j in range(0,12,2):
  board=Image.new('RGB',(1920,786),'white')
  for side,item in enumerate(contacts[j:j+2]):
   with Image.open(R/item['path']) as image:board.paste(image,(side*960,0))
  p=out/f'board{j//2+1:02d}.png';board.save(p);boards.append({'path':p.relative_to(R).as_posix(),'sha256':sha(p),'cases':[x['case_id'] for x in contacts[j:j+2]]})
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'scope':'Presentation-only revision: split original long coordinate text into two lines to remove overlap; raw108 RGB/PNG/PTS and original export/contact receipts unchanged; no re-decode/model/label edits.','contacts':contacts,'boards':boards,'text_width_checks':checks,'agent_visual_reviewed':False,'human_flags_changed':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print('VISUAL_LAYOUT_V2_PASS',checks)
if __name__=='__main__':main()
