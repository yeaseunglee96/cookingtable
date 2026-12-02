"""Synthetic 641 browser regression; no DB or external requests."""
import datetime, json, os, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[3]
data={'ok':True,'uploads':[],'totals':{'videos_kept':0,'videos_all':0}}
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'tools/admin_dashboard'),**kw)
 def do_GET(self):
  if self.path.startswith('/live/uploads.json'):
   body=json.dumps(data).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  else:super().do_GET()
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
now=datetime.datetime.now(datetime.timezone.utc)
cases=[('missing',None,'stale','수집 시각을 확인할 수 없습니다'),('empty','','stale','수집 시각을 확인할 수 없습니다'),('invalid','not-a-date','stale','수집 시각을 확인할 수 없습니다'),('rollover','2026-02-30T00:00:00Z','stale','수집 시각을 확인할 수 없습니다'),('no-zone','2026-11-12T00:00:00','stale','수집 시각을 확인할 수 없습니다'),('future',(now+datetime.timedelta(minutes=10)).isoformat(),'stale','수집 시각이 미래입니다'),('old',(now-datetime.timedelta(minutes=2)).isoformat(),'stale','수집기가 멈췄는지'),('current',None,'on','실시간')]
results={}
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1280,'height':900})
  for name,value,cls,expected in cases:
   data.pop('generated_at',None)
   if name=='current':data['generated_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
   elif value is not None:data['generated_at']=value
   page.goto('http://127.0.0.1:%d/uploads.html'%server.server_port);page.wait_for_function("document.querySelector('#liveText').innerText !== '불러오는 중'")
   status=page.locator('#liveText').inner_text();actual=page.locator('#dot').get_attribute('class');assert expected in status and actual=='dot '+cls,(name,status,actual)
   results[name]={'dot':cls,'label':status}
   if name=='future' and os.environ.get('UPLOADS_QA_EVIDENCE_DIR'):
    out=Path(os.environ['UPLOADS_QA_EVIDENCE_DIR']);out.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(out/'qa641-future.png'))
  data.update(ok=False,error='합성 수집 실패',generated_at='broken');page.reload();page.wait_for_function("document.querySelector('#liveText').innerText.includes('수집 실패')")
  assert page.locator('#dot').get_attribute('class')=='dot err';results['collector_error']='err';browser.close()
 print(json.dumps(results,ensure_ascii=False))
finally:server.shutdown();server.server_close()
