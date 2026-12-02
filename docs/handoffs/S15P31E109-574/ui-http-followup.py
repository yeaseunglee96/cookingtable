import importlib.util
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
OUT=Path(__file__).parent/'evidence'; OUT.mkdir(exist_ok=True)
FIXTURE={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'firstSteps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000578','postVer':'fixture'}
CFG={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
def serve_video(route):
 data=(OUT / "fixture-10s.mp4").read_bytes()
 header=route.request.headers.get("range", "")
 if header.startswith("bytes="):
  start_text,end_text=header[6:].split("-",1); start=int(start_text or 0); end=min(int(end_text) if end_text else len(data)-1,len(data)-1)
  route.fulfill(status=206,body=data[start:end+1],headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes","Content-Range":f"bytes {start}-{end}/{len(data)}"})
 else: route.fulfill(status=200,body=data,headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes"})

with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True); c=b.new_context(viewport={'width':360,'height':780}); seen=[]
 c.add_init_script("localStorage.setItem('cooking-app-service', %s); localStorage.setItem('cooking-app-draft-v1', %s);"%(json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':FIXTURE,'uri':'http://localhost:18974/fixture-10s.mp4'}))))
 c.route('**/fixture-10s.mp4', serve_video)
 page=c.new_page()
 def response(r):
  if '127.0.0.1:18975' in r.url: seen.append({'method':r.request.method,'path':r.url.split('/api/app/v1')[-1],'status':r.status})
 page.on('response',response); page.goto('http://localhost:18974/',wait_until='domcontentloaded'); page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('모두 맞아요',exact=True).click(timeout=20000)
 page.get_by_text('마치기',exact=True).wait_for(timeout=30000)
 page.get_by_label('1단계 재료 손질').click(); page.get_by_label('1단계 이름').fill('재료 썰기'); page.get_by_text('수정한 내용 확인 마치기',exact=True).click(); page.wait_for_timeout(12000)
 print(page.locator('body').inner_text()[-1500:]); print(json.dumps(seen,ensure_ascii=False))
 page.screenshot(path=str(OUT/'360-followup.png')); c.close(); b.close()

