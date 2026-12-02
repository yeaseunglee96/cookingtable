import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});first=[True];statuses=[]
 c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
 c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
 def backend(r):
  h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']='review-fixture';resp=r.fetch(headers=h);statuses.append([r.request.method,resp.status])
  if first[0] and r.request.method=='GET' and r.request.url.endswith('/me/usage-consents'):
   first[0]=False;body=resp.json();body['policy_version']='stale-fixture';r.fulfill(response=resp,json=body)
  else:r.fulfill(response=resp)
 c.route('http://127.0.0.1:18978/**',backend);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='후기 소개에 동의하기').click(timeout=60000);page.get_by_text('안내가 바뀌었어요. 다시 읽고 선택해 주세요.',exact=True).wait_for(timeout=60000);assert ['POST',409] in statuses
 assert page.get_by_text('현재 상태: 동의 철회함',exact=False).count()==2
 print('stale policy grant rejected 409, refreshed policy and prior withdrawn state preserved; synthetic owner');c.close();b.close()
