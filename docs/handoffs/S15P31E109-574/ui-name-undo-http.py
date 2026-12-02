import json
from pathlib import Path
from urllib.request import Request,urlopen
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':'00000000-0000-4000-8000-000000000586','postVer':'fixture'};base='http://127.0.0.1:18975/api/app/v1';cfg={'enabled':True,'base':base,'ownerId':'review-fixture','nickname':'시험','registered':True}
def get(path):
 with urlopen(Request(base+path,headers={'X-Owner-Id':'review-fixture'})) as response:return json.load(response)
before=get('/reads/'+r['readId']+'/reviews/initial');assert any(x['kind']=='accepted_unchanged' for x in before['events']);original=before['events'];review=before['review_id']
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s);"%(json.dumps(json.dumps(cfg)),json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'}))));c.route('**/fixture-10s.mp4',lambda route:route.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000);page.wait_for_url('**/result',timeout=60000);page.get_by_role('button',name='1단계 재료 손질').click();page.get_by_label('1단계 이름').fill('임시 이름');page.get_by_role('button',name='이름만 되돌리기').click();assert page.get_by_label('1단계 이름').input_value()=='재료 손질';after=get('/reviews/'+review);assert after['events']==original;print('restoring temporary name did not delete or change original accepted server event; synthetic fixture');c.close();b.close()
