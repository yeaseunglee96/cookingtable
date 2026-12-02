import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'; rid='00000000-0000-4000-8000-000000000584'
steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'review-fixture-record','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','readId':rid,'postVer':'fixture'}
cfg={'enabled':True,'base':'http://127.0.0.1:18975/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780})
 js="if(!sessionStorage.seeded){sessionStorage.seeded='1';localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s)}"%(json.dumps(json.dumps(cfg)),json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})))
 c.add_init_script(js);c.route('http://127.0.0.1:18975/**',lambda route:route.abort());c.route('**/fixture-10s.mp4',lambda route:route.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'))
 page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('지금은 판단하기 어려워요 · 마치기',exact=True).click();page.get_by_text('단계 이어서 확인하기',exact=True).last.wait_for(timeout=10000)
 kept=json.loads(page.evaluate("localStorage.getItem('cooking-app-draft-v1')"));assert kept.get('deferred') is True
 page.reload(wait_until='domcontentloaded');page.get_by_text('단계 이어서 확인하기',exact=True).last.wait_for(timeout=10000);assert not page.url.endswith('/result')
 page.get_by_text('단계 이어서 확인하기',exact=True).last.click();page.wait_for_url('**/result',timeout=10000)
 kept2=json.loads(page.evaluate("localStorage.getItem('cooking-app-draft-v1')"));assert not kept2.get('deferred',False)
 evidence={'finish_kept':True,'no_automatic_reopen_after_reload':True,'manual_resume':True,'source':'10초 합성 fixture, browser offline; 실제 기기 아님'}
 (out/'deferred-reopen.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(evidence,ensure_ascii=False));c.close();b.close()
