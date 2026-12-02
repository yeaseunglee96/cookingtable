import json,os,pathlib,subprocess,sys,time,datetime
from playwright.sync_api import sync_playwright
r=pathlib.Path(os.environ['TEMP'])/'robotable-572-isolated-8f58485'; live=r/'tools/admin_dashboard/live/uploads.json'; data=json.loads((r/'uploads.json').read_text(encoding='utf-8')); results={}; failures=[]
def put(v):live.write_text(json.dumps(v,ensure_ascii=False),encoding='utf-8')
def byid(n):return next(x for x in data['uploads'] if int(x['upload_id'].split('-')[-1])==n)
env=os.environ.copy();env.update(PGHOST='127.0.0.1',PGPORT='55472',PGUSER='upload572_monitor',PGCLIENTENCODING='UTF8',PYTHONUTF8='1',UPLOADS_APP_DB='upload572_app_fixture',UPLOADS_SERVICE_DB='upload572_service_fixture',PATH=str(pathlib.Path(os.environ['TEMP'])/'review-pg-tools-573/pgsql/bin')+os.pathsep+env['PATH'])
collector=None
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=r'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless=True)
 page=browser.new_page(viewport={'width':1280,'height':900})
 try:
  for n,word in [(1,'영상을 받는 중입니다'),(2,'영상이 서버 DB에 잘 저장됐습니다'),(3,'확인이 필요한 항목이 있습니다'),(4,'동의가 꺼져 있습니다'),(5,'지움'),(6,'앱 DB에는 있는데 영상 서버의 최근 업로드에 없습니다')]:
   d=dict(data);d['uploads']=[byid(n)]+[x for x in data['uploads'] if x['upload_id']!=byid(n)['upload_id']];d['generated_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();put(d)
   page.goto('http://127.0.0.1:18772/uploads.html',wait_until='domcontentloaded');page.wait_for_function("document.querySelector('#latest').innerText.length>0",timeout=10000)
   body=page.locator('#latest').inner_text(); ok=word in body; results['case_'+str(n)]={'expected':word,'observed':ok};
   if not ok:failures.append('case_'+str(n))
  put(data);page.goto('http://127.0.0.1:18772/uploads.html');page.wait_for_function("document.querySelector('#list').innerText.includes('1/2')",timeout=10000)
  collector=subprocess.Popen([sys.executable,str(r/'tools/upload_monitor/collect_uploads.py'),'serve','--every','5','--out',str(live)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  time.sleep(1)
  writer=env.copy();writer['PGUSER']='postgres';psql=str(pathlib.Path(os.environ['TEMP'])/'review-pg-tools-573/pgsql/bin/psql.exe'); sql="INSERT INTO robotable_service.upload_part(upload_id,part_index,offset_bytes,size_bytes,sha256) VALUES ('00000000-0000-4000-8000-000000000001',1,50,50,'"+'1'*64+"');"
  q=subprocess.run([psql,'-X','-q','-v','ON_ERROR_STOP=1','-d','upload572_service_fixture','-c',sql],env=writer,capture_output=True,text=True);assert q.returncode==0
  t=time.monotonic(); seen=None
  while time.monotonic()-t<15:
   try:
    j=json.loads(live.read_text(encoding='utf-8'));u=next(x for x in j['uploads'] if x['upload_id'].endswith('000000000001'))
    if u['parts']['received']==2:seen=time.monotonic();break
   except (OSError,ValueError,KeyError,StopIteration,TypeError):pass
   time.sleep(.05)
  if seen is None:failures.append('collector_refresh');results['collector_refresh']=None
  else:
   results['collector_refresh_ms']=round((seen-t)*1000);page.wait_for_function("!document.querySelector('#list').innerText.includes('1/2')",timeout=12000);results['screen_refresh_ms']=round((time.monotonic()-t)*1000)
  collector.terminate();collector.wait(timeout=10);collector=None
  broken=env.copy();broken['UPLOADS_SERVICE_DB']='upload572_missing_fixture';q=subprocess.run([sys.executable,str(r/'tools/upload_monitor/collect_uploads.py'),'once','--out',str(live)],env=broken,capture_output=True,text=True,encoding='utf-8',errors='replace');page.wait_for_function("document.querySelector('#liveText').innerText.includes('수집 실패')",timeout=10000)
  results['db_error_exit']=q.returncode;results['db_error_visible']='수집 실패' in page.locator('#liveText').inner_text();results['prior_cards_remain']=bool(page.locator('#list').inner_text());page.screenshot(path=str(r/'ui-error.png'))
  old=dict(data);old['generated_at']=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=90)).isoformat();put(old);page.wait_for_function("document.querySelector('#liveText').innerText.includes('수집기가 멈췄는지')",timeout=10000);results['stale_visible']=True;page.screenshot(path=str(r/'ui-stale.png'))
 finally:
  if collector is not None:collector.terminate();collector.wait(timeout=10)
  browser.close()
results['failures']=failures;(r/'ui-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(results,ensure_ascii=False))
if failures:raise SystemExit(1)
