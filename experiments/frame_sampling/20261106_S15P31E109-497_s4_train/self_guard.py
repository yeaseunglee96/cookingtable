"""실행 중에만 주입된 키로 자기 Pod 인증과 종료를 수행한다. 키와 응답 본문은 기록하지 않는다."""
import os,time,json,urllib.request,urllib.error
from pathlib import Path
root=Path(os.environ['S4_ROOT']);out=root/'out';out.mkdir(parents=True,exist_ok=True)
def call(method):
 request=urllib.request.Request('https://api.runpod.io/v2/pods/'+os.environ['RUNPOD_POD_ID'],method=method,headers={'Authorization':'Bearer '+os.environ['RUNPOD_API_KEY']})
 try:
  with urllib.request.urlopen(request,timeout=15) as response:return response.status
 except urllib.error.HTTPError as e:return e.code
status=call('GET');(out/'self_auth.json').write_text(json.dumps({'http_status':status,'authenticated':status==200}))
if status!=200:(root/'AUTH_FAILED').write_text('1');raise SystemExit(1)
started=time.monotonic()
while time.monotonic()-started<int(os.environ['LIMIT_SECONDS'])-30:
 if (root/'EXIT_CODE').exists():break
 time.sleep(5)
(out/'self_delete_attempt.json').write_text(json.dumps({'attempted':True,'elapsed_s':time.monotonic()-started}));os.sync();call('DELETE')
