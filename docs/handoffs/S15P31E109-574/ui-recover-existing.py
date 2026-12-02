import json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path('docs/handoffs/S15P31E109-574/evidence/recovery-409.json')
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True);page=b.new_page(viewport={'width':360,'height':780});seen=[]
 page.on('response',lambda r:seen.append({'method':r.request.method,'path':r.url.split('/api/app/v1')[-1],'status':r.status}) if '/api/app/v1/' in r.url else None)
 page.goto('http://localhost:18977/app/',wait_until='domcontentloaded');page.wait_for_url('**/result',timeout=30000)
 page.get_by_text('아쉬운 부분 알려주기',exact=True).click();page.get_by_label('아쉬운 점').fill('다른 브라우저 재연결 시험');page.get_by_text('의견 담기',exact=True).click();page.get_by_text('의견과 선택한 요청이 서버에 접수됐어요. 다시 나누기 완료는 아니에요.',exact=True).wait_for(timeout=30000)
 out.write_text(json.dumps(seen,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(seen,ensure_ascii=False));b.close()
