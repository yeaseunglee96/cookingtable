import json, copy, pathlib, time
from playwright.sync_api import sync_playwright

ROOT=pathlib.Path(__file__).parent; results={}; RID='fixture-record-A'
rec={'id':RID,'dish':'합성 요리 이전 이름','date':'2026-11-12','duration':10,'steps':[{'label':'재료 손질','start':0,'end':10}],'train':False,'mark':False,'mime':'video/mp4'}
cfg={'enabled':True,'base':'http://localhost:18980/api/app/v1','ownerId':'fixture-owner','nickname':'시험','registered':True}
def storage(pending=False):return {'records':[copy.deepcopy(rec)],'points':0,'markDefault':True,'badges':[],'missions':[],'remind':{'on':False,'hour':18},'pending':[{'id':RID,'tries':0}] if pending else [],'deleted':[],'deleting':[]}
def init(ctx,data):ctx.add_init_script("localStorage.setItem('recipick-onboarded','1');localStorage.setItem('cooking-app-service',%s);localStorage.setItem('cooking-app-v1',%s)"%(json.dumps(json.dumps(cfg)),json.dumps(json.dumps(data))))
def data(page):return json.loads(page.evaluate("localStorage.getItem('cooking-app-v1')"))
with sync_playwright() as p:
 b=p.chromium.launch(channel='msedge',headless=True)
 gone=[];calls=[]
 def route(x):
  url=x.request.url; method=x.request.method
  if not url.startswith('http://localhost:18980/'):return x.abort()
  if '/api/' not in url:return x.continue_()
  calls.append([method,url.split('/api/app/v1')[-1]])
  if url.endswith('/api/app/v1/records') and method=='GET':return x.fulfill(status=200,json={'records':[],'deleted':gone})
  if url.endswith('/api/app/v1/me'):return x.fulfill(status=200,json={'points':0,'badges':[]})
  if url.endswith('/records/'+RID) and method=='DELETE':gone.append(RID);return x.fulfill(status=204)
  return x.abort()
 a=b.new_context(viewport={'width':360,'height':780});init(a,storage());a.route('**/*',route);page=a.new_page();page.goto('http://localhost:18980/card?id='+RID,wait_until='domcontentloaded',timeout=120000)
 page.get_by_role('button',name='이 기록 지우기').click(timeout=60000);page.get_by_role('button',name='지우기',exact=True).click(timeout=10000)
 page.wait_for_function("JSON.parse(localStorage.getItem('cooking-app-v1')).deleted.includes('fixture-record-A')",timeout=30000)
 page.wait_for_timeout(1000);results['A_deleted_local']=RID in data(page)['deleted'];results['A_delete_http']=any(x[0]=='DELETE' and x[1]=='/records/'+RID for x in calls);assert results['A_delete_http']
 bb=b.new_context(viewport={'width':360,'height':780});init(bb,storage());bb.route('**/*',route);page2=bb.new_page();page2.goto('http://localhost:18980/me',wait_until='domcontentloaded',timeout=120000)
 page2.wait_for_function("!JSON.parse(localStorage.getItem('cooking-app-v1')).records.some(x=>x.id==='fixture-record-A')",timeout=30000)
 results['B_deleted_after_restore']=RID in data(page2)['deleted'] and not data(page2)['records'];page2.screenshot(path=str(ROOT/'delete-B.png'));print('delete',json.dumps(results,ensure_ascii=False),flush=True);a.close();bb.close()
 # Keep the first synthetic PUT pending while the user changes the saved name.
 pending=[];sent=[];writes=[]
 def route2(x):
  url=x.request.url;method=x.request.method
  if not url.startswith('http://localhost:18980/'):return x.abort()
  if '/api/' not in url:return x.continue_()
  path=url.split('/api/app/v1')[-1]
  if path=='/records' and method=='GET':return x.fulfill(status=200,json={'records':[],'deleted':[]})
  if path=='/me':return x.fulfill(status=200,json={'points':0,'badges':[]})
  if path=='/records/'+RID and method=='PUT':
   body=x.request.post_data_json;sent.append(body['dish'])
   if len(sent)==1:pending.append(x);return
   writes.append(body['dish']);return x.fulfill(status=200,json={'awarded':[]})
  if path=='/records/'+RID+'/steps':return x.fulfill(status=200,json={'revision':1,'awarded':[]})
  if path=='/records/'+RID+'/consent':return x.fulfill(status=200,json={})
  return x.abort()
 cc=b.new_context(viewport={'width':360,'height':780});init(cc,storage(True));cc.route('**/*',route2);pg=cc.new_page();pg.goto('http://localhost:18980/card?id='+RID,wait_until='domcontentloaded',timeout=120000)
 pg.get_by_role('button',name='요리 이름 바꾸기').click(timeout=60000);pg.get_by_role('textbox',name='요리 이름').fill('합성 요리 새 이름');pg.get_by_role('button',name='저장',exact=True).click();pg.wait_for_function("JSON.parse(localStorage.getItem('cooking-app-v1')).records[0].dish==='합성 요리 새 이름'",timeout=30000)
 assert len(pending)==1,('first PUT not held',sent);pending[0].fulfill(status=200,json={'awarded':[]});pg.wait_for_timeout(4000)
 results['name_put_sequence']=sent;results['name_retry_observed']=len(sent)>=2 and sent[0]=='합성 요리 이전 이름' and sent[-1]=='합성 요리 새 이름';results['server_simulated_value']=writes[-1] if writes else None;pg.screenshot(path=str(ROOT/'name-after.png'));print('name',json.dumps(results,ensure_ascii=False),flush=True);cc.close();b.close()
 (ROOT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
