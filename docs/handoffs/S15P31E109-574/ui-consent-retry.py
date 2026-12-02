import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});sent=[];lost=[False]
 c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
 c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
 def backend(r):
  h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']='review-fixture'
  if r.request.method=='POST' and '/usage-consents/testimonial_use' in r.request.url:
   payload=r.request.post_data_json
   if payload['state']=='granted':
    sent.append(payload['client_event_id'])
    if not lost[0]:
     lost[0]=True;resp=r.fetch(headers=h);assert resp.status==201;r.abort();return
  r.continue_(headers=h)
 c.route('http://127.0.0.1:18978/**',backend);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='후기 소개에 동의하기').click(timeout=60000);page.get_by_text('서버에 저장됐는지 확인하지 못했어요. 다시 확인해 주세요.',exact=True).wait_for(timeout=60000);assert page.get_by_text('현재 상태:',exact=False).count()==0
 page.get_by_role('button',name='저장 다시 확인하기').click();page.get_by_text('현재 상태: 동의함',exact=False).first.wait_for(timeout=60000);assert len(sent)==2 and sent[0]==sent[1]
 page.get_by_role('button',name='후기 소개 동의 철회').click();page.wait_for_function("Array.from(document.querySelectorAll('*')).filter(e => e.childElementCount === 0 && e.textContent.includes('현재 상태: 동의 철회함')).length >= 2",timeout=60000)
 print('lost response after server 201: unknown state shown, retry reused event ID and recovered; synthetic owner');c.close();b.close()
