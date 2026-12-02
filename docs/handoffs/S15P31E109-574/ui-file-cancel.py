import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'/'file-cancel.json'
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});page.route('**/api/**',lambda route:route.abort())
 page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.get_by_text('화면을 눌러 시작하세요').click();page.get_by_text('건너뛰기',exact=True).click();page.get_by_text('로그인 없이 둘러볼게요').click()
 before=page.url
 with page.expect_file_chooser() as chooser:page.get_by_text('찍어 둔 영상 고르기',exact=False).first.click()
 chooser.value.set_files([]);page.wait_for_timeout(700);data={'before':before,'after':page.url,'unchanged':page.url==before,'scope':'Playwright 빈 파일선택 모사, OS 파일선택 취소·실기기 아님'}
 assert data['unchanged'];out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(data,ensure_ascii=False));b.close()
