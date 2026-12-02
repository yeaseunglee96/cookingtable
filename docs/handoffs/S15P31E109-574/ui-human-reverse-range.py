import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'reverse-range-fixture','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','postVer':'fixture'}
def video(route):
 data=(out/'fixture-10s.mp4').read_bytes();header=route.request.headers.get('range','')
 if header.startswith('bytes='):
  a,z=header[6:].split('-',1);start=int(a or 0);end=min(int(z) if z else len(data)-1,len(data)-1);route.fulfill(status=206,body=data[start:end+1],headers={'Content-Type':'video/mp4','Accept-Ranges':'bytes','Content-Range':f'bytes {start}-{end}/{len(data)}'})
 else:route.fulfill(status=200,body=data,headers={'Content-Type':'video/mp4','Accept-Ranges':'bytes'})
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);c=b.new_context(viewport={'width':360,'height':780});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s);"%json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})));c.route('**/api/**',lambda r:r.abort());c.route('**/fixture-10s.mp4',video);page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded',timeout=120000);page.wait_for_url('**/result',timeout=60000)
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click();page.get_by_role('button',name='2단계 볶기').click();page.get_by_text('현재 약 0:05.0',exact=False).wait_for(timeout=30000);page.get_by_role('button',name='시작으로 선택').click();page.get_by_role('button',name='1단계 재료 손질').click();page.get_by_text('현재 약 0:00.0',exact=False).wait_for(timeout=30000);assert page.get_by_role('button',name='끝으로 선택').is_disabled();page.get_by_role('button',name='영상 전체 선택').click();page.get_by_role('button',name='1번 구간 지우기').click();page.get_by_role('button',name='시작으로 선택').click();page.get_by_role('button',name='2단계 볶기').click();page.get_by_text('현재 약 0:05.0',exact=False).wait_for(timeout=30000);page.get_by_role('button',name='끝으로 선택').click();page.get_by_text('약 0:00.0–0:05.0',exact=True).wait_for(timeout=30000);print('earlier end disabled; whole interval replaced with 0-5 seconds via delete and reselect; synthetic video');c.close();b.close()
