from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});statuses=[401,429]
 def route(r):
  if r.request.url.endswith('/email/capabilities'):r.fulfill(json={'enabled':True})
  elif r.request.url.endswith('/email/login'):r.fulfill(status=statuses.pop(0),json={'error':'fixture'})
  else:r.abort()
 page.route('**/api/**',route);page.goto('http://localhost:18974/login',wait_until='domcontentloaded',timeout=120000);page.get_by_text('이메일로 로그인',exact=True).click(timeout=60000);page.get_by_label('이메일',exact=True).fill('qa@example.invalid');page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.get_by_text('이메일 또는 비밀번호를 확인해 주세요.',exact=True).wait_for(timeout=60000);page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_role('button',name='로그인',exact=True).click();page.get_by_text('요청이 너무 많아요. 잠시 후 다시 시도해 주세요.',exact=True).wait_for(timeout=60000)
 print('mock login 401 and 429 shown distinctly, form remains retryable; synthetic values');b.close()
