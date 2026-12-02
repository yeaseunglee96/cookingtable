import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path(__file__).parent/'evidence'; rid='00000000-0000-4000-8000-000000000584'
steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
R={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':rid,'postVer':'fixture'}
CFG={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s);"%(json.dumps(json.dumps(CFG)),json.dumps(json.dumps({'rec':R,'uri':'http://localhost:18974/fixture-10s.mp4'}))))
 c.route('**/fixture-10s.mp4',lambda route:route.fulfill(path=str(OUT/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.add_init_script("localStorage.setItem('cooking-review-queue-v1',JSON.stringify([{recordId:'review-fixture-record',readId:'00000000-0000-4000-8000-000000000584',ownerId:'00000000-0000-4000-8000-000000000574',clientId:'fixture-skip-584',observedAt:'2026-11-11T10:00:00Z',duration:10,reviewId:'cbc88132-9296-4121-bdb5-99639b0352ff'}]))");page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.wait_for_function("JSON.parse(localStorage.getItem('cooking-review-queue-v1')||'[]').some(x=>x.reviewId)",timeout=30000)
 row=page.evaluate("JSON.parse(localStorage.getItem('cooking-review-queue-v1'))[0]");page.get_by_text('지금은 판단하기 어려워요 · 마치기',exact=True).click();page.wait_for_timeout(2500);print('after_skip',page.url,page.locator('body').inner_text()[:250])
 response=page.request.get('http://127.0.0.1:18975/api/app/v1/reviews/'+row['reviewId'],headers={'X-Owner-Id':'review-fixture'});body=response.json();assert response.status==200 and body['events']==[],body
 (OUT/'no-response-http.json').write_text(json.dumps({'status':response.status,'events':body['events'],'destination':page.url},ensure_ascii=False,indent=2),encoding='utf-8');print('no-response',response.status,'events',len(body['events']),'destination',page.url);c.close();b.close()
