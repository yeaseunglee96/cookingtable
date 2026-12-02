"""Publish suppression-only evidence on the existing task branch; no merge."""
import csv
import io
import json
import os
import subprocess
import sys
import urllib.request
import benchmark20 as b
import continuation_runner as cr
from types import SimpleNamespace
s=SimpleNamespace(OUT=cr.ROOT)

def command(args):
    r=subprocess.run(args,cwd=b.REPO,capture_output=True,
      env=dict(os.environ,AXMAP_AGENT='context-rules-193',AXMAP_SESSION='context-rules-until1740-20261027',PYTHONIOENCODING='utf-8'))
    def decode(v):
        try:return v.decode('utf8')
        except UnicodeDecodeError:return v.decode('cp949',errors='replace')
    if r.returncode:raise RuntimeError(decode(r.stdout)[-1500:]+decode(r.stderr)[-1500:])
    return decode(r.stdout)

if __name__=='__main__':
    for script in ('verify_until1740.py','report_until1740.py','make_reading20.py'):
        command([sys.executable,str(b.HERE/script)])
    report=b.HERE/'report/until1740.md'
    command(['node','tools/reports/md_report/check.js',str(report),'--strict'])
    command(['node','tools/reports/md_report/build.js',str(report),'--html'])
    origin='http://127.0.0.1:18766/api/code-reading/v1/walkthroughs/S15P31E109-193'
    lesson=json.load(urllib.request.urlopen(origin))
    for source in lesson['sources']:assert urllib.request.urlopen(origin+'/sources/'+source).status==200
    b.write(s.OUT/'code-reader-verification.json',{'snapshot_digest':lesson['snapshot']['digest'],
      'source_count':len(lesson['sources']),'http_status':200,'visual_browser_review':False})
    html=report.with_suffix('.html');shot=b.REPO/'.axmap/until1740-report-qa.png'
    rendered=subprocess.run([r'C:/Program Files/Google/Chrome/Application/chrome.exe','--headless=new','--disable-gpu',
      '--no-first-run','--disable-extensions','--hide-scrollbars','--virtual-time-budget=1500','--window-size=1440,1100',
      '--user-data-dir='+str(b.REPO/'.axmap/until1740-report-profile'),'--screenshot='+str(shot),html.as_uri()],capture_output=True,timeout=35)
    assert rendered.returncode==0 and shot.exists()
    b.write(s.OUT/'report-render.json',{'html_sha256':b.sha(html),'chrome_exit':0,'screenshot_exists':True,
      'strict_errors':0,'strict_warnings':0,'human_review':False})
    summary=b.read(s.OUT/'checkpoint-summary.json')
    description=(b.HERE/'MR_until1740.template.md').read_text('utf8').format(**summary,pending_count=len(summary['pending_or_rejected_requests']))
    (b.HERE/'MR.md').write_bytes(description.encode('utf8'))
    index=b.REPO/'experiments/index.csv';lines=index.read_bytes().decode('utf8').splitlines(keepends=True)
    for i,line in enumerate(lines):
        if not line.startswith(b.HERE.name+','):continue
        fields=next(csv.reader([line]));fields[5]='deadline1740_closed_partial' if summary['cutoff_reached'] else 'deadline1740_checkpoint'
        fields[-1]=f"Task193;until1740 checkpoint;additional {summary['completed_originals']}originals {summary['validated_core_images']}images;unreviewed AI;pending {len(summary['pending_or_rejected_requests'])};prior20+bench preserved"
        fields=[f.replace('/report/suppression20.html','/report/until1740.html') for f in fields]
        stream=io.StringIO(newline='');csv.writer(stream,lineterminator='\r\n' if line.endswith('\r\n') else '\n').writerow(fields);lines[i]=stream.getvalue()
    index.write_bytes(''.join(lines).encode('utf8'))
    scoped=[b.HERE.relative_to(b.REPO).as_posix(),'experiments/index.csv','tools/code_reader/lessons/S15P31E109-193.json']
    command(['git','add','--',*scoped]);staged=command(['git','diff','--cached','--name-only']).splitlines()
    assert staged and all(any(p==x or p.startswith(x+'/') for x in scoped) for p in staged)
    command(['git','diff','--cached','--check'])
    for path in staged:
        if path.endswith('.json'):json.loads(command(['git','show',':'+path]))
    command(['git','commit','--quiet','-m','[S15P31E109-193] 17시40분 마감 판독 회수와 재개 기록 공유'])
    command(['git','push','origin','HEAD:exp/S15P31E109-193-context-rules-pilot',
      '-o','merge_request.title=Draft: S15P31E109-193: bounded AI100 labeling until1740',
      '-o','merge_request.description='+description.replace('\n','\\n')])
    head=command(['git','rev-parse','HEAD']).strip()
    assert command(['git','ls-remote','origin','refs/heads/exp/S15P31E109-193-context-rules-pilot']).split()[0]==head
    print(json.dumps({'published_head':head,'reader_sources':len(lesson['sources']),
      'mr':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/144'}))
