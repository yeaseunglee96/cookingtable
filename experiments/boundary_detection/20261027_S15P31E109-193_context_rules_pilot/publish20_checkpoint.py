"""Publish only this run's reviewable checkpoint to the existing Draft MR."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
import pilot20 as p
import run as base


def command(args):
    env=dict(os.environ,AXMAP_AGENT='context-rules-193',AXMAP_SESSION='context-rules-pilot20-20261027',PYTHONIOENCODING='utf-8')
    r=subprocess.run(args,cwd=p.REPO,capture_output=True,env=env)
    def decode(data):
        try:return data.decode('utf8')
        except UnicodeDecodeError:return data.decode('cp949',errors='replace')
    stdout,stderr=decode(r.stdout),decode(r.stderr)
    if r.returncode:raise RuntimeError(stdout[-1500:]+stderr[-1500:])
    return stdout


if __name__=='__main__':
    command([sys.executable,str(p.HERE/'finalize20.py')])
    command([sys.executable,str(p.HERE/'compare_agent_windows20.py')])
    if (p.ROOT/'agent-window-findings.json').exists():
        command([sys.executable,str(p.HERE/'record_findings20.py')])
    command([sys.executable,str(p.HERE/'make_reading20.py')])
    s=base.read(p.ROOT/'summary.json');done=s['completed_originals'];complete=s['status']=='complete'
    repairs=2 if (p.ROOT/'schema-repair-2.json').exists() else 1
    mr=f'''## 문제와 현재 공유 범위

기존 AI 라벨의 큰 조리 단계가 짧은 동작 전환·반복 회차를 가릴 수 있어, 사용자 요청으로 전체AI100 확대 전에 TRAIN 원본20개를 시험합니다. 동작 회차는 라벨링에서 보존하고 병합은 S3·S4가 판단합니다. 이전 v3의 반복 국자질 병합 규칙·긍정 판단은 철회했고 원본 기록은 보존했습니다.

현재 판독·구조 회수 완료: 원본{done}/20개, 보존 클립{s['completed_clips']}/35개, 고유 이미지{s['unique_images']}/1747장, 회수 요청{s['completed_requests']}/76회. 완료 원본 중 허용 읽기 범위를 지킨 원본{s['protocol_clean_completed_originals']}개, 범위 이탈 클립{len(s['protocol_deviation_clips'])}개입니다. 이탈 출력은 격리하며 대체 참조로 승인하지 않습니다. 거절된 형식 출력{len(s['rejected_requests'])}회와 교정{repairs}회까지 총 상한{76+repairs}회입니다. 실제 열람은 겹침·재열람·거절 응답 포함{s['actual_image_reads']}회입니다. {'20원본 판독 회수는 완료했고 의미 검수·프로토콜 이탈 처리는 별도입니다.' if complete else '판독 진행 중이며 제출을 완료로 집계하지 않습니다.'}

관련 Jira: S15P31E109-193. 사용자가 추가로 켠3개를 포함한4개 AGY 콘솔에 원본별로 고정 배정했습니다. 한 영상의 묶음은 같은 콘솔·대화에서 이전 관찰·handoff·2장 겹침으로 이어지고 새 클립에서는 장면을 초기화합니다. 기존 진행 요청은 원래 콘솔에서 회수하며 중복 전송하지 않습니다. 처음 단일 세션으로 시작하다 사용자 요청으로 병렬 전환한 이력과 원본별 라우팅을 보존합니다. 기존 labels/project/reviewed는 보존합니다. 길이300초 이하 TRAIN 원본20개는 전체 보존 길이의 약2.48%이며 장시간·독립·전체100 평가가 아닙니다.

## 검증과 실제 한계

- 원본SHA·실제PTS·이미지SHA·공개 최종 응답·실제 JPEG 도구 결과·첫 열람 순서·허용 경로를 검증합니다. 제공 이미지 재열람은 별도로 계수하며 미확정 요청은 자동 재전송하지 않습니다.
- 오프라인 방어 검사22개 통과: 누락·회차 재사용·불확실성·겹침·무손실 확장·실제 이미지 증거·ID 단위 정규화와4콘솔 배정의 중복/원본분산/콘솔공유 거절. 한 출력의 서로 다른 phase행이 주기ID를 공유한 경우 원래 번호와 모든 관찰을 보존해 전환별 번호를 부여했습니다. ID 외 필드 전후SHA 일치를 확인했고 추가AI요청은 없습니다.
- 한3표본 클립의 visibility 등 필수 필드 누락은 confidence로 대체하지 않고 거절했습니다. 실패 응답/영수증을 남기고 입력 manifest에도 출력 규격을 넣어1회 교정했습니다. 인코딩·수집기 변경 전 runner와 전후 해시는 Run addendum에 보존합니다.
- 오래된 원래 대화가 자기 공개 transcript를 추가로 읽은 출력은 범위 이탈로 표시하고 대체 참조에서 제외합니다. 외부 라벨 파일과 다른 파일은 계속 거절하며, 로그 내용은 증거에 복사하지 않습니다. 새3개 콘솔은 엄격한 원래 수집기를 사용합니다. 원본20개 판독 회수와 프로토콜 적합 수를 구분합니다.
- 세 사례의 선택 이미지6장 에이전트 대조에서 지단 전체 단계 안의 다른 조작 구분 가능성, cooked meat 정체 단정, 손이 보이지 않는 표본15를 pointing/observed로 쓴 반례를 함께 기록했습니다. 이미지 영수증과 schema 검증이 의미 정확도를 보장하지 않습니다. 사람 정답·전체 오류율·규칙 단독 인과효과로 해석하지 않습니다.
- 새 회차·전환 후보 수를 FP/FN/recall/F1로 해석하지 않습니다. 독립 사람 검수, S3/S4 실행, API 청구비용과 B2C 지연은 미측정이며 provider 모델/usage는null입니다. API직접호출0·새 모델프로세스0. 전체AI100 재라벨링·병합·운영승격은 수행하지 않습니다.

오래된 w0의 fd0e7542는 새 클립 초기화 후 이전 클립95baae1c의 chunk2·3 input.json을 추가 조회했습니다. 영상별 독립 문맥을 지킨 결과로 인정하지 않고 격리합니다. crossclip-scope-amendment.json에 경로·수집기 전후 해시를 남겼으며 의미 정답 승인이나 추가 AI 요청은 없습니다.

## 결과와 코드 읽기

아티팩트: experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/ 내 report/pilot20.md 및 pilot20.html, runs/pilot20-v4/selection.json·protocol.json·summary.json·review-todo.json과 각 clip의 원본 응답·도구 증거·관찰 비교입니다. 예전 v3/v4 출력과 이전 코드 지도는 별도로 보존합니다.

[코드 따라 읽기](http://127.0.0.1:18766/read/S15P31E109-193): 선택→실제PTS→같은대화→회차검사→공개도구증거→순차진행→원본별집계 순서입니다. 이 PC 전용 URL이며 소스 해시로 고정했습니다. 문서는 공용P/Pretendard와 strict 검사·headless 렌더링으로 확인합니다.

Task193 전체는 진행 중이며 이 Draft에는 종료 지시를 넣지 않습니다. GitLab 원격 본문·자동 종료문구의 인증 읽기 검증은 API401로 불가한 상태이며 push 성공과 구분합니다.
'''
    (p.HERE/'MR.md').write_bytes(mr.encode('utf8'))
    command(['node','tools/reports/md_report/check.js',str(p.HERE/'report/pilot20.md'),'--strict'])
    command(['node','tools/reports/md_report/build.js',str(p.HERE/'report/pilot20.md'),'--html'])
    a=json.load(urllib.request.urlopen('http://127.0.0.1:18766/api/code-reading/v1/walkthroughs/S15P31E109-193'))
    for source in a['sources']:
        with urllib.request.urlopen('http://127.0.0.1:18766/api/code-reading/v1/walkthroughs/S15P31E109-193/sources/'+source) as response:assert response.status==200
    p.write(p.HERE/'reader/pilot20-api-verification.json',{'snapshot_digest':a['snapshot']['digest'],'source_count':len(a['sources']),'http_status':200,'visual_browser_review':False})
    h=p.HERE/'report/pilot20.html';shot=p.REPO/'.axmap/context-pilot20-report-qa.png'
    args=[r'C:/Program Files/Google/Chrome/Application/chrome.exe','--headless=new','--disable-gpu','--no-first-run','--disable-extensions','--hide-scrollbars','--virtual-time-budget=1500','--window-size=1440,1100','--user-data-dir='+str(p.REPO/'.axmap/context-pilot-report-profile'),'--screenshot='+str(shot),h.as_uri()]
    rendered=subprocess.run(args,capture_output=True,timeout=35,creationflags=base.CREATE_NO_WINDOW)
    assert rendered.returncode==0 and shot.exists()
    p.write(p.HERE/'report/pilot20-render-current.json',{'html_sha256':base.sha(h),'chrome_exit':rendered.returncode,'screenshot_exists':shot.exists(),'strict_errors':0,'strict_warnings':0,'human_review':False,'completed_originals':done})
    index=p.REPO/'experiments/index.csv';lines=index.read_bytes().decode('utf8').splitlines(keepends=True)
    for i,line in enumerate(lines):
        if line.startswith(p.HERE.name+','):
            import csv,io
            ending='\r\n' if line.endswith('\r\n') else '\n'
            fields=next(csv.reader([line]));fields[5]='completed_pilot20_diagnostic' if complete else 'in_progress_pilot20'
            fields[-1]=f'Task193; pilot20 {done}/20originals;35clips1747samples;accepted{s["completed_requests"]}/76;format repairs{repairs} ceiling{76+repairs};unreviewedAI;no recipe merge;original v3/v4 preserved'
            stream=io.StringIO(newline='');csv.writer(stream,lineterminator=ending).writerow(fields);line=stream.getvalue()
            line=line.replace('/report/body.html,','/report/pilot20.html,')
            lines[i]=line
    index.write_bytes(''.join(lines).encode('utf8'))
    scoped=[p.HERE.relative_to(p.REPO).as_posix(),'experiments/index.csv','tools/code_reader/lessons/S15P31E109-193.json']
    command(['git','add','--',*scoped])
    staged=command(['git','diff','--cached','--name-only']).splitlines()
    assert staged and all(any(name==scope or name.startswith(scope+'/') for scope in scoped) for name in staged)
    command(['git','diff','--cached','--check'])
    for name in staged:
        if name.endswith('.json'):json.loads(command(['git','show',':'+name]))
    command(['git','commit','--quiet','-m',f'[S15P31E109-193] 문맥 보존 라벨링20원본 중 {done}개 결과 공유'])
    desc=mr.replace('\n','\\n')
    output=command(['git','push','origin','HEAD:exp/S15P31E109-193-context-rules-pilot','-o','merge_request.title=Draft: S15P31E109-193: test context-preserving labels on20originals','-o','merge_request.description='+desc])
    head=command(['git','rev-parse','HEAD']).strip()
    remote=command(['git','ls-remote','origin','refs/heads/exp/S15P31E109-193-context-rules-pilot']).split()[0]
    assert remote==head
    print(json.dumps({'published_head':head,'completed_originals':done,'unique_images':s['unique_images'],'rejected_requests':len(s['rejected_requests']),'reader_sources':len(a['sources']),'mr':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/144'}))
