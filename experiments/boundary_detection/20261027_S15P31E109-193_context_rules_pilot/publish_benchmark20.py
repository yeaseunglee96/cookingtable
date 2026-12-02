"""Share the evaluated pilot on its existing task branch; never merge."""
import csv
import io
import json
import os
import subprocess
import sys
import urllib.request
import benchmark20 as b

def command(args):
    result=subprocess.run(args,cwd=b.REPO,capture_output=True,
      env=dict(os.environ,AXMAP_AGENT='context-rules-193',AXMAP_SESSION='context-rules-benchmark20-20261027',PYTHONIOENCODING='utf-8'))
    def decode(raw):
        try:return raw.decode('utf8')
        except UnicodeDecodeError:return raw.decode('cp949',errors='replace')
    if result.returncode:raise RuntimeError(decode(result.stdout)[-1500:]+decode(result.stderr)[-1500:])
    return decode(result.stdout)

if __name__=='__main__':
    command([sys.executable,str(b.HERE/'verify_benchmark20.py')])
    command([sys.executable,str(b.HERE/'report_benchmark20.py')])
    command([sys.executable,str(b.HERE/'make_reading20.py')])
    report=b.HERE/'report/benchmark20.md'
    command(['node','tools/reports/md_report/check.js',str(report),'--strict'])
    command(['node','tools/reports/md_report/build.js',str(report),'--html'])
    origin='http://127.0.0.1:18766/api/code-reading/v1/walkthroughs/S15P31E109-193'
    lesson=json.load(urllib.request.urlopen(origin))
    for source in lesson['sources']:
        assert urllib.request.urlopen(origin+'/sources/'+source).status==200
    b.write(b.OUT/'code-reader-verification.json',{'snapshot_digest':lesson['snapshot']['digest'],
      'source_count':len(lesson['sources']),'http_status':200,'visual_browser_review':False})
    shot=b.REPO/'.axmap/benchmark20-report-qa.png'
    html=report.with_suffix('.html')
    browser=subprocess.run([r'C:/Program Files/Google/Chrome/Application/chrome.exe','--headless=new',
      '--disable-gpu','--no-first-run','--disable-extensions','--hide-scrollbars','--virtual-time-budget=1500',
      '--window-size=1440,1100','--user-data-dir='+str(b.REPO/'.axmap/benchmark20-report-profile'),
      '--screenshot='+str(shot),html.as_uri()],capture_output=True,timeout=35)
    assert browser.returncode==0 and shot.exists()
    b.write(b.OUT/'report-render.json',{'html_sha256':b.sha(html),'strict_errors':0,'strict_warnings':0,
      'chrome_exit':browser.returncode,'screenshot_exists':True,'human_review':False})
    text='''## 결과

기존 거친 AI 참조가 세부 동작 경계를 얼마나 가리는지 확인하려고,20원본 새 문맥 라벨 회수에 이어 동일한 저장 S1 예측을 두 참조로 평가했습니다. [S1][벤치마크] 연구·라벨링/평가 변경이며 새 학습·운영 승격은 없습니다.

주집계는 입력 범위 준수17원본입니다. 고정 지원 확장 union107개를 ±3초1:1로 매칭하면 아래처럼 바뀝니다. 지원 범위가 다른 TCN/Mobile/고정 구제/18D 부모는 보고서에서 별도 표로 비교합니다.

| 참조 | 경계 | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| 기존 AI |120|55.14%|49.17%|51.98%|
| 새 관찰 AI |423|90.65%|22.93%|36.60%|

모델과 출력 수는 그대로입니다. 새 참조에 대한 출력 수 기반 recall 상한24.35%에 실제22.93%가 가깝습니다. 새 의미 정확도나 비용 감소가 아니라 참조 정책·출력 예산의 영향입니다. 범위 이탈3원본은 주집계에서 제외하고 전체20원본 민감도에만 포함합니다.

## 검증과 읽기

- 기존630개 점 지표 재현, 독립 최대1:1 매칭3360회,48집계군·840클립행 검증 통과. protocol/예측/관찰/기존 라벨 해시 고정, reviewed 변경 없음.
- ±1/3/5초·관측 구간·짧은 관찰 경계 누락·분당 출력 및 미매칭 출력·전체 전환 민감도 보존. 실제 API비용·추론시간·B2C 지연 미측정.
- 보고서 공용P/Pretendard, strict 오류0/경고0, Chrome 렌더 및 코드 읽기16소스 HTTP200 확인.
- [고정 예측 벤치 보고서](experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/report/benchmark20.md), 같은 실험의 runs/benchmark20-v1/protocol.json·results.json·reference_audit/·verification.json, [코드 읽기](http://127.0.0.1:18766/read/S15P31E109-193).

<details><summary>이전 파일럿과 남은 판단</summary>

원본20·35클립·1747이미지 판독 회수, 형식 거절2회/교정 포함78요청,3범위이탈 클립과 원문·실패 영수증은 pilot20 보고서 및 runs/pilot20-v4/에 보존했습니다. 세부 동작 보존과 손 취급 누락/근거 없는 rinsing 지속 반례가 함께 있습니다. 기존 규칙·라벨·reviewed 상태를 바꾸지 않았습니다.

자료는 노출된 TRAIN·미검수 AI이며 사람GT/독립 test/재학습 개선 검증이 아닙니다. 조밀한 참조와±3초 때문에 높은 precision을 의미 정확도로 해석할 수 없습니다. 새 라벨 보강·후보 예산/지원 범위 검토·S3/S4 제거 후 실제 비용 측정은 남아 있으며, 전체100 확대·새 모델 채택·병합은 수행하지 않았습니다. Task193은 계속 진행 중입니다. GitLab 인증 REST API401로 원격 MR본문/자동종료 문구 읽기 검증은 미완료이며 push/원격SHA 검증과 구분합니다.

</details>

리뷰 판단: 서비스가 보존해야 할 경계를 관찰 phase 수준으로 둘지, 가까운 회차 후보를 충분히 내보낸 뒤 S3/S4에서 제거할지 확인해주세요. 현재 수치만으로 전100개 재라벨링이나 학습 성능 개선을 승인하지 않습니다.
'''
    (b.HERE/'MR.md').write_bytes(text.encode('utf8'))
    index=b.REPO/'experiments/index.csv';lines=index.read_bytes().decode('utf8').splitlines(keepends=True)
    for i,line in enumerate(lines):
        if not line.startswith(b.HERE.name+','):continue
        fields=next(csv.reader([line]));fields[5]='completed_benchmark20_diagnostic'
        fields[-1]='Task193;20original labels;primary17 frozen-pred benchmark;union107 old120 new423 P55.14to90.65 R49.17to22.93;AI unreviewed;no fit/inference;3scope-deviation originals separate'
        fields=[f.replace('/report/pilot20.html','/report/benchmark20.html') for f in fields]
        stream=io.StringIO(newline='');csv.writer(stream,lineterminator='\r\n' if line.endswith('\r\n') else '\n').writerow(fields);lines[i]=stream.getvalue()
    index.write_bytes(''.join(lines).encode('utf8'))
    scoped=[b.HERE.relative_to(b.REPO).as_posix(),'experiments/index.csv','tools/code_reader/lessons/S15P31E109-193.json']
    command(['git','add','--',*scoped]);staged=command(['git','diff','--cached','--name-only']).splitlines()
    assert staged and all(any(p==s or p.startswith(s+'/') for s in scoped) for p in staged)
    command(['git','diff','--cached','--check'])
    for p in staged:
        if p.endswith('.json'):json.loads(command(['git','show',':'+p]))
    command(['git','commit','--quiet','-m','[S15P31E109-193] 문맥 라벨20원본의 고정 S1 예측 벤치 추가'])
    command(['git','push','origin','HEAD:exp/S15P31E109-193-context-rules-pilot',
      '-o','merge_request.title=Draft: S15P31E109-193: benchmark frozen S1 predictions with context labels',
      '-o','merge_request.description='+text.replace('\n','\\n')])
    head=command(['git','rev-parse','HEAD']).strip()
    assert command(['git','ls-remote','origin','refs/heads/exp/S15P31E109-193-context-rules-pilot']).split()[0]==head
    print(json.dumps({'published_head':head,'code_reader_sources':len(lesson['sources']),
      'mr':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/144'}))
