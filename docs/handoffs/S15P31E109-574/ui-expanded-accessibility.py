from playwright.sync_api import sync_playwright, expect
import re
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1')");c.route('**/api/**',lambda r:r.abort());page=c.new_page()
 for path,name in [('/','이번 주 미션'),('/explore','정렬:'),('/me','달력'),('/settings','영상별로 고르기')]:
  page.goto('http://localhost:18974'+path,wait_until='domcontentloaded',timeout=120000);row=page.get_by_role('button',name=re.compile(re.escape(name))).first;row.wait_for(timeout=60000);expect(row).to_have_attribute('aria-expanded','false');row.click();expect(row).to_have_attribute('aria-expanded','true')
 print('home missions, explore sort, records calendar and settings expand states exposed in web; no native screen-reader claim');c.close();b.close()
