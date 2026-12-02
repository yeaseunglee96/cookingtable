import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});events=[]
 c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)" % json.dumps(json.dumps(cfg)))
 c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
 def backend(r):
  h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']='review-fixture';r.continue_(headers=h)
 c.route('http://127.0.0.1:18978/**',backend)
 page=c.new_page();page.on('response',lambda r:events.append([r.request.method,r.url.split('/api/app/v1')[-1],r.status]) if '18978/api/app/v1/me/usage-consents' in r.url else None)
 page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000)
 page.get_by_text('후기와 영상 소개 동의 (선택)',exact=True).wait_for(timeout=120000)
 page.get_by_text('현재 상태:',exact=False).first.wait_for(timeout=60000)
 page.get_by_role('button',name='영상·음성 소개에 동의하기',exact=True).first.click();page.get_by_text('현재 상태: 동의함',exact=False).last.wait_for(timeout=60000)
 page.get_by_role('button',name='영상·음성 소개 동의 철회',exact=True).click();page.wait_for_function("Array.from(document.querySelectorAll('*')).filter(e => e.childElementCount === 0 && e.textContent.includes('현재 상태: 동의 철회함')).length >= 2", timeout=60000)
 print(json.dumps(events,ensure_ascii=False));assert any(e[0]=='POST' and e[2]==201 for e in events);assert sum(e[0]=='POST' and e[2]==201 for e in events)==2
 c.close();b.close()
