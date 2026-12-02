
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Download and audit public fixed-camera cooking candidates, without VLM calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
DATA=ROOT/'research/collections/fixed_camera_cooking'
OUT=ROOT/'research/collections/fixed_camera_collection'
cv2.setNumThreads(2)
CANDIDATES=[
    {'id':'oknkiMge7x4','dish_ko':'베니하나 스타일 닭고기 볶음밥','category':'rice'},
    {'id':'IaxeDEBj2GQ','dish_ko':'볶음밥','category':'rice'},
    {'id':'NcnkOMQtLaA','dish_ko':'제너럴 쏘 닭고기 볶음','category':'chicken'},
    {'id':'exlvwpy-d4E','dish_ko':'오렌지 닭고기 볶음','category':'chicken'},
    {'id':'WknPXEC8JPk','dish_ko':'피망 소고기 볶음','category':'beef'},
    {'id':'zsDQ1FKTFqk','dish_ko':'청경채 볶음','category':'vegetables'},
    {'id':'9qLuNvkY5g0','dish_ko':'매운 마늘 가지 볶음','category':'vegetables'},
    {'id':'SGO4VU0ANlk','dish_ko':'피시소스 허니버터 닭날개','category':'chicken'},
    {'id':'Md5VYT1RQSc','dish_ko':'간장 볶음밥','category':'rice'},
    {'id':'shiKInvT1hg','dish_ko':'닭고기 볶음 세 가지','category':'chicken'},
    {'id':'-MurqmtIuLU','dish_ko':'오렌지 치킨','category':'chicken'},
    {'id':'lIhXES_JIZ0','dish_ko':'오믈렛','category':'eggs'},
    {'id':'H2q_9RW81jQ','dish_ko':'일본식 볶음밥','category':'rice'},
    {'id':'VGccrqiacBA','dish_ko':'히바치 볶음밥','category':'rice'}
]
REVIEWED_INTERVALS={
    'oknkiMge7x4':(0,360,'팬 조리 전체. 363초 이후 카메라가 완성 접시로 이동해 제외.'),
    'IaxeDEBj2GQ':(35,278,'인트로·화각 전환과 마지막 접시 이동 제외. 본 조리 팬 시점 유지.'),
    'NcnkOMQtLaA':(222,426,'재료 준비·튀김 장면 전환 제외. 양파·소스·닭고기 혼합 구간.'),
    'exlvwpy-d4E':(172,299,'준비·튀김·배유 장면 전환 제외. 같은 팬 시점에서 소스와 닭고기 혼합.'),
    'WknPXEC8JPk':(180,309,'원본의 확대 전환 효과 및 튀김·배유 장면 제외. 소스·채소·소고기 혼합.'),
    'zsDQ1FKTFqk':(49,265,'재료 준비에서 팬으로 바뀌는 장면 제외. 팬 조리와 채소 볶기.'),
    '9qLuNvkY5g0':(100,292,'준비·가지 튀김 전후 전환 및 293초 이후 화면 전환 제외. 같은 팬 조리 시점.'),
    'SGO4VU0ANlk':(165,238,'준비·튀김 장면 전환 제외. 버터·마늘·소스·닭날개 혼합 구간.'),
    'Md5VYT1RQSc':(98,344,'소개·재료 준비·344.6초 이후 장면 전환 제외. 고정 시점 웍 조리.'),
    'shiKInvT1hg':(445,590,'여러 조리 시연을 편집한 원본. 중간 설명 화면 이후 한 팬에서 닭고기 볶는 구간만 선택.')
}


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def read(path):return rebase(json.loads(path.read_text(encoding='utf-8')))


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def download(row):
    DATA.mkdir(parents=True,exist_ok=True);(OUT/'logs').mkdir(parents=True,exist_ok=True)
    video=DATA/(row['id']+'.mp4');info=DATA/(row['id']+'.info.json')
    if video.exists() and info.exists():print('REUSE '+row['id'],flush=True);return
    cmd=[sys.executable,'-c',"import sys,runpy;sys.path.insert(0,'.tools');runpy.run_module('yt_dlp',run_name='__main__')",
         '--js-runtimes','node','--no-playlist','--write-info-json','--no-progress',
         '--retries','3','--fragment-retries','3','--socket-timeout','20','--concurrent-fragments','2',
         '--merge-output-format','mp4','--remux-video','mp4',
         '-f','bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b[height<=720]',
         '-o',str(DATA/(row['id']+'.%(ext)s')),'https://www.youtube.com/watch?v='+row['id']]
    start=time.time();print('DOWNLOAD '+row['id'],flush=True)
    attempts=[]
    with (OUT/'logs'/(row['id']+'.log')).open('w',encoding='utf-8') as f:
        done=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=900)
        attempts.append({'format':'avc1 direct preferred','exit_code':done.returncode})
        if done.returncode:
            # Public YouTube HLS delivery is an alternate available media format.
            # Some direct CDN formats intermittently return 403 without being
            # unavailable via the public segmented stream.
            fallback=cmd.copy()
            fallback[fallback.index('-f')+1]='bv*[height<=720][vcodec^=avc1][protocol^=m3u8]+ba[protocol^=m3u8]/bv*[height<=720][vcodec^=avc1][protocol^=m3u8]+ba[ext=m4a]'
            print('RETRY PUBLIC HLS '+row['id'],flush=True)
            f.write('\n--- Retry public HLS media delivery ---\n');f.flush()
            done=subprocess.run(fallback,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=900)
            attempts.append({'format':'public HLS avc1','exit_code':done.returncode})
    save(OUT/'logs'/(row['id']+'.receipt.json'),{'exit_code':done.returncode,'elapsed_s':round(time.time()-start,2),
        'url':'https://www.youtube.com/watch?v='+row['id'],'max_height':720,'attempts':attempts})
    if done.returncode or not video.exists():raise RuntimeError('Download failed '+row['id'])
    print('DOWNLOADED '+row['id']+f' {video.stat().st_size/1e6:.1f}MB',flush=True)


def fetch(count=10,start=0,workers=3):
    failures=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(download,r):r['id'] for r in CANDIDATES[start:start+count]}
        for f in as_completed(futures):
            try:f.result()
            except Exception as e:print(str(e),flush=True);failures.append({'id':futures[f],'error':str(e)})
    save(OUT/f'fetch_{start:02}_errors.json',failures)
    if failures:raise RuntimeError('Download failures: '+str(failures))


def overview(video,path,times,width=384):
    cap=cv2.VideoCapture(str(video));height=round(width*cap.get(cv2.CAP_PROP_FRAME_HEIGHT)/cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    columns=4;canvas=Image.new('RGB',(columns*width,math.ceil(len(times)/columns)*(height+24)),'white')
    draw=ImageDraw.Draw(canvas);font=ImageFont.truetype('C:/Windows/Fonts/consola.ttf',14)
    for i,t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_MSEC,t*1000);ok,f=cap.read()
        if not ok:raise RuntimeError(f'Cannot read {video.name} at {t}')
        x=i%columns*width;y=i//columns*(height+24)
        canvas.paste(Image.fromarray(cv2.cvtColor(cv2.resize(f,(width,height)),cv2.COLOR_BGR2RGB)),(x,y+24))
        draw.text((x+6,y+4),f'{i+1} | {int(t)//60:02}:{t%60:05.2f} ({t:.2f}s)',fill='black',font=font)
    cap.release();path.parent.mkdir(parents=True,exist_ok=True);canvas.save(path,quality=91)


def audit(row):
    video=DATA/(row['id']+'.mp4');info=read(DATA/(row['id']+'.info.json'))
    cap=cv2.VideoCapture(str(video));fps=cap.get(cv2.CAP_PROP_FPS);n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));duration=n/fps;cap.release()
    if not (n>0 and fps>0 and w>0):raise RuntimeError('Invalid media '+row['id'])
    times=sorted(set([0,2,5,10,20,30]+[round(duration*x,3) for x in [.1,.2,.3,.4,.5,.6,.7,.8,.9,.95,.98]]+[duration-1]))
    times=[t for t in times if 0<=t<duration]
    overview(video,OUT/'overview'/(row['id']+'.jpg'),times)
    log=OUT/'logs'/(row['id']+'.decode.log')
    # Decode entire local video, detect strong changes; this does NOT certify no cuts.
    with log.open('w',encoding='utf-8') as f:
        done=subprocess.run(['ffmpeg','-hide_banner','-nostats','-v','info','-i',str(video),
            '-an','-vf',"scale=320:-2,select='gt(scene,0.18)',metadata=print",'-f','null','-'],
            stdout=f,stderr=subprocess.STDOUT,timeout=600)
    if done.returncode:raise RuntimeError('Full decode failed '+row['id'])
    import re
    text=log.read_text(encoding='utf-8');scene=[]
    pending=None
    for line in text.splitlines():
        match=re.search(r'pts_time:([\d.]+)',line)
        if match:pending=float(match.group(1))
        match=re.search(r'lavfi.scene_score=([\d.]+)',line)
        if match and pending is not None:scene.append({'time_s':pending,'score':float(match.group(1))})
    record={**row,'source_url':'https://www.youtube.com/watch?v='+row['id'],
        'title':info.get('title'),'channel':info.get('uploader'),'channel_url':info.get('channel_url'),
        'description':info.get('description'),'duration_s':duration,'fps':fps,'frame_count':n,'width':w,'height':h,
        'path':str(video),'bytes':video.stat().st_size,'sha256':digest(video),
        'overview_times_s':times,'strong_visual_change_threshold':.18,'strong_visual_changes':scene,
        'full_decode_ok':True,'human_visual_review_pending':True}
    save(OUT/'audits'/(row['id']+'.json'),record)
    if scene:overview(video,OUT/'scene_pairs'/(row['id']+'.jpg'),sorted(set(t for s in scene[:24] for t in [max(0,s['time_s']-.3),min(duration-1/fps,s['time_s']+.3)])))
    print(json.dumps({'id':row['id'],'duration_s':round(duration,2),'strong_changes':scene},ensure_ascii=True),flush=True)
    return record


def audit_all():
    rows=[r for r in CANDIDATES if (DATA/(r['id']+'.mp4')).exists()]
    records=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        fs={pool.submit(audit,r):r['id'] for r in rows}
        for f in as_completed(fs):records.append(f.result())
    save(OUT/'candidate_audits.json',sorted(records,key=lambda r:next(i for i,c in enumerate(CANDIDATES) if c['id']==r['id'])))


def clip_one(row,index):
    source=DATA/(row['id']+'.mp4');start,end,note=REVIEWED_INTERVALS[row['id']]
    folder=DATA/'clips';folder.mkdir(exist_ok=True)
    target=folder/(f'FC{index:02}_'+row['id']+'.mp4')
    log=OUT/'logs'/(row['id']+'.clip.log')
    command=['ffmpeg','-hide_banner','-nostdin','-v','warning','-y','-ss',str(start),'-i',str(source),
         '-t',str(end-start),'-map','0:v:0','-map','0:a?',
         '-c:v','libx264','-preset','veryfast','-crf','18','-threads','2','-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','128k','-movflags','+faststart',str(target)]
    reuse=False
    if target.exists():
        probe=cv2.VideoCapture(str(target));probe_fps=probe.get(cv2.CAP_PROP_FPS)
        probe_frames=probe.get(cv2.CAP_PROP_FRAME_COUNT);probe.release()
        reuse=probe_fps>0 and probe_frames>0 and abs(probe_frames/probe_fps-(end-start))<=2/probe_fps
    if not reuse:
        print('CLIP '+row['id']+f' {start}-{end}s',flush=True)
        with log.open('w',encoding='utf-8') as f:
            done=subprocess.run(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=900)
        if done.returncode:raise RuntimeError('Clip failed '+row['id'])
    cap=cv2.VideoCapture(str(target));fps=cap.get(cv2.CAP_PROP_FPS);n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
    duration=n/fps
    if abs(duration-(end-start))>2/fps:raise RuntimeError('Clip duration mismatch')
    done=subprocess.run(['ffmpeg','-hide_banner','-v','error','-xerror','-i',str(target),'-f','null','-'],
                         capture_output=True,timeout=300)
    if done.returncode or done.stderr:raise RuntimeError('Clip strict decode failure '+row['id'])
    times=[round(t,3) for t in np.linspace(0,duration-1,16)]
    preview=OUT/'clips_overview'/(f'FC{index:02}.jpg');overview(target,preview,times)
    audit=read(OUT/'audits'/(row['id']+'.json'))
    return {'collection_id':f'FC{index:02}',**row,'title':audit['title'],'channel':audit['channel'],
        'source_url':audit['source_url'],'source_path':str(source),'source_duration_s':audit['duration_s'],
        'source_bytes':audit['bytes'],'source_sha256':audit['sha256'],
        'clip_path':str(target),'source_start_s':start,'source_end_s':end,
        'clip_duration_s':duration,'clip_bytes':target.stat().st_size,'clip_sha256':digest(target),
        'width':width,'height':height,'fps':fps,'clip_frame_count':n,'clip_strict_decode_ok':True,
        'source_full_decode_ok':audit['full_decode_ok'],'visual_review_note':note,
        'review_scope':'Codex visual inspection of source overview and refined scene samples; fixed main view, not a guarantee of zero same-view edits or zero small shake',
        'source_has_other_views':True,
        'ground_truth_available':False,'vlm_calls':0,
        'clip_preview':str(preview.relative_to(OUT).as_posix()),
        'source_preview':'overview/'+row['id']+'.jpg',
        'strong_visual_changes_in_clip':[s for s in audit['strong_visual_changes'] if start<=s['time_s']<end]}


def finalize():
    chosen=CANDIDATES[:10]
    if any(not (OUT/'audits'/(r['id']+'.json')).exists() for r in chosen):raise RuntimeError('Audit all sources first')
    records=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(clip_one,r,i):r['id'] for i,r in enumerate(chosen,1)}
        for f in as_completed(futures):records.append(f.result())
    records.sort(key=lambda r:r['collection_id'])
    manifest={'created_date':'2026-10-10','source_count':len(records),'clip_count':len(records),
         'unique_video_ids':len(set(r['id'] for r in records)),
         'original_total_bytes':sum(r['source_bytes'] for r in records),'original_total_duration_s':sum(r['source_duration_s'] for r in records),
         'clip_total_bytes':sum(r['clip_bytes'] for r in records),'clip_total_duration_s':sum(r['clip_duration_s'] for r in records),
         'purpose':'Downloaded preparation set for future CV/VLM experiments; no model labeling or scoring has been run on this set',
         'criteria':'Public YouTube cooking sources with a visually checked fixed main cooking viewpoint; intros, other viewpoints, and visible view transitions excluded from experiment clips',
         'limitations':['Full sources may contain editing and multiple viewpoints; use recorded clips for fixed-view tests',
             'Camera micro-shake and same-view time edits have not been proven absent',
             'Eight sources from one creator; not a representative production evaluation set',
             'Clips are partial cooking stages, not necessarily an entire recipe; no reference labels yet'],
         'videos':records}
    save(DATA/'manifest.json',manifest);save(OUT/'manifest.json',manifest)
    render_catalog(manifest)
    print(json.dumps({k:v for k,v in manifest.items() if k!='videos'},ensure_ascii=True),flush=True)


def render_catalog(manifest):
    import os
    compact=json.loads(json.dumps(manifest))
    for r in compact['videos']:
        r['source_local_url']=Path(os.path.relpath(r['source_path'],OUT)).as_posix()
        r['clip_local_url']=Path(os.path.relpath(r['clip_path'],OUT)).as_posix()
    payload=json.dumps(compact,ensure_ascii=False).replace('<','\\u003c')
    html='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>고정 화각 조리 영상 10개</title>
<style>body{font-family:system-ui,sans-serif;max-width:1240px;margin:28px auto;padding:0 20px;background:#f5f7fa;color:#172338}p{line-height:1.6}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:10px;border-bottom:1px solid #cbd2df;text-align:left;vertical-align:top}video{width:100%;max-height:530px;background:#111}img{width:100%}button{padding:8px;margin:3px;cursor:pointer}a{color:#185eb6}.card{padding:20px;background:white;border-radius:10px;margin:20px 0}small{color:#526079}</style>
<h1>고정 화각의 주 조리 구간을 가진 영상 10개</h1><p id="summary"></p><p>유튜브 전체 원본 10개와, 같은 팬 시점을 유지하는 실험용 구간 10개를 함께 보관했습니다. 원본의 인트로·재료 준비·화각 전환은 실험용 구간에서 제외했습니다. 원본 전체가 무편집·단일 화각이라는 의미는 아닙니다. 표본 화면으로 화각을 검토했으며 작은 흔들림이나 같은 시점의 시간 생략이 전혀 없다는 보증은 아닙니다.</p>
<p><a href="manifest.json">출처·원본 시각·파일 정보 JSON</a> · <a href="../fixed_camera_cooking/manifest.json">데이터 폴더의 목록</a></p>
<div class="card"><h2 id="selected">영상 선택</h2><video id="player" controls preload="metadata"></video><p id="selectionNote"></p></div>
<div class="card"><table><thead><tr><th>ID / 요리</th><th>제작자 / 원본 길이</th><th>실험용 원본 구간</th><th>재생 / 파일 / 출처</th><th>검토 메모</th></tr></thead><tbody id="rows"></tbody></table></div><div id="previews"></div>
<p>이 세트에는 VLM 판독·자동 라벨링·성능 평가를 아직 실행하지 않았습니다. 8개 영상이 같은 제작자의 영상이며 회사 정답 라벨은 없습니다.</p>
<script>const d=PAYLOAD;const el=id=>document.getElementById(id);const stamp=t=>Math.floor(t/60)+':'+(t%60).toFixed(1).padStart(4,'0');el('summary').textContent='원본 '+d.source_count+'개 · '+stamp(d.original_total_duration_s)+' · '+(d.original_total_bytes/1e9).toFixed(2)+' GB / 실험용 '+d.clip_count+'개 · '+stamp(d.clip_total_duration_s)+' · '+(d.clip_total_bytes/1e9).toFixed(2)+' GB';function play(r,original=false){el('selected').textContent=r.collection_id+' '+r.dish_ko+(original?' — 전체 원본':' — 고정 시점 조리 구간');el('player').src=original?r.source_local_url:r.clip_local_url;el('selectionNote').textContent=r.visual_review_note+' / '+r.width+'×'+r.height+' / '+r.fps.toFixed(2)+'fps';el('player').load()}for(const r of d.videos){let tr=document.createElement('tr');for(let i=0;i<5;i++){let td=document.createElement('td');if(i===0)td.textContent=r.collection_id+' '+r.dish_ko;if(i===1)td.textContent=r.channel+' / '+stamp(r.source_duration_s);if(i===2)td.textContent=stamp(r.source_start_s)+'–'+stamp(r.source_end_s)+' / '+stamp(r.clip_duration_s);if(i===3){for(const [label,original] of [['조리 구간',false],['전체 원본',true]]){let b=document.createElement('button');b.textContent=label;b.onclick=()=>play(r,original);td.appendChild(b)}for(const [label,url] of [['구간 파일',r.clip_local_url],['원본 파일',r.source_local_url],['YouTube 출처',r.source_url]]){let a=document.createElement('a');a.textContent=label;a.href=url;a.style.display='block';td.appendChild(a)}}if(i===4)td.textContent=r.visual_review_note;tr.appendChild(td)}el('rows').appendChild(tr);let box=document.createElement('section');box.className='card';let h=document.createElement('h2');h.textContent=r.collection_id+' '+r.dish_ko;box.appendChild(h);let img=document.createElement('img');img.src=r.clip_preview;img.alt=r.collection_id+' 실험용 구간 시간순 화면';box.appendChild(img);el('previews').appendChild(box)}play(d.videos[0]);</script></html>'''
    (OUT/'catalog.html').write_text(html.replace('PAYLOAD',payload),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['fetch','audit','sheet','finalize']);p.add_argument('--count',type=int,default=10)
    p.add_argument('--start',type=int,default=0);p.add_argument('--workers',type=int,default=3)
    p.add_argument('--id',default='');p.add_argument('--times',default='');p.add_argument('--name',default='check.jpg');a=p.parse_args()
    if a.action=='fetch':fetch(a.count,a.start,a.workers)
    elif a.action=='audit':audit_all()
    elif a.action=='finalize':finalize()
    else:overview(DATA/(a.id+'.mp4'),OUT/a.name,[float(t) for t in a.times.split(',')])
