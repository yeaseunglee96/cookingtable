import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});owner=['review-fixture']
 c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
 c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
 def backend(r):
  h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']=owner[0];r.continue_(headers=h)
 c.route('http://127.0.0.1:18978/**',backend);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='후기 소개에 동의하기').click(timeout=60000);page.get_by_text('현재 상태: 동의함',exact=False).first.wait_for(timeout=60000)
 owner[0]='review-other';page.reload(wait_until='domcontentloaded',timeout=120000);page.get_by_text('현재 상태: 선택하지 않음',exact=False).first.wait_for(timeout=60000);assert page.get_by_text('현재 상태: 동의함',exact=False).count()==0
 owner[0]='review-fixture';page.reload(wait_until='domcontentloaded',timeout=120000);page.get_by_role('button',name='후기 소개 동의 철회').click(timeout=60000);page.wait_for_function("Array.from(document.querySelectorAll('*')).filter(e => e.childElementCount === 0 && e.textContent.includes('현재 상태: 동의 철회함')).length >= 2",timeout=60000)
 print('fixture account grant is not shown for another account; original account withdrawn; no real users');c.close();b.close()
