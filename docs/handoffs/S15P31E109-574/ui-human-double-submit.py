import json
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000586','postVer':'fixture'}
cfg={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
# This consumes an initial session. A rerun requires a newly seeded unused read/draft.
try:
 with urlopen(Request('http://127.0.0.1:18975/api/app/v1/reads/'+r['readId']+'/reviews/initial',headers={'X-Owner-Id':'review-fixture'})) as response:
  raise RuntimeError('fixture read already has an initial review; seed a fresh read before rerun')
except HTTPError as error:
 if error.code != 404: raise
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s);"%(json.dumps(json.dumps(cfg)),json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'}))));c.route('**/fixture-10s.mp4',lambda r:r.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();events=[]
 page.on('response',lambda response:events.append([response.request.method,response.url.split('/api/app/v1')[-1],response.status]) if '18975/api/app/v1' in response.url else None)
 page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000);page.wait_for_url('**/result',timeout=60000);button=page.get_by_role('button',name='모두 맞아요',exact=True);button.wait_for(timeout=60000);box=button.bounding_box();page.mouse.dblclick(box['x']+box['width']/2,box['y']+box['height']/2,delay=40);page.get_by_text('확인 내용이 서버에 접수됐어요.',exact=True).wait_for(timeout=60000)
 q=json.loads(page.evaluate("localStorage.getItem('cooking-review-queue-v1')"));row=next(x for x in q if x.get('readId')==r['readId']);review=row.get('reviewId');assert review
 with urlopen(Request('http://127.0.0.1:18975/api/app/v1/reviews/'+review,headers={'X-Owner-Id':'review-fixture'})) as resp:data=json.load(resp)
 completed=[x for x in data['events'] if x['kind'] in ('accepted_unchanged','corrected')];assert len(completed)==1 and completed[0]['kind']=='accepted_unchanged';print(json.dumps(events,ensure_ascii=False));print('rapid double tap resulted in exactly one server completion event; synthetic fixture');c.close();b.close()
