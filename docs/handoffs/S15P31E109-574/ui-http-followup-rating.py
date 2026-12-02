import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path(__file__).parent/'evidence'; rid='00000000-0000-4000-8000-000000000581'; review='00000000-0000-4000-8000-000000000583'
steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
R={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':rid,'postVer':'fixture'}
CFG={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
Q=[{'recordId':R['id'],'readId':rid,'ownerId':'00000000-0000-4000-8000-000000000574','clientId':'fixture-review-581','observedAt':'2026-11-11T10:00:00Z','duration':10,'reviewId':review,'feedback':[{'problem_seconds':[{'start_s':1,'end_s':3}],'comment':'시험','relabel':True,'clientId':'fixture-feedback-581','eventId':'00000000-0000-4000-8000-000000000584','sent':True,'requestClientId':'fixture-request-581','requestSent':True}]}]
def serve_video(route):
 data=(OUT/'fixture-10s.mp4').read_bytes();h=route.request.headers.get('range',''); start=0;end=len(data)-1
 if h.startswith('bytes='):
  a,z=h[6:].split('-',1);start=int(a or 0);end=min(int(z) if z else end,end);route.fulfill(status=206,body=data[start:end+1],headers={'Content-Type':'video/mp4','Accept-Ranges':'bytes','Content-Range':f'bytes {start}-{end}/{len(data)}'})
 else:route.fulfill(status=200,body=data,headers={'Content-Type':'video/mp4','Accept-Ranges':'bytes'})
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});seen=[]
 c.add_init_script("localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s);localStorage.setItem('cooking-review-queue-v1',%s);"%(json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':R,'uri':'http://localhost:18974/fixture-10s.mp4'})),json.dumps(json.dumps(Q))))
 c.route('**/fixture-10s.mp4',serve_video);page=c.new_page()
 def resp(r):
  if '127.0.0.1:18975' in r.url and ('/reviews/' in r.url or '/draft' in r.url):seen.append({'method':r.request.method,'path':r.url.split('/api/app/v1')[-1],'status':r.status,'request':r.request.post_data_json if r.request.method=='POST' else None})
 page.on('response',resp);page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('다시 나눈 결과는 어떠세요?',exact=True).wait_for(timeout=30000); assert page.get_by_text('양파 손질',exact=False).count()>0
 page.get_by_text('맘에 들어요',exact=True).click();page.get_by_text('답변이 서버에 접수됐어요.',exact=True).wait_for(timeout=30000)
 page.screenshot(path=str(OUT/'360-followup-rating.png'));(OUT/'followup-rating-http.json').write_text(json.dumps(seen,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(seen,ensure_ascii=False));c.close();b.close()
