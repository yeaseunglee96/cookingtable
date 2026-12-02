"""Synthetic 640 regression; optional isolated DB inputs are supplied by environment."""
import importlib.util, json, os, threading, datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('collector', ROOT/'tools/upload_monitor/collect_uploads.py')
collector = importlib.util.module_from_spec(spec); spec.loader.exec_module(collector)
target = '00000000-0000-4000-8000-000000000002'
synthetic_app = {'videos':[{'upload_id':target, 'record':{'dish':'합성 요리'}}]}
merged = collector.merge([], synthetic_app)
assert merged[0]['service_lookup'] == 'recent_window_unmatched' and merged[0]['missing_in_service'] is True
assert collector.merge([], {'videos':[]}) == []
matched = collector.merge([{'upload_id':target}], synthetic_app)
assert matched[0]['app']['upload_id'] == target and 'service_lookup' not in matched[0]
if os.environ.get('UPLOADS_QA_ISOLATED') == '1':
 data=collector.collect(); row=next(x for x in data['uploads'] if x['upload_id']==target)
 assert data['sessions_shown']==12 and row['service_lookup']=='recent_window_unmatched'
 actual=collector.psql(collector.SVC_DB,"SELECT json_build_object('count',count(*)) FROM robotable_service.upload_session WHERE id = :'id'::uuid;",id=target)
 assert actual['count']==1
else: data={'ok':True,'uploads':merged,'totals':{'videos_kept':1,'videos_all':1},'sessions_shown':12}
data['generated_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'tools/admin_dashboard'),**kw)
 def do_GET(self):
  if self.path.startswith('/live/uploads.json'):
   body=json.dumps(data,ensure_ascii=False).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  else:super().do_GET()
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1280,'height':900})
  page.goto('http://127.0.0.1:%d/uploads.html'%server.server_port);page.wait_for_function("document.querySelector('#list').innerText.includes('최근 조회 범위 미확인')")
  body=page.locator('#list').inner_text();assert '영상 서버에 없음' not in body
  assert page.locator('#list .pill.w').count()>=1
  assert '앱 DB에서 보관 중으로 표시된 영상' in page.locator('#totals').inner_text()
  # Make the unmatched row the latest card and test legacy-only input as well.
  row=next(x for x in data['uploads'] if x['upload_id']==target);legacy={k:v for k,v in row.items() if k!='service_lookup'}
  data['uploads']=[legacy];page.reload();page.wait_for_function("document.querySelector('#latest').innerText.includes('서버 전체에 존재하는지는 확인하지 않았습니다')")
  assert page.locator('#latest .card.wait').count()==1
  if os.environ.get('UPLOADS_QA_EVIDENCE_DIR'):
   out=Path(os.environ['UPLOADS_QA_EVIDENCE_DIR']);out.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(out/'qa640-window.png'))
  print(json.dumps({'case':'640','isolated_db':os.environ.get('UPLOADS_QA_ISOLATED')=='1','service_target_exists':actual['count'] if os.environ.get('UPLOADS_QA_ISOLATED')=='1' else None,'recent_12_target':0 if os.environ.get('UPLOADS_QA_ISOLATED')=='1' else None,'new_and_legacy_unmatched':'unknown','matched_and_empty':'ok','ui_card_and_list':'wait','summary':'app_db'},ensure_ascii=False));browser.close()
finally:server.shutdown();server.server_close()
