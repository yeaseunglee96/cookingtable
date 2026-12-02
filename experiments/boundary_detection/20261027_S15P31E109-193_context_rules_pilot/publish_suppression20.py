"""Publish suppression-only evidence on the existing task branch; no merge."""
import csv
import io
import json
import os
import subprocess
import sys
import urllib.request
import benchmark20 as b
import suppression20 as s

def command(args):
    r=subprocess.run(args,cwd=b.REPO,capture_output=True,
      env=dict(os.environ,AXMAP_AGENT='context-rules-193',AXMAP_SESSION='context-rules-nms20-20261027',PYTHONIOENCODING='utf-8'))
    def decode(v):
        try:return v.decode('utf8')
        except UnicodeDecodeError:return v.decode('cp949',errors='replace')
    if r.returncode:raise RuntimeError(decode(r.stdout)[-1500:]+decode(r.stderr)[-1500:])
    return decode(r.stdout)

if __name__=='__main__':
    for script in ('verify_suppression20.py','report_suppression20.py','make_reading20.py'):
        command([sys.executable,str(b.HERE/script)])
    report=b.HERE/'report/suppression20.md'
    command(['node','tools/reports/md_report/check.js',str(report),'--strict'])
    command(['node','tools/reports/md_report/build.js',str(report),'--html'])
    origin='http://127.0.0.1:18766/api/code-reading/v1/walkthroughs/S15P31E109-193'
    lesson=json.load(urllib.request.urlopen(origin))
    for source in lesson['sources']:assert urllib.request.urlopen(origin+'/sources/'+source).status==200
    b.write(s.OUT/'code-reader-verification.json',{'snapshot_digest':lesson['snapshot']['digest'],
      'source_count':len(lesson['sources']),'http_status':200,'visual_browser_review':False})
    html=report.with_suffix('.html');shot=b.REPO/'.axmap/suppression20-report-qa.png'
    rendered=subprocess.run([r'C:/Program Files/Google/Chrome/Application/chrome.exe','--headless=new','--disable-gpu',
      '--no-first-run','--disable-extensions','--hide-scrollbars','--virtual-time-budget=1500','--window-size=1440,1100',
      '--user-data-dir='+str(b.REPO/'.axmap/suppression20-report-profile'),'--screenshot='+str(shot),html.as_uri()],capture_output=True,timeout=35)
    assert rendered.returncode==0 and shot.exists()
    b.write(s.OUT/'report-render.json',{'html_sha256':b.sha(html),'chrome_exit':0,'screenshot_exists':True,
      'strict_errors':0,'strict_warnings':0,'human_review':False})
    description='''## 결과

세부 동작 경계가 기존 후보 수보다 많아, 사용자 요청으로 native_expansion의 추가후보 억제만 완화했습니다. [S1][벤치마크] 연구 변경이며 운영 설정은 바꾸지 않았습니다.

입력 범위 준수17원본·같은 새AI 경계423개·±3초1:1 매칭 결과입니다. Mobile 기본 후보·18D 점수·threshold.65·1fps·지원마스크를 고정하고18D peak NMS와 union 근접제외 거리만 바꿨습니다.

| 억제 간격 | 후보 | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
|3초|107|90.65%|22.93%|36.60%|
|2초|135|90.37%|28.84%|43.73%|
|1초|144|90.28%|30.73%|45.86%|
|0초|156|87.18%|32.15%|46.98%|

1초는 추가37후보로 TP33·FP4가 늘었고 원래107후보가 모두 유지됐습니다.0초는1초보다 추가12후보로 TP6·FP6이 늘었습니다.1초를 후속 S3/S4 검증 조건으로 검토할 근거이며 운영 채택/전체100 확대 결정은 아닙니다.0초도 local peak/score/support 필터는 유지합니다.

## 검증과 읽기

- 두 실험군의3초 결과35클립 완전 재현·630기준 지표 재현·독립 최대매칭2520회·840클립행 출처/점수/마스크·48집계군 검증 통과. 원래70개 common/native 마스크의 바이트SHA도 동일합니다.
- NMS3 유지+union 거리만 완화한 별도 실험군,±1/3/5초,기존AI참조/새observed/전체후보 민감도,17/20원본,추가/소실 후보를 보존했습니다.2초에서 원래후보1개가 교체돼 완화가 항상 후보집합을 보존하지 않음도 기록했습니다.
- 새 추론/학습/threshold fit/프레임/임베딩/API0. 선택35클립 점수/시간/마스크 NPZ와 원래 바이너리 경로·해시를 공유하며 원본캐시·라벨·reviewed 플래그는 수정하지 않았습니다.
- [억제 완화 보고서](experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/report/suppression20.md), 같은 실험 runs/suppression20-v1/protocol.json·results.json·verification.json·input_receipts.json·score_inputs.npz, [코드 따라 읽기](http://127.0.0.1:18766/read/S15P31E109-193).
- 공용P/Pretendard 보고서 strict 오류0/경고0·Chrome 렌더 확인, 고정소스 코드읽기 HTTP200 확인.

<details><summary>이전 파일럿·벤치와 한계</summary>

20원본35클립1747이미지 판독 회수와 형식/범위이탈 영수증은 pilot20 보고서/runs에 보존했습니다.17원본을 주집계로 쓰고 범위이탈3원본은 전체20 민감도에만 포함합니다. 이전 고정예측 벤치에서 같은107출력을 기존120/새423경계로 각각 평가한 보고서·protocol도 보존합니다.

현재 라벨은 노출된 TRAIN·미검수AI이며 입력 범위 준수는 의미 정확도가 아닙니다. 조밀한 참조/±3초 때문에 높은precision을 실제 의미 정확도로 승격하지 않습니다. API청구·S3/S4·B2C지연은 미측정이며 후보수는 부담 대리지표입니다.1초 설정에서도 새 참조293개가 미매칭이므로 억제만이 유일한 제약이라고 보지 않습니다. 전체100 확대·새 학습·임계값 완화·영상 재분석·운영 변경·병합 없음. Task193은 진행 중입니다.

GitLab 인증 REST API401로 원격 MR본문/자동종료 문구 읽기 검증은 미완료이며 push/원격SHA 확인과 구분합니다.

</details>

리뷰 판단:1초 후보를 S3/S4에 전달했을 때 추가 경계 보존과 실제 호출/지연 부담이 받아들일 만한지 확인해주세요. 이 수치만으로 운영 기본값을 자동 변경하지 않습니다.
'''
    (b.HERE/'MR.md').write_bytes(description.encode('utf8'))
    index=b.REPO/'experiments/index.csv';lines=index.read_bytes().decode('utf8').splitlines(keepends=True)
    for i,line in enumerate(lines):
        if not line.startswith(b.HERE.name+','):continue
        fields=next(csv.reader([line]));fields[5]='completed_suppression20_diagnostic'
        fields[-1]='Task193;17original fixed-score NMS3to1;107to144 candidates;P90.65to90.28 R22.93to30.73;new AI refs;Mobile fixed;no inference/fit;20 quarantine sensitivity'
        fields=[f.replace('/report/benchmark20.html','/report/suppression20.html') for f in fields]
        stream=io.StringIO(newline='');csv.writer(stream,lineterminator='\r\n' if line.endswith('\r\n') else '\n').writerow(fields);lines[i]=stream.getvalue()
    index.write_bytes(''.join(lines).encode('utf8'))
    scoped=[b.HERE.relative_to(b.REPO).as_posix(),'experiments/index.csv','tools/code_reader/lessons/S15P31E109-193.json']
    command(['git','add','--',*scoped]);staged=command(['git','diff','--cached','--name-only']).splitlines()
    assert staged and all(any(p==x or p.startswith(x+'/') for x in scoped) for p in staged)
    command(['git','diff','--cached','--check'])
    for path in staged:
        if path.endswith('.json'):json.loads(command(['git','show',':'+path]))
    command(['git','commit','--quiet','-m','[S15P31E109-193] 고정 점수의 후보 억제 간격 완화 실험'])
    command(['git','push','origin','HEAD:exp/S15P31E109-193-context-rules-pilot',
      '-o','merge_request.title=Draft: S15P31E109-193: test suppression-only boundary recall',
      '-o','merge_request.description='+description.replace('\n','\\n')])
    head=command(['git','rev-parse','HEAD']).strip()
    assert command(['git','ls-remote','origin','refs/heads/exp/S15P31E109-193-context-rules-pilot']).split()[0]==head
    print(json.dumps({'published_head':head,'reader_sources':len(lesson['sources']),
      'mr':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/144'}))
