from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True); page=b.new_page(viewport={'width':360,'height':780}); seen=[]
 def handle(route):
  if route.request.url.endswith('/email/capabilities'): route.fulfill(json={'enabled':True})
  elif route.request.url.endswith('/email/signup'): seen.append(route.request.post_data_json); route.fulfill(status=202,body='')
  else: route.abort()
 page.route('**/api/**',handle);page.goto('http://localhost:18974/login',wait_until='domcontentloaded');page.get_by_text('이메일로 가입하기',exact=True).click();page.get_by_label('이메일',exact=True).fill('qa@example.invalid');page.get_by_label('비밀번호',exact=True).fill('test-password-123');page.get_by_label('비밀번호 확인',exact=True).fill('test-password-123');page.get_by_text('확인 메일 받기',exact=True).click();page.get_by_text('가입할 수 있는 주소라면 확인 안내를 보내드려요. 확인을 마친 뒤 로그인할 수 있어요.',exact=True).wait_for();assert len(seen)==1 and set(seen[0])=={'email','password'};print('mock signup 202 shows verification instruction and sends expected fields; no real mail');b.close()
