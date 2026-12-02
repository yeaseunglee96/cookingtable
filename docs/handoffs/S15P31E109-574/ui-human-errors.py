import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'human-error-fixture','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','postVer':'fixture'}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s);"%json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})));c.route('**/api/**',lambda r:r.abort());c.route('**/fixture-10s.mp4',lambda r:r.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000);page.wait_for_url('**/result',timeout=60000)
 cb=page.get_by_role('checkbox',name='1단계 맞아요');cb.dblclick();expect(cb).to_have_attribute('aria-checked','false');print('double tap: returned to unchecked')
 row=page.get_by_role('button',name='1단계 재료 손질');row.click();field=page.get_by_label('1단계 이름');field.fill('고친 단계');page.get_by_text('고치는 중',exact=True).click();page.get_by_role('button',name='1단계 고친 단계').click();assert page.get_by_label('1단계 이름').input_value()=='고친 단계';print('closing edit panel retains unsaved edit')
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click();page.get_by_role('button',name='시작으로 선택').click();assert page.get_by_role('button',name='끝으로 선택').is_disabled();page.get_by_role('button',name='영상 전체 선택').click();page.get_by_role('button',name='1번 구간 지우기').click();assert page.get_by_role('button',name='1번 구간 지우기').count()==0;print('equal start/end blocked; whole interval can be removed')
 c.close();b.close()
