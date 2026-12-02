"""Render a temporary local QA copy with headless Chrome; audit JS matching.

Preview mode uses three actually completed videos and labels itself as a preview.
Final mode verifies the full 5,120 conditions; it never edits comparison.html.
"""
import argparse
from datetime import datetime,timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import zipfile
from prepare import HERE,ROOT,dump
from run import evaluate
from report import NAMES


class StatusParser(HTMLParser):
    def __init__(self):
        super().__init__();self.reading=False;self.status=None;self.value=''
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='output' and attrs.get('id')=='qa-status':
            self.reading=True;self.status=attrs.get('data-status')
    def handle_endtag(self,tag):
        if tag=='output':self.reading=False
    def handle_data(self,data):
        if self.reading:self.value+=data


QA=r'''<script>(async()=>{await document.fonts.ready;try{
let count=0,maxError=0;const {data:D,align,summary,draw}=window.benchmark;
for(const r of EXPECTED){const video=D.inputs.find(v=>v.id===r.video_id),pred=[...D.predictions[r.video_id][r.method][String(r.budget_per_minute)]].sort((a,b)=>a-b),pairs=align(pred,video.refs,r.tolerance_s),error=pairs.reduce((s,[i,j])=>s+Math.abs(video.refs[i]-pred[j]),0);if(pairs.length!==r.tp||Math.abs(error-r.matched_absolute_error_sum_s)>1e-7)throw Error('JS matching differs: '+JSON.stringify(r));maxError=Math.max(maxError,Math.abs(error-r.matched_absolute_error_sum_s));count++}
let views=0;for(const budget of [1,3,6,12])for(const tolerance of [.5,1,2,5]){document.getElementById('budget').value=String(budget);document.getElementById('tolerance').value=String(tolerance);summary();if(document.getElementById('summary').rows.length!==11)throw Error('Not ten summary rows');for(const video of D.inputs){document.getElementById('video').value=video.id;draw(true);if(document.getElementById('plot').querySelectorAll('text').length<27)throw Error('Missing timeline labels');views++}}
document.getElementById('budget').value='6';document.getElementById('tolerance').value='1';document.getElementById('video').value=D.inputs.find(v=>v.id==='4dfe8fdaf17a')?.id||D.inputs[0].id;summary();draw(true);
if(!document.fonts.check('14px Pretendard'))throw Error('Bundled Pretendard not loaded');const result={status:'passed',matching_conditions:count,control_views:views,max_error_difference:maxError,font_loaded:true,svg_methods:10};const o=document.createElement('output');o.id='qa-status';o.dataset.status='passed';o.textContent=JSON.stringify(result);document.body.appendChild(o)
}catch(e){const o=document.createElement('output');o.id='qa-status';o.dataset.status='failed';o.textContent=String(e.stack);document.body.appendChild(o)}})();</script>'''


def main(run_id,preview=False):
    run=HERE/'runs'/run_id
    frozen=json.loads((run/'protocol.json').read_text(encoding='utf-8'))
    qa_dir=ROOT.parent/'review-output'/'paper10-viewer-qa'/('preview' if preview else 'final')
    qa_dir.mkdir(parents=True,exist_ok=True)
    if preview:
        inputs=frozen['inputs'][:3]
        predictions={i['id']:json.loads((run/'per_video_predictions'/(i['id']+'.json')).read_text(encoding='utf-8'))['predictions'] for i in inputs}
    else:
        inputs=frozen['inputs']
        predictions=json.loads((run/'predictions.json').read_text(encoding='utf-8'))
    rows,aggregates,_,_=evaluate(predictions,inputs,frozen['config'])
    data=dict(inputs=[dict(id=i['id'],dish=i['dish'],duration=i['duration_s'],refs=[b['time_s'] for b in i['boundaries']],
                           ref_labels=[b['raw_label'] for b in i['boundaries']]) for i in inputs],
              predictions=predictions,aggregates=aggregates,methods=frozen['config']['baseline_methods']+frozen['config']['paper_methods'],names=NAMES)
    expected=[{k:r[k] for k in ('video_id','method','budget_per_minute','tolerance_s','tp','matched_absolute_error_sum_s')} for r in rows]
    template=(HERE/'viewer_template.html').read_text(encoding='utf-8')
    if preview:
        template=template.replace('32편','검증용 미리보기 3편').replace('419개 내부 경계','실제 저장 예측')
    html=template.replace('__BENCHMARK_DATA__',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
    checks=QA.replace('EXPECTED',json.dumps(expected,separators=(',',':')))
    page=qa_dir/'qa.html';page.write_text(html.replace('</html>',checks+'</html>'),encoding='utf-8')
    archive=Path.home()/'Downloads/Pretendard-1.3.9.zip'
    with zipfile.ZipFile(archive) as z:
        (qa_dir/'PretendardVariable.woff2').write_bytes(z.read('web/variable/woff2/PretendardVariable.woff2'))
    chrome=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    command=[str(chrome),'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',
             '--disable-background-networking','--disable-extensions','--disable-component-update',
             '--user-data-dir='+str(qa_dir/'chrome-profile'),'--force-device-scale-factor=1',
             '--window-size=1440,1900','--hide-scrollbars','--virtual-time-budget=5000',
             '--screenshot='+str(qa_dir/'comparison.png'),'--dump-dom',page.as_uri()]
    with (qa_dir/'chrome.stderr.txt').open('w',encoding='utf-8') as errors:
        proc=subprocess.run(command,stdout=subprocess.PIPE,stderr=errors,timeout=60)
    dom=proc.stdout.decode('utf-8',errors='replace')
    parser=StatusParser();parser.feed(dom)
    if proc.returncode or parser.status!='passed':
        (qa_dir/'failed-dom.html').write_text(dom,encoding='utf-8')
        raise RuntimeError('Browser QA failed: '+str(parser.status)+' '+parser.value)
    result=json.loads(parser.value)
    result.update(preview=preview,video_count=len(inputs),screenshot=str(qa_dir/'comparison.png'))
    dump(run/('viewer_preview_validation.json' if preview else 'viewer_validation.json'),result)
    if not preview:
        status=json.loads((run/'run_status.json').read_text(encoding='utf-8'))
        status.update(status='completed',viewer_validation='passed',completed_utc=datetime.now(timezone.utc).isoformat())
        dump(run/'run_status.json',status)
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--preview',action='store_true');a=p.parse_args();main(a.run_id,a.preview)
