"""Fixed train-only actual-frame export, native PTS calibration, no label edits."""
import argparse,hashlib,json,re,subprocess,time,traceback
from pathlib import Path
from fractions import Fraction
from datetime import datetime,timezone
import numpy as np
from PIL import Image,ImageDraw,ImageFont
H=Path(__file__).resolve().parent;R=H.parents[2]
FF=Path('C:/Users/SSAFY/miniforge3/envs/generative_ai/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
FONT=R/'docs/visualizations/20261021_tcn_kts/fonts/Pretendard-Regular.ttf'
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def dump(p,x):
 for i in range(40):
  try:
   p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p);return
  except PermissionError:
   if i==39:raise
   time.sleep(min(.025*(i+1),.5))
def parse(log):
 tb=re.search(r'config in time_base:\s*(\d+/\d+)',log);assert tb,'Missing observed filter timebase'
 pts=[int(x) for x in re.findall(r'\bn:\s*\d+\s+pts:\s*(-?\d+)\s+pts_time:',log)];assert pts,'Missing observed frame PTS'
 return Fraction(tb.group(1)),pts
def calibrate(media,out,id):
 cmd=[str(FF),'-hide_banner','-nostdin','-threads','2','-copyts','-i',str(media),'-an','-vf','showinfo','-frames:v','1','-vsync','0','-f','null','-'];t=time.perf_counter();p=subprocess.run(cmd,capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW);log=p.stderr.decode('utf-8',errors='replace');(out/(id+'.calibration.log')).write_text(log,'utf-8');assert p.returncode==0,log[-1000:];tb,pts=parse(log)
 return {'time_base':str(tb),'first_native_pts':pts[0],'first_native_s':float(pts[0]*tb),'observed_filter_frames':len(pts),'exported_frames':0,'command':cmd,'wall_s':time.perf_counter()-t}
def extract_case(case,number,calibration,meta,out):
 folder=out/f'case{number:02d}';folder.mkdir();start=case['at_clip_s']-4;assert start>=0
 vf=f"setpts=PTS-{calibration['first_native_pts']},select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2,format=rgb24,showinfo"
 cmd=[str(FF),'-hide_banner','-nostdin','-threads','2','-copyts','-ss',str(start),'-i',case['usable_media_path'],'-an','-vf',vf,'-frames:v','9','-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1'];t=time.perf_counter();p=subprocess.run(cmd,capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW);elapsed=time.perf_counter()-t;log=p.stderr.decode('utf-8',errors='replace');(folder/'decode.log').write_text(log,'utf-8');assert p.returncode==0,log[-1000:]
 assert len(p.stdout)==9*320*180*3;frames=np.frombuffer(p.stdout,np.uint8).reshape(9,180,320,3);tb,pts=parse(log);assert tb==Fraction(calibration['time_base']) and len(pts)>=9;native_logged_count=len(pts);pts=pts[:9];times=np.array([float(x*tb) for x in pts]);assert (np.diff(times)>0).all() and len(set(np.floor(times+1e-7)))==9
 assert start-.05<=times[0]<=start+.25 and times[-1]<=case['at_clip_s']+4.25;center=int(np.argmin(abs(times-case['at_clip_s'])));assert abs(times[center]-case['at_clip_s'])<=.25
 rec=[];font=ImageFont.truetype(str(FONT),16);titlefont=ImageFont.truetype(str(FONT),19);canvas=Image.new('RGB',(960,786),'white');draw=ImageDraw.Draw(canvas)
 draw.text((12,8),f"사례 {number:02d} | clip {case['clip_sha256'][:16]} | 원본 {case['original_sha256'][:16]}",font=titlefont,fill='#332b3b')
 draw.text((12,35),f"후보 클립 {case['at_clip_s']:.3f}초 → 원본 {case['at_original_s']:.3f}초 · AI참조/사람검수아님",font=font,fill='#5b456d')
 for j,rgb in enumerate(frames):
  image=Image.fromarray(rgb);target=folder/f'frame{j:02d}.png';image.save(target);x=(j%3)*320;y=72+(j//3)*238;canvas.paste(image,(x,y))
  for line_number,line in enumerate([f"clip 실제 {times[j]:.6f}s",f"원본(mapped) {times[j]+meta['original_time_offset_s']:.6f}s"]):
   assert draw.textbbox((0,0),line,font=font)[2]<=310
   draw.text((x+6,y+183+22*line_number),line,font=font,fill='#46334f')
  if j==center:draw.rectangle((x+2,y+2,x+317,y+177),outline='#773dac',width=4)
  rec.append({'slot':j,'normalized_pts':pts[j],'time_base':str(tb),'actual_clip_s':times[j],'source_native_pts':pts[j]+calibration['first_native_pts'],'mapped_original_s':times[j]+meta['original_time_offset_s'],'source_rgb_sha256':hashlib.sha256(rgb.tobytes()).hexdigest(),'PNG_path':target.relative_to(R).as_posix(),'PNG_sha256':sha(target)})
 contact=folder/'contact.png';canvas.save(contact)
 result={**case,'case_id':f'case{number:02d}','video_oid':'sha256:'+case['clip_sha256'],'original_video_oid':'sha256:'+case['original_sha256'],'original_time_offset_s':meta['original_time_offset_s'],'original_keep':meta['original_keep'],'original_crop_xywh':meta['crop_xywh'],'coordinate_scope':'Native clip PTS calibrated from first decoded frame; source-original coordinate is manifest offset + normalized clip PTS, not an independent decode of full original; crop already applied, display letterbox only','requested_clip_window_s':[start,case['at_clip_s']+4],'actual_clip_window_s':times[[0,-1]].tolist(),'center_slot':center,'frames':rec,'contact_path':contact.relative_to(R).as_posix(),'contact_sha256':sha(contact),'decode_command':cmd,'decode_s':elapsed,'extra_logged_filter_frames':native_logged_count-9,'human_reviewed':False,'agent_visual_reviewed':False}
 dump(folder/'receipt.json',result);return result
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--run',default='native_extension_visual_cases_v1');ap.add_argument('--code-commit');a=ap.parse_args();source=H/'runs/native_extension_accounting_v1/train_case_shortlist.json';cases=read(source);assert len(cases)==12 and sum(x['category']=='added_matched_ai_reference' for x in cases)==6
 if a.freeze_only:
  p=H/'native_extension_visual_cases_freeze.json';assert not p.exists();dump(p,{'at':now(),'jira':'S15P31E109-200','purpose':'Fixed12 train-only visual cases of selected union; no new model/policy selection; successes/ambiguous/counterexamples/failures preserved','selection':'Existing accounting shortlist,stable clip/time order,maxone original per category,6AI-matched+6AI-unmatched; not a blinded or population study','shortlist_sha256':sha(source),'source_sha256':sha(Path(__file__)),'ffmpeg_sha256':sha(FF),'font_sha256':sha(FONT),'frames':'9 percase,nominalcandidate±4s1Hz;108 exported realRGB frames,plusfirst-frame calibration/filter lookahead;modelvisits0','PTS':'copyts native firstPTS calibration; subtract integer firstPTS in same observed timebase; record intPTS/timebase/rawRGB+PNG SHA;assertseek/bucket/center bounds;no synthetic images','reference':'https://ffmpeg.org/ffmpeg.html copyts/ss documentation; rawvideo/vsync0 and observed filterPTS checked, no blanket guarantee from flag alone','budget':'12 fixed cases,30s perlocal subprocess,CPUdecoderthreads2;STOP between cases;stop on timestamp/media mismatch,do not replace failed cases','review':'Exports start agent_visual_reviewed:false,subsequent actual agent observations separate addendum; human JSON flags/labels never changed','paid_calls':0,'historical4_accessed':False});print('VISUAL_CASES_FROZEN_NO_DECODE');return
 assert a.code_commit;protocol=read(H/'native_extension_visual_cases_freeze.json');assert sha(Path(__file__))==protocol['source_sha256'] and sha(source)==protocol['shortlist_sha256'] and sha(FF)==protocol['ffmpeg_sha256']
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':now(),'source_commit':a.code_commit,'source_blob_matches':True});alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};cal={};results=[]
 try:
  for k,case in enumerate(cases,1):
   if (H/'STOP').exists():raise InterruptedError('STOPbetweenfixedcases')
   id=case['clip_sha256'];meta=alloc[id];assert meta['allocation']=='train' and meta['original_sha256']==case['original_sha256'];assert sha(R/meta['project_path'])==meta['project_sha256'];project=read(R/meta['project_path']);assert all(s['reviewed'] is False for s in project['segments'])
   if id not in cal:
    assert sha(Path(case['usable_media_path']))==id;cal[id]=calibrate(Path(case['usable_media_path']),out,id);dump(out/'calibrations.json',cal)
   result=extract_case(case,k,cal[id],meta,out);results.append(result);dump(out/'cases.json',results);dump(out/'progress.json',{'at':now(),'completed':k,'total':12,'exported_frames':9*k,'latest_case':result['case_id']})
   dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now(),'role':'model_research','phase':'native_extension_train_visual_export','state':'EXPORTING_CASES','run_id':a.run,'current_action':f'train-only 실제프레임 사례 {k}/12개 추출·PTS/해시 확인','progress':{'completed':k,'total':12,'unit':'고정 사례'},'latest_result':{'exported_frames':9*k,'human_reviewed':False,'agent_visual_reviewed':False},'evidence_paths':[f'runs/{a.run}/protocol.json',f'runs/{a.run}/cases.json'],'next_action':'108장 실제화면을 관찰한 후 별도 agent관찰기록·반례/한계 보존','limitations':['검증19·과거4 시각선택에안씀','AI참조매칭은사람정답아님','사람체크박스변경0']})
   print('CASE_EXPORTED',k,12,flush=True)
  boards=[]
  for j in range(0,12,2):
   b=Image.new('RGB',(1920,786),'white')
   for side,c in enumerate(results[j:j+2]):
    with Image.open(R/c['contact_path']) as im:b.paste(im,(side*960,0))
   target=out/f'board{j//2+1:02d}.png';b.save(target);boards.append({'path':target.relative_to(R).as_posix(),'sha256':sha(target),'cases':[c['case_id'] for c in results[j:j+2]]})
  dump(out/'boards.json',boards);dump(out/'completion.json',{'at':now(),'status':'COMPLETE','cases':12,'exported_frames':108,'unique_clips':len(cal),'agent_visual_reviewed':False,'human_flags_changed':False,'model_or_policy_change':False,'paid_calls':0,'historical4_accessed':False})
 except BaseException:
  dump(out/'failure.json',{'at':now(),'completed_cases':len(results),'traceback':traceback.format_exc(),'replacement_cases':0});raise
if __name__=='__main__':main()
