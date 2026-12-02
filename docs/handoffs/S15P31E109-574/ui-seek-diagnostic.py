import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path(__file__).parent/'evidence'
R={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'firstSteps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000580','postVer':'fixture'}
CFG={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
def serve_video(route):
 data=(OUT / "fixture-10s.mp4").read_bytes()
 header=route.request.headers.get("range", "")
 if header.startswith("bytes="):
  start_text,end_text=header[6:].split("-",1); start=int(start_text or 0); end=min(int(end_text) if end_text else len(data)-1,len(data)-1)
  route.fulfill(status=206,body=data[start:end+1],headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes","Content-Range":f"bytes {start}-{end}/{len(data)}"})
 else: route.fulfill(status=200,body=data,headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes"})

with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780})
 c.add_init_script("localStorage.setItem('cooking-app-service', %s); localStorage.setItem('cooking-app-draft-v1', %s);"%(json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':R,'uri':'http://localhost:18974/fixture-10s.mp4'}))))
 c.route('**/fixture-10s.mp4',serve_video)
 page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.locator('video').evaluate('(v)=>v.play()'); page.wait_for_timeout(600); assert not page.locator('video').evaluate('(v)=>v.paused'); page.get_by_label('2단계 볶기').click(); page.wait_for_timeout(800); print('paused_after_step_select',page.locator('video').evaluate('(v)=>v.paused')); page.get_by_text('아쉬운 부분 알려주기',exact=True).click()
 page.locator('video').evaluate("v=>{ window.seekLog=[]; for (const name of ['seeking','seeked','timeupdate']) v.addEventListener(name,()=>window.seekLog.push({name,t:v.currentTime})); v.pause(); v.currentTime=5; }")
 page.wait_for_timeout(2500)
 data=page.evaluate("()=>({events:window.seekLog, videoTime:document.querySelector('video').currentTime, body:document.body.innerText})")
 (OUT/'seek-diagnostic.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(data,ensure_ascii=False)); c.close();b.close()
