from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});posts=[]
 def route(r):
  if r.request.method=='POST':posts.append(r.request.url)
  r.abort()
 page.route('**/api/**',route);page.goto('http://localhost:18974/email-action?purpose=verify',wait_until='domcontentloaded',timeout=120000);page.get_by_text('링크를 확인할 수 없어요. 새 안내를 요청해 주세요.',exact=True).wait_for(timeout=60000);assert page.get_by_label('비밀번호',exact=True).count()==0
 page.goto('http://localhost:18974/email-action?purpose=reset#token=fixture-only-token',wait_until='domcontentloaded',timeout=120000);page.get_by_text('새 비밀번호를 정해 주세요.',exact=True).wait_for(timeout=60000);page.get_by_label('비밀번호',exact=True).fill('fixture-password-123');page.get_by_label('새 비밀번호 확인',exact=True).fill('fixture-password-456');page.get_by_text('비밀번호 바꾸기',exact=True).last.click();page.get_by_text('비밀번호가 서로 달라요.',exact=True).wait_for();assert not posts
 print('missing token gives recovery guidance; mismatched reset passwords send no request; synthetic fixture');b.close()
