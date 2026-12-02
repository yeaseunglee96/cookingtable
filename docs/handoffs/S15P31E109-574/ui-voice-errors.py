import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright

out=Path(__file__).parent/'evidence'
result={'case':'636','source':'4b9e4838c3','environment':'Edge 360x780, isolated contexts, synthetic fixtures, no external API','invalid_sha256':'01c983482c1d04b1d8de9ec6f5f09d66303f207362e70f6e44ca8bb7bd8ee651'}
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 c=b.new_context(viewport={'width':360,'height':780});c.route('**/api/**',lambda r:r.abort());page=c.new_page();page.goto('http://localhost:18974/myvoice',wait_until='domcontentloaded',timeout=120000)
 page.get_by_text('로그인하고 서버에 연결해야 쓸 수 있어요.').wait_for(timeout=60000)
 result['disabled_shows_connection_guidance']=True;result['disabled_upload_button_count']=page.get_by_role('button',name='내 목소리 올리기').count();page.screenshot(path=str(out/'voice-disabled.png'));c.close()
 c=b.new_context(viewport={'width':360,'height':780});cfg={'enabled':True,'base':'http://localhost:18974/api/app/v1','ownerId':'synthetic-only','nickname':'시험','registered':True};c.add_init_script("localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)))
 requests=[]
 def route(r):
  requests.append({'method':r.request.method,'url':r.request.url.split('?')[0]})
  if r.request.url.endswith('/publish/voice/mine') and r.request.method=='GET':r.fulfill(status=200,content_type='application/json',body=json.dumps({'registered':False,'worker_online':False,'consent_text':'시험 동의 안내','prompt_text':'시험 문장'}))
  else:r.abort()
 c.route('**/api/**',route);page=c.new_page();page.goto('http://localhost:18974/myvoice',wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='녹음 파일 고르기').wait_for(timeout=60000)
 with page.expect_file_chooser() as ch:page.get_by_role('button',name='녹음 파일 고르기').click()
 ch.value.set_files([]);page.wait_for_timeout(300)
 result['cancel_kept_no_selection']=page.get_by_role('button',name='녹음 파일 고르기').count()==1
 result['cancel_upload_disabled']=page.get_by_role('button',name='내 목소리 올리기').is_disabled()
 result['reopen_after_simulated_cancel']='first run: no filechooser within 30s; cause not established'
 c.close();c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('cooking-app-service',%s)"%json.dumps(json.dumps(cfg)));c.route('**/api/**',route);page=c.new_page();page.goto('http://localhost:18974/myvoice',wait_until='domcontentloaded',timeout=120000)
 with page.expect_file_chooser() as ch:page.get_by_role('button',name='녹음 파일 고르기').click()
 ch.value.set_files(str(Path(os.environ['TEMP'])/'robotable-qa636-not-audio.txt'))
 page.get_by_text('녹음 파일(m4a, mp3, wav 등)을 골라 주세요').wait_for(timeout=15000)
 result['invalid_shows_error']=True;result['invalid_upload_disabled']=page.get_by_role('button',name='내 목소리 올리기').is_disabled();result['put_requests']=[x for x in requests if x['method']=='PUT'];page.screenshot(path=str(out/'voice-invalid.png'))
 (out/'voice-errors.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False));c.close();b.close()
