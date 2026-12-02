import json,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(__file__).parent/'evidence'/'file-validation.json';td=Path(tempfile.gettempdir());cases=[('not-video.json',b'{"test":true}','application/json'),('fake-video.mp4',b'not a video','video/mp4')]
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);results=[]
 for name,data,mime in cases:
  path=td/name;path.write_bytes(data);page=b.new_page(viewport={'width':360,'height':780});page.route('**/api/**',lambda route:route.abort())
  page.goto('http://localhost:18974/',wait_until='domcontentloaded');page.get_by_text('화면을 눌러 시작하세요').click();page.get_by_text('건너뛰기',exact=True).click();page.get_by_text('로그인 없이 둘러볼게요').click()
  with page.expect_file_chooser() as chooser:page.get_by_text('찍어 둔 영상 고르기',exact=False).first.click()
  chooser.value.set_files({'name':name,'mimeType':mime,'buffer':data}); observations=[]
  for delay in [200,800,2000]:
   page.wait_for_timeout(delay);observations.append(page.locator('body').inner_text()[-1200:])
  results.append({'case':name,'url':page.url,'observations':observations});page.close()
 out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False));b.close()
