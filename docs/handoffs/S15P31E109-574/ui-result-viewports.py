import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence';steps=[{'label':'재료 손질','start':0,'end':5},{'label':'볶기','start':5,'end':10}]
r={'id':'viewport-fixture','dish':'시험 요리','date':'2026-11-11','duration':10,'steps':steps,'firstSteps':steps,'train':False,'mark':False,'mime':'video/mp4','origin':'read','postVer':'fixture'}
shapes=[('iphone18pro_approx',402,874),('galaxy_s26_approx',360,780),('fold8_cover_approx',416,657),('fold8_main_approx',616,816)]
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True); results=[]
 for name,w,h in shapes:
  c=b.new_context(viewport={'width':w,'height':h});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s);"%json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})))
  c.route('**/fixture-10s.mp4',lambda route:route.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
  page.get_by_text('아쉬운 부분 알려주기',exact=True).wait_for();page.wait_for_timeout(300)
  info={'name':name,'viewport_css':[w,h],'full_confirm':page.get_by_text('모두 맞아요',exact=True).count(),'defer':page.get_by_text('지금은 판단하기 어려워요 · 마치기',exact=True).count(),'overflow':page.evaluate('document.documentElement.scrollWidth > innerWidth')}
  assert info['full_confirm']==1 and info['defer']==1 and not info['overflow'],info
  results.append(info);c.close()
 c=b.new_context(viewport={'width':416,'height':657});c.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-draft-v1',%s);"%json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18974/fixture-10s.mp4'})))
 c.route('**/fixture-10s.mp4',lambda route:route.fulfill(path=str(out/'fixture-10s.mp4'),content_type='video/mp4'));page=c.new_page();page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click();page.get_by_label('아쉬운 점').fill('접힘 전 작성한 시험 의견');page.set_viewport_size({'width':616,'height':816});page.wait_for_timeout(500)
 assert page.get_by_label('아쉬운 점').input_value()=='접힘 전 작성한 시험 의견';results.append({'name':'fold_resize_draft','from_css':[416,657],'to_css':[616,816],'input_preserved':True});c.close()
 (out/'viewports-current.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False));b.close()
