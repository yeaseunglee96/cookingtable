from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});seen=[]
 def route(r):
  if r.request.url.endswith('/email/verify'):
   seen.append(r.request.post_data_json);r.fulfill(status=204,body='')
  else: r.abort()
 page.route('**/api/**',route)
 page.goto('http://localhost:18974/email-action?purpose=verify#token=fixture-only-token',wait_until='domcontentloaded',timeout=120000)
 page.get_by_text('가입할 때 정한 비밀번호를 입력해 주세요.',exact=True).wait_for(timeout=60000)
 page.wait_for_timeout(500); assert page.evaluate('location.hash')==''
 page.get_by_label('비밀번호',exact=True).fill('test-password-123');page.get_by_text('이메일 확인하기',exact=True).click();page.get_by_text('이메일 확인을 마쳤어요. 로그인해 주세요.',exact=True).wait_for();assert len(seen)==1 and set(seen[0])=={'token','password'}
 print('mock verify 204; URL fragment removed; expected fields sent; no real token or account');b.close()
