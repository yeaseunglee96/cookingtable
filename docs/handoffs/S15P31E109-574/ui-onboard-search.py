import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'/'onboard-search-layout.json'
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':616,'height':816});page.route('**/api/**',lambda route:route.abort())
 page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.get_by_text('화면을 눌러 시작하세요').click()
 for n in [2,3]:
  page.get_by_text('다음',exact=True).click();page.get_by_text(f'{n} / 3',exact=True).wait_for(timeout=5000)
 page.get_by_text('시작하기',exact=True).click();page.wait_for_url('**/login?onboard=1',timeout=5000);page.get_by_text('로그인 없이 둘러볼게요').click();page.wait_for_timeout(400)
 page.get_by_text('둘러보기',exact=True).last.click();page.get_by_label('요리 이름 찾기').fill('가'*500);page.get_by_text('검색한 요리 영상은 아직 없어요',exact=True).wait_for(timeout=5000)
 long_overflow=page.evaluate('document.documentElement.scrollWidth>innerWidth');page.get_by_label('요리 이름 찾기').fill('');page.get_by_text('고기',exact=True).first.click();page.wait_for_timeout(400)
 text=page.locator('body').inner_text();results={'onboard_each_click_once':True,'long_search_overflow':long_overflow,'meat_feature_present':'불고기' in text,'false_empty_message':'이 종류의 영상은 아직 없어요' in text,'viewport_css':[616,816]}
 assert not long_overflow and results['meat_feature_present'] and not results['false_empty_message'],results
 out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False));b.close()
