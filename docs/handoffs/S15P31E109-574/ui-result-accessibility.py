import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'access-fixture','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','postVer':'fixture'}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s);"%json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})));c.route('**/api/**',lambda r:r.abort());c.route('**/fixture-10s.mp4',lambda r:r.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000);page.wait_for_url('**/result',timeout=60000)
 checkbox=page.get_by_role('checkbox',name='1단계 맞아요');expect(checkbox).to_have_attribute('aria-checked','false');checkbox.click();expect(checkbox).to_have_attribute('aria-checked','true');row=page.get_by_role('button',name='1단계 재료 손질');expect(row).to_have_attribute('aria-expanded','false');row.click();expect(row).to_have_attribute('aria-expanded','true');field=page.get_by_label('1단계 이름');assert field.is_visible();field.fill('재료 씻기');page.get_by_role('button',name='이대로 맞아요').click();expect(page.get_by_role('checkbox',name='1단계 맞아요')).to_have_attribute('aria-checked','true')
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click();check=page.get_by_role('checkbox',name='다시 나눠 달라고 요청하기');expect(check).to_have_attribute('aria-checked','false');check.click();expect(check).to_have_attribute('aria-checked','true')
 print('web step checkbox, expanded state, input label and relabel checkbox expose state; no device screen-reader claim');c.close();b.close()
