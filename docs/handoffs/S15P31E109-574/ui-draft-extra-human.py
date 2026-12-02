import json
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(__file__).parent / 'evidence'
steps = [{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
rec = {'id':'extra-synthetic-A','dish':'시험 요리 A','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'manual'}
seed = {'rec':rec,'uri':'http://localhost:18974/fixture-10s.mp4','deferred':True}
results = {'case':'622','source':'4b9e4838c3','platform':'Edge 360x780; synthetic A; API blocked','android_system_back':'not tested'}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 c=b.new_context(viewport={'width':360,'height':780})
 c.add_init_script("if(!sessionStorage.seeded){sessionStorage.seeded='1';localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s)}" % json.dumps(json.dumps(seed)))
 c.route('**/api/**',lambda r:r.abort())
 c.route('**/fixture-10s.mp4',lambda r:r.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'))
 page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='단계 이어서 확인하기').wait_for(timeout=60000)
 trigger=page.get_by_role('button',name='샘플로 먼저 해 보기 ›')
 trigger.dblclick(delay=30);page.get_by_text('새 영상을 시작할까요?',exact=True).wait_for(timeout=30000)
 page.wait_for_timeout(700);results['double_trigger_single_prompt']=page.get_by_text('새 영상을 시작할까요?',exact=True).count()==1
 page.screenshot(path=str(out/'draft-extra-double.png'))
 page.mouse.click(20,20);page.get_by_text('새 영상을 시작할까요?',exact=True).wait_for(state='hidden',timeout=10000)
 results['outside_dismiss_kept_A']=json.loads(page.evaluate("localStorage.getItem('cooking-app-draft-v1')"))['rec']['id']=='extra-synthetic-A'
 page.get_by_role('button',name='단계 이어서 확인하기').wait_for(timeout=10000)
 trigger.click();page.get_by_text('새 영상을 시작할까요?',exact=True).wait_for(timeout=30000);page.wait_for_timeout(700)
 page.keyboard.press('Escape');page.wait_for_timeout(1500)
 results['escape_dismissed']=page.get_by_text('새 영상을 시작할까요?',exact=True).count()==0
 results['escape_kept_A']=json.loads(page.evaluate("localStorage.getItem('cooking-app-draft-v1')"))['rec']['id']=='extra-synthetic-A'
 page.screenshot(path=str(out/'draft-extra-escape.png'))
 if not results['escape_dismissed']: page.get_by_role('button',name='기존 단계 유지').click()
 page.get_by_role('button',name='단계 이어서 확인하기').click();page.wait_for_url('**/result',timeout=30000)
 results['resume_after_dismiss']=page.get_by_label('1단계 이름').count()>0 or '재료 손질' in page.locator('body').inner_text()
 page.go_back(wait_until='domcontentloaded');page.get_by_role('button',name='샘플로 먼저 해 보기 ›').click();page.get_by_role('button',name='새 영상 시작').wait_for(timeout=30000);page.wait_for_timeout(700)
 page.get_by_role('button',name='새 영상 시작').dblclick(delay=30);page.wait_for_timeout(2500)
 results['double_confirm_url']=page.url;results['double_confirm_local_draft']=page.evaluate("localStorage.getItem('cooking-app-draft-v1')")
 (out/'draft-extra-human.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False));c.close();b.close()
