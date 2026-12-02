"""가상 정책 전용 루프백 서버. 개인 정보와 외부 통신을 사용하지 않는다."""
import json,mimetypes
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
root=Path(__file__).resolve().parents[4]/'apps/cooking_app/dist-native/qa-paper-web-v3'
flag=Path(__file__).with_name('fixture-active.tmp'); counts={}
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,status,data,content='application/json'):
  self.send_response(status);self.send_header('Content-Type',content);self.send_header('Cache-Control','no-store');self.send_header('Content-Security-Policy',"default-src 'self' data: blob:; connect-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:");self.end_headers();self.wfile.write(data)
 def do_POST(self):
  counts['POST '+urlsplit(self.path).path]=counts.get('POST '+urlsplit(self.path).path,0)+1;self.reply(403,b'{}')
 def do_GET(self):
  u=urlsplit(self.path);path=u.path
  if path=='/fixture/counts':return self.reply(200,json.dumps(counts).encode())
  if path.startswith('/api/'):
   counts['GET '+path]=counts.get('GET '+path,0)+1
   if path=='/api/app/v1/rewards/paper-test-policy':
    p={'active':True,'campaign_id':'paper-fixture','consent_evidence_basis':'paper_recruitment','effective_consents':True,'individual_confirmation':'unknown','training_export':False,'retention':'indefinite','ends_at':(datetime.now(timezone.utc)+timedelta(seconds=20)).isoformat() if flag.read_text().strip()=='short' else '2026-11-18T14:59:59Z'} if flag.exists() else {'active':False,'campaign_id':'paper-fixture'}
    return self.reply(200,json.dumps(p).encode())
   return self.reply(404,b'{}')
  rel=path.removeprefix('/app/'); f=(root/rel).resolve()
  if not f.is_relative_to(root.resolve()):return self.reply(403,b'')
  if not f.is_file():f=root/'index.html'
  self.reply(200,f.read_bytes(),mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
print('FIXTURE_PORT=19227',flush=True)
ThreadingHTTPServer(('127.0.0.1',19227),Handler).serve_forever()
