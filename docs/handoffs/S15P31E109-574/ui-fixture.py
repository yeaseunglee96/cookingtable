import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / 'evidence'
OUT.mkdir(exist_ok=True)
FIXTURE = {'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}], 'firstSteps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}], 'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000574','postVer':'fixture','made':'2026-11-11T10:00:00.000Z'}
CFG = {'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
def serve_video(route):
 data=(OUT / "fixture-10s.mp4").read_bytes()
 header=route.request.headers.get("range", "")
 if header.startswith("bytes="):
  start_text,end_text=header[6:].split("-",1); start=int(start_text or 0); end=min(int(end_text) if end_text else len(data)-1,len(data)-1)
  route.fulfill(status=206,body=data[start:end+1],headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes","Content-Range":f"bytes {start}-{end}/{len(data)}"})
 else: route.fulfill(status=200,body=data,headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes"})

with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 def launch(w,h,offline=False):
  c=b.new_context(viewport={'width':w,'height':h})
  c.add_init_script("localStorage.setItem('cooking-app-service', %s); localStorage.setItem('cooking-app-draft-v1', %s);" % (json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':FIXTURE,'uri':'http://localhost:18974/fixture-10s.mp4'}))))
  if offline: c.route('http://127.0.0.1:18975/**', lambda route: route.abort())
  c.route('**/fixture-10s.mp4', serve_video)
  page=c.new_page(); page.goto('http://localhost:18974/',wait_until='domcontentloaded'); page.wait_for_url('**/result',timeout=30000); page.get_by_text('단계가 맞게 나뉘었나요?',exact=True).wait_for(); page.wait_for_timeout(3500)
  return c,page
 c,page=launch(360,780)
 page.screenshot(path=str(OUT/'360-result.png'))
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click(); page.get_by_text('시작으로 선택',exact=True).scroll_into_view_if_needed(); page.screenshot(path=str(OUT/'360-feedback.png'))
 page.set_viewport_size({'width':616,'height':816}); page.wait_for_timeout(500); page.screenshot(path=str(OUT/'fold-main.png'))
 c.close()
 c,page=launch(360,780,True)
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click(); page.get_by_label('아쉬운 점').fill('시험 의견입니다'); page.get_by_text('의견 담기',exact=True).click(); page.get_by_text('다시 보내기',exact=True).wait_for(timeout=12000); page.screenshot(path=str(OUT/'360-offline.png'))
 c.close(); b.close()
 print('screens saved',OUT)



