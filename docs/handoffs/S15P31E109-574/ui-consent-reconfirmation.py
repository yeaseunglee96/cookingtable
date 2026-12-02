import json
from playwright.sync_api import sync_playwright
cfg={'enabled':True,'base':'http://127.0.0.1:18978/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 for mode in ['reconfirmation_required','legacy_granted']:
  c=b.new_context(viewport={'width':360,'height':780});sent=[];first=[True]
  c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
  c.route('**/api/auth/token/refresh',lambda r:r.fulfill(json={'access_token':'fixture-only','expires_in':3600}))
  def route(r):
   h=dict(r.request.headers);h.pop('authorization',None);h['x-owner-id']='review-fixture'
   if r.request.method=='POST':sent.append(r.request.post_data_json);r.fulfill(status=201,json={'fixture':True});return
   resp=r.fetch(headers=h)
   if first[0] and r.request.url.endswith('/me/usage-consents'):
    first[0]=False;body=resp.json();item=body['purposes'][0];item['state']='reconfirmation_required' if mode=='reconfirmation_required' else 'granted';item['last_event']={'policy_version':'older-fixture'};r.fulfill(response=resp,json=body)
   else:r.fulfill(response=resp)
  c.route('http://127.0.0.1:18978/**',route);page=c.new_page();page.goto('http://localhost:18974/settings',wait_until='domcontentloaded',timeout=120000);page.get_by_text('현재 상태: 안내가 바뀌어 다시 선택이 필요해요',exact=False).wait_for(timeout=60000)
  assert page.get_by_role('button',name='후기 소개에 동의하기').count()==1 and page.get_by_role('button',name='후기 소개 동의 철회').count()==1 and not sent
  action='granted' if mode=='reconfirmation_required' else 'withdrawn'
  with page.expect_response(lambda r:r.request.method=='GET' and r.url.endswith('/me/usage-consents'),timeout=60000):page.get_by_role('button',name='후기 소개에 동의하기' if action=='granted' else '후기 소개 동의 철회').click()
  page.get_by_text('현재 상태: 동의 철회함',exact=False).first.wait_for(timeout=60000);assert len(sent)==1 and sent[0]['state']==action and sent[0]['policy_version']!='older-fixture';c.close()
 print('new and legacy stale grant show reconfirmation and explicit grant/withdrawal; no automatic POST; synthetic mock');b.close()
