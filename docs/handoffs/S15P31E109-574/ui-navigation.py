import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'/'navigation-http.json'
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});results=[]
 page.goto('http://localhost:18974/',wait_until='domcontentloaded'); page.get_by_text('화면을 눌러 시작하세요').click(); page.get_by_text('건너뛰기',exact=True).click(); page.get_by_text('로그인 없이 둘러볼게요').click(); page.wait_for_timeout(500)
 for label,expected in [('기록장','/me'),('둘러보기','/explore'),('홈','/')]:
  page.get_by_text(label,exact=True).last.click(); page.wait_for_timeout(500); results.append({'action':label,'url':page.url,'expected_suffix':expected,'pass':page.url.endswith(expected),'overflow':page.evaluate('document.documentElement.scrollWidth>innerWidth')})
 page.get_by_text('기록장',exact=True).last.click();page.get_by_text('주간 랭킹',exact=True).first.click();page.wait_for_timeout(500);results.append({'action':'기록장→주간 랭킹','url':page.url,'visible':page.get_by_text('주간 랭킹',exact=False).count()>0,'unavailable':page.get_by_text('순위를 불러오지 못했어요',exact=True).count()>0}); assert page.get_by_text('순위를 불러오지 못했어요',exact=True).count()>0
 out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False));b.close()
