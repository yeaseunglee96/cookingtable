# Local QA fixture only: seeded sample is not an AI run or production service.
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
import urllib.request,urllib.error,json,mimetypes
ROOT=Path(__file__).resolve().parents[3]
DIST=ROOT/'apps/cooking_app/dist'; VIDEO=ROOT/'apps/cooking_app/assets/feed/07562391.mp4'
r={'id': 'review-sample-fixture', 'dish': '불고기', 'date': '2026-11-11', 'duration': 258.3, 'steps': [{'label': '기름 데우기', 'start': 0, 'end': 35}, {'label': '양파 볶기', 'start': 35, 'end': 50.2}, {'label': '양파·마늘 볶기', 'start': 50.2, 'end': 79.1}, {'label': '그대로 익히기', 'start': 79.1, 'end': 127}, {'label': '소고기·채소 볶기', 'start': 127, 'end': 238.954}, {'label': '그대로 익히기', 'start': 239, 'end': 258.3}], 'firstSteps': [{'label': '기름 데우기', 'start': 0, 'end': 35}, {'label': '양파 볶기', 'start': 35, 'end': 50.2}, {'label': '양파·마늘 볶기', 'start': 50.2, 'end': 79.1}, {'label': '그대로 익히기', 'start': 79.1, 'end': 127}, {'label': '소고기·채소 볶기', 'start': 127, 'end': 238.954}, {'label': '그대로 익히기', 'start': 239, 'end': 258.3}], 'train': False, 'mark': False, 'mime': 'video/mp4', 'origin': 'read', 'readId': '00000000-0000-4000-8000-000000000583', 'postVer': 'fixture'}
c={'enabled':True,'base':'http://localhost:18977/api/app/v1','ownerId':'review-fixture','nickname':'시험','registered':True}
script="<script>if(!sessionStorage.fixtureInit){sessionStorage.fixtureInit='1';localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-draft-v1',%s)}</script>"%(json.dumps(json.dumps(c)),json.dumps(json.dumps({'rec':r,'uri':'http://localhost:18977/fixture-10s.mp4'})))
class H(SimpleHTTPRequestHandler):
 def do_GET(self):
  if self.path.startswith('/api/'):return self.proxy()
  if self.path.startswith('/fixture-10s.mp4'):
   data=VIDEO.read_bytes(); h=self.headers.get('Range'); start=0;end=len(data)-1
   if h and h.startswith('bytes='):
    a,b=h[6:].split('-',1);start=int(a or 0);end=min(int(b) if b else end,end);self.send_response(206);self.send_header('Content-Range',f'bytes {start}-{end}/{len(data)}')
   else:self.send_response(200)
   self.send_header('Content-Type','video/mp4');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1));self.end_headers();self.wfile.write(data[start:end+1]);return
  rel=self.path.split('?',1)[0].removeprefix('/app/').lstrip('/')
  f=DIST/rel
  if not f.is_file():
   data=(DIST/'index.html').read_text(encoding='utf-8').replace('<head>','<head>'+script).encode();ct='text/html; charset=utf-8'
  else:data=f.read_bytes();ct=mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
  self.send_response(200);self.send_header('Content-Type',ct);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_POST(self):self.proxy()
 def proxy(self):
  body=self.rfile.read(int(self.headers.get('Content-Length','0'))) if self.command=='POST' else None
  req=urllib.request.Request('http://127.0.0.1:18975'+self.path,data=body,method=self.command,headers={k:v for k,v in self.headers.items() if k.lower() in ('content-type','x-owner-id','authorization')})
  try:resp=urllib.request.urlopen(req,timeout=15)
  except urllib.error.HTTPError as e:resp=e
  except Exception:self.send_error(503);return
  data=resp.read();self.send_response(resp.status);self.send_header('Content-Type',resp.headers.get('Content-Type','application/json'));self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
ThreadingHTTPServer(('127.0.0.1',18977),H).serve_forever()
