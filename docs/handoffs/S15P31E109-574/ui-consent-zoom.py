from playwright.sync_api import sync_playwright
import json
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
 c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
 def route(r):
  h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']='review-fixture';r.continue_(headers=h)
 c.route('http://127.0.0.1:18978/**',route);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000);page.get_by_role('button',name='후기 소개에 동의하기').wait_for(timeout=60000);page.evaluate("document.body.style.zoom='2'");page.get_by_role('button',name='후기 소개에 동의하기').scroll_into_view_if_needed();overflow=page.evaluate('document.documentElement.scrollWidth>innerWidth');assert not overflow;print('settings browser CSS zoom 200%: consent action reachable; no horizontal document overflow; not native text scaling');c.close();b.close()
