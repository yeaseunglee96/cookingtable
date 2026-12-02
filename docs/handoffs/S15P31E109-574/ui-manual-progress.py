import os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1')");page=c.new_page();page.route('**/api/**',lambda r:r.abort());page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000)
 with page.expect_file_chooser() as f:page.get_by_text('찍어 둔 영상 고르기',exact=False).first.click(timeout=60000)
 f.value.set_files(os.path.join(os.environ['TEMP'],'robotable-qa-audio-31s.mp4'));page.get_by_text('요리 이름은 기록에 표시돼요. 나중에 바꿀 수 있어요.',exact=True).wait_for(timeout=60000);assert '약 5초' not in page.locator('body').inner_text();page.get_by_text('단계 나누기',exact=True).click(timeout=60000);page.get_by_text('요리 영상이 맞아요, 직접 나눌게요',exact=True).click(timeout=60000);page.get_by_text('직접 나눌 준비를 하고 있어요',exact=True).wait_for(timeout=30000);body=page.locator('body').inner_text();assert '직접 나눌 단계 준비' in body and '장면이 바뀌는 곳 찾기' not in body and '남은 시간' not in body;print('manual-only progress correctly describes preparation and photo extraction; all API blocked; synthetic video');c.close();b.close()
