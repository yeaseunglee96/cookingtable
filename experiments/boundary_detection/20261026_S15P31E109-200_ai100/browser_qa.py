"""Headless report QA with exact mobile viewport, using an isolated temp profile."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.request
import websocket
import argparse
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread

H=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--output',default='browser_verification.json');parser.add_argument('files',nargs='*');options=parser.parse_args()
chrome=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
checks=[]; counter=0
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(H)))
Thread(target=server.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory(prefix='ai100-browser-') as tmp:
    profile=Path(tmp).resolve()
    assert profile.parent==Path(tempfile.gettempdir()).resolve()
    p=subprocess.Popen([str(chrome),'--headless','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port=0',
                       '--remote-allow-origins=*','--user-data-dir='+str(profile),'about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    ws=None
    try:
        for _ in range(100):
            if (profile/'DevToolsActivePort').exists():break
            time.sleep(.1)
        port=(profile/'DevToolsActivePort').read_text().splitlines()[0]
        tabs=json.load(urllib.request.urlopen('http://127.0.0.1:'+port+'/json/list'))
        ws=websocket.create_connection(tabs[0]['webSocketDebuggerUrl'],timeout=10)
        def call(method,params=None):
            global counter
            counter+=1;n=counter;ws.send(json.dumps({'id':n,'method':method,'params':params or {}}))
            while True:
                r=json.loads(ws.recv())
                if r.get('id')==n:
                    assert 'error' not in r,r
                    return r.get('result',{})
        def evaluate(expression):
            result=call('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True})
            assert 'exceptionDetails' not in result, result
            return result['result'].get('value')
        call('Page.enable')
        call('Page.addScriptToEvaluateOnNewDocument',{'source':"window.qaErrors=[];window.addEventListener('error',e=>window.qaErrors.push(e.message));"})
        for filename in (options.files or ('report.html','method_report.html')):
            for width in (1440,430):
                call('Emulation.setDeviceMetricsOverride',{'width':width,'height':1100,'deviceScaleFactor':1,'mobile':False})
                call('Emulation.setEmulatedMedia',{'features':[{'name':'prefers-reduced-motion','value':'reduce'}]})
                frame=call('Page.getFrameTree')['frameTree']['frame']['id']
                markup=(H/filename).read_text('utf-8').replace('<head>','<head><base href="http://127.0.0.1:'+str(server.server_port)+'/">',1)
                call('Page.setDocumentContent',{'frameId':frame,'html':markup})
                for _ in range(100):
                    if evaluate("document.readyState==='complete' && !!document.querySelector('.paper-body')"):break
                    time.sleep(.05)
                evaluate('document.fonts.ready.then(()=>true)')
                loaded=evaluate("Promise.all([...document.images].map(i=>i.complete?Promise.resolve(i.naturalWidth>0):new Promise(r=>{i.onload=()=>r(true);i.onerror=()=>r(false)})))")
                assert all(loaded),loaded
                evaluate("window.qaErrors=[];if(!document.querySelector('.motion-controls')){[...document.scripts].forEach(s=>{if(!s.src)(0,eval)(s.textContent)})}")
                assert evaluate("!!document.querySelector('.paper-body')"),evaluate("({url:location.href,title:document.title,body:document.body.innerText.slice(0,300)})")
                v=evaluate("({width:innerWidth,clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,bodyColumns:getComputedStyle(document.querySelector('.paper-body')).columnCount,font:getComputedStyle(document.body).fontFamily,fontReady:document.fonts.check('16px Pretendard'),heroOverflow:getComputedStyle(document.querySelector('.paper-hero')).overflowX,status:document.querySelector('[role=status]').textContent,buttons:[...document.querySelectorAll('.motion-controls button')].map(x=>x.textContent),errors:window.qaErrors})")
                assert v['fontReady'] and 'Pretendard' in v['font'] and v['errors']==[]
                assert v['scrollWidth']<=v['clientWidth']+1,v
                assert v['bodyColumns']==('1' if width==430 else '2'),v
                assert v['buttons'][0]=='재생',v # reduced motion starts paused
                evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='다음 단계').click()")
                v['nextStepStatus']=evaluate("document.querySelector('[role=status]').textContent")
                assert v['nextStepStatus'].startswith('2 / 4'),v
                evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='이전 단계').click()")
                evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='재생').click()")
                assert evaluate("[...document.querySelectorAll('.motion-controls button')][0].textContent")=='일시정지'
                evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='일시정지').click()")
                v['toggleControls']='PASS'
                call('Emulation.setEmulatedMedia',{'media':'print'})
                v['printControlsDisplay']=evaluate("getComputedStyle(document.querySelector('.motion-controls')).display")
                assert v['printControlsDisplay']=='none'
                call('Emulation.setEmulatedMedia',{'media':'screen','features':[{'name':'prefers-reduced-motion','value':'reduce'}]})
                checks.append({'file':filename,'viewport':width,'checks':v})
        (H/options.output).write_text(json.dumps({'status':'PASS','checks':checks,'scope':'generated HTML injected into isolated headless document with local relative-asset base and inline renderer scripts explicitly evaluated; exact desktop/mobile DOM, embedded font/images, controls, reduced-motion, print, no whole-page overflow',
            'limitations':['native navigation/screenshot previously failed in Task193; neither retested here','AI100 DOM checks only; no AI100 screenshot captured or visually inspected in this receipt','does not validate native browser navigation or external links']},ensure_ascii=False,indent=2),encoding='utf-8')
        print('BROWSER_QA_PASS',len(checks))
        call('Browser.close')
    finally:
        if ws:ws.close()
        server.shutdown();server.server_close()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=5)
