from playwright.sync_api import sync_playwright
from urllib.request import urlopen
from urllib.parse import urlsplit
import re,time,uuid
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});statuses=[]
 def proxy(route):
  suffix=route.request.url.split('/api/auth',1)[1];resp=route.fetch(url='http://127.0.0.1:61702/api/auth'+suffix);statuses.append([route.request.method,suffix.split('?')[0],resp.status]);route.fulfill(response=resp)
 page.route('**/api/**',lambda r:r.abort());page.route('**/api/auth/**',proxy)
 page.goto('http://localhost:18974/login',wait_until='domcontentloaded',timeout=120000);page.get_by_text('이메일로 가입하기',exact=True).click(timeout=60000)
 email='qa-'+uuid.uuid4().hex+'@example.invalid';password='fixture-password-123';page.get_by_label('이메일',exact=True).fill(email);page.get_by_label('비밀번호',exact=True).fill(password);page.get_by_label('비밀번호 확인',exact=True).fill(password);page.get_by_text('확인 메일 받기',exact=True).click();page.get_by_text('가입할 수 있는 주소라면 확인 안내를 보내드려요. 확인을 마친 뒤 로그인할 수 있어요.',exact=True).wait_for(timeout=60000)
 message=''
 for _ in range(50):
  with urlopen('http://127.0.0.1:57803/last',timeout=5) as resp:
   if resp.status==200:message=resp.read().decode();break
  time.sleep(.2)
 match=re.search(r'https://example\.invalid/[^\s<>"\']+',message);assert match,'fixture mailbox did not receive link';url=urlsplit(match.group(0));page.goto('http://localhost:18974'+url.path.removeprefix('/app')+'?'+url.query+'#'+url.fragment,wait_until='domcontentloaded',timeout=120000)
 page.get_by_text('가입할 때 정한 비밀번호를 입력해 주세요.',exact=True).wait_for(timeout=60000);page.get_by_label('비밀번호',exact=True).fill(password);page.get_by_text('이메일 확인하기',exact=True).click();page.get_by_text('이메일 확인을 마쳤어요. 로그인해 주세요.',exact=True).wait_for(timeout=60000);page.get_by_text('로그인 화면으로',exact=True).click();page.get_by_text('이메일로 로그인',exact=True).click();page.get_by_label('이메일',exact=True).fill(email);page.get_by_label('비밀번호',exact=True).fill(password);page.get_by_text('로그인',exact=True).click();page.wait_for_url('**/',timeout=60000)
 assert any(x[1]=='/email/signup' and x[2]==202 for x in statuses) and any(x[1]=='/email/verify' and x[2]==204 for x in statuses) and any(x[1]=='/email/login' and x[2]==200 for x in statuses)
 page.evaluate("fetch('/api/auth/logout',{method:'POST',credentials:'same-origin'}).then(()=>localStorage.removeItem('recipick-web-login'))");page.goto('http://localhost:18974/login',wait_until='domcontentloaded',timeout=120000);page.get_by_text('이메일로 로그인',exact=True).click(timeout=60000);page.get_by_text('비밀번호를 잊었어요',exact=True).click();page.get_by_label('이메일',exact=True).fill(email);page.get_by_text('복구 안내 받기',exact=True).click();page.get_by_text('해당 주소에 계정이 있다면 복구 안내를 보내드려요.',exact=True).wait_for(timeout=60000)
 message=''
 for _ in range(50):
  with urlopen('http://127.0.0.1:57803/last',timeout=5) as resp:
   if resp.status==200:message=resp.read().decode();break
  time.sleep(.2)
 match=re.search(r'https://example\.invalid/[^\s<>"\']+',message);assert match,'fixture mailbox did not receive recovery link';url=urlsplit(match.group(0));page.goto('http://localhost:18974'+url.path.removeprefix('/app')+'?'+url.query+'#'+url.fragment,wait_until='domcontentloaded',timeout=120000);page.get_by_text('새 비밀번호를 정해 주세요.',exact=True).wait_for(timeout=60000);new_password='fixture-new-password-456';page.get_by_label('비밀번호',exact=True).fill(new_password);page.get_by_label('새 비밀번호 확인',exact=True).fill(new_password);page.get_by_text('비밀번호 바꾸기',exact=True).last.click();page.get_by_text('비밀번호를 바꿨어요. 로그인해 주세요.',exact=True).wait_for(timeout=60000)
 response=page.evaluate("async ([email,password,newPassword]) => { const send = p => fetch('/api/auth/email/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password:p,web:true})}).then(r=>r.status); return [await send(password),await send(newPassword)] }",[email,password,new_password]);assert response==[401,200],response
 print('isolated signup 202 -> mailbox -> verify 204 -> login 200 -> recovery 202 -> reset 204 -> old 401/new 200; synthetic account, no external email')
 b.close()
