import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'/'account-settings-voice.json'
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});page.route('**/api/**',lambda route:route.abort());seen=[]
 page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.get_by_text('화면을 눌러 시작하세요').click();page.get_by_text('건너뛰기',exact=True).click();page.wait_for_timeout(400)
 logintext=page.locator('body').inner_text();seen.append({'screen':'onboard-login','url':page.url,'kakao':'카카오로 시작하기' in logintext,'google':'Google로 시작하기' in logintext})
 page.get_by_text('로그인 없이 둘러볼게요').click();page.get_by_text('기록장',exact=True).last.click();page.get_by_role('button',name='설정',exact=True).click();page.wait_for_timeout(500)
 settings=page.locator('body').inner_text();seen.append({'screen':'settings','url':page.url,'visible': '설정' in settings,'voice_link_visible':'숏폼을 내 목소리로' in settings})
 page.goto('http://localhost:18974/myvoice',wait_until='domcontentloaded');page.wait_for_timeout(1200);voice=page.locator('body').inner_text();seen.append({'screen':'voice-direct','url':page.url,'body':voice[-1200:],'mode':'직접 주소, 서버 차단; 음성 등록 안 함'})
 out.write_text(json.dumps(seen,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(seen,ensure_ascii=False));b.close()
