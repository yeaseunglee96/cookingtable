from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780})
 def route(r):
  if r.request.url.endswith('/capabilities'):r.fulfill(json={'enabled':False})
  else:r.abort()
 page.route('**/api/**',route);page.goto('http://localhost:18974/login',wait_until='domcontentloaded',timeout=120000);page.get_by_text('카카오로 계속하기',exact=True).wait_for(timeout=60000);page.wait_for_timeout(500);assert page.get_by_text('이메일로 가입하기',exact=True).count()==0 and page.get_by_text('시험용 이메일 가입',exact=True).count()==0 and page.get_by_text('Google로 계속하기',exact=True).count()==1
 print('disabled email capabilities hide signup; Kakao and Google options visible; mocked service');b.close()
