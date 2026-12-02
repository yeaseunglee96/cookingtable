import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);out=[]
 for name,w,h in [('s26_approx',360,780),('fold_cover_approx',416,657),('fold_main_approx',616,816),('iphone_approx',402,874)]:
  c=b.new_context(viewport={'width':w,'height':h});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
  c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
  def backend(r):
   headers=dict(r.request.headers);headers.pop('authorization',None);headers['x-owner-id']='review-fixture';r.continue_(headers=headers)
  c.route('http://127.0.0.1:18978/**',backend);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000)
  page.get_by_text('후기와 영상 소개 동의 (선택)',exact=True).wait_for(timeout=60000);page.get_by_text('현재 상태:',exact=False).first.wait_for(timeout=60000)
  overflow=page.evaluate('document.documentElement.scrollWidth > innerWidth');assert not overflow
  out.append({'name':name,'viewport_css':[w,h],'horizontal_overflow':overflow});c.close()
 print(json.dumps(out,ensure_ascii=False));b.close()
