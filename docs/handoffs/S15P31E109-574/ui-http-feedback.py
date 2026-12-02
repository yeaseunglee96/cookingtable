import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path(__file__).parent/'evidence'
R={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'firstSteps':[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}],'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000577','postVer':'fixture'}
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
 c.add_init_script("localStorage.setItem('cooking-app-service', %s); localStorage.setItem('cooking-app-draft-v1', %s);"%(json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':R,'uri':'http://localhost:18974/fixture-10s.mp4'}))))
 c.route('**/fixture-10s.mp4',serve_video)
 page=c.new_page()
 def resp(r):
  if '127.0.0.1:18975' in r.url and r.request.method=='POST':
   try: body=r.json()
   except: body={}
   seen.append({'path':r.url.split('/api/app/v1')[-1],'status':r.status,'request':r.request.post_data_json,'response':body})
 page.on('response',resp); page.goto('http://localhost:18974/',wait_until='domcontentloaded'); page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click(); page.wait_for_timeout(1200)
 page.locator('video').evaluate('(v)=>v.play()'); page.wait_for_function("document.querySelector('video').currentTime >= 2",timeout=15000); page.wait_for_timeout(600)
 page.get_by_text('시작으로 선택',exact=True).click(); page.wait_for_function("document.querySelector('video').currentTime >= 5",timeout=15000); page.wait_for_timeout(600)
 page.get_by_text('끝으로 선택',exact=True).click(); page.get_by_label('아쉬운 점').fill('시험 구간 의견')
 page.get_by_text('다시 나눠 달라고 요청하기',exact=False).click(); page.get_by_text('의견 담기',exact=True).click(); page.get_by_text('의견과 선택한 요청이 서버에 접수됐어요. 다시 나누기 완료는 아니에요.',exact=True).wait_for(timeout=30000)
 page.screenshot(path=str(OUT/'360-feedback-sent.png')); (OUT/'feedback-http.json').write_text(json.dumps(seen,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(seen,ensure_ascii=False)); c.close();b.close()
