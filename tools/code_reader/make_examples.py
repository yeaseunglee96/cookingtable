"""Author curated walkthroughs against exact local file bytes; never call a model."""
import json
import subprocess
from pathlib import Path
from server import ROOT, HERE, digest, validate_lesson

def build(key, title, definitions, edges):
    sources, steps = {}, []
    for id, title_, file, marker, count, explanation, input_, output, reason, question, answer in definitions:
        raw = (ROOT / file).read_bytes()
        lines = raw.decode('utf-8').splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[id] = dict(path=file, sha256=digest(raw), start_line=start, end_line=min(start+count-1, len(lines)))
        steps.append(dict(id=id, title=title_, source_ids=[id], explanation=explanation, input=input_, output=output, reason=reason, question=question, answer=answer, next=[]))
    for i in range(len(steps)-1):
        steps[i]['next'] = [steps[i+1]['id']]
    dirty = False
    for file in {ref['path'] for ref in sources.values()}:
        committed = subprocess.run(['git', 'show', 'HEAD:'+file], cwd=ROOT, capture_output=True)
        if committed.returncode or committed.stdout != (ROOT/file).read_bytes():
            dirty = True
    snapshot = {'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), 'dirty': dirty,
                'digest': digest(json.dumps({'sources':sources,'steps':steps,'edges':edges}, sort_keys=True, ensure_ascii=False).encode()), 'mode': 'worktree-file-hashes'}
    lesson = dict(schema_version='1.0', id=key, title=title, jira_url='https://ssafy.atlassian.net/browse/'+key,
                  snapshot=snapshot, sources=sources, steps=steps, edges=edges,
                  action={'type': 'code_reading.open', 'method': 'GET', 'href': '/read/'+key, 'walkthrough_id': key, 'snapshot_digest': snapshot['digest']},
                  limitations=['설명과 호출 관계는 에이전트가 코드 근거를 보고 작성한 읽기 지도입니다. 전체 저장소를 분석한 자동 호출 그래프가 아닙니다.',
                               '코드 파일이 바뀌면 409로 중단합니다. 읽음 표시는 승인·MR 허가가 아닙니다.'])
    validate_lesson(lesson)
    (HERE / 'lessons').mkdir(exist_ok=True)
    (HERE / 'lessons' / (key+'.json')).write_text(json.dumps(lesson, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('wrote', key, snapshot['digest'][:12])

if __name__ == '__main__':
    build('S15P31E109-191', '움직이는 문서는 어떤 코드를 거쳐 만들어지는가?', [
      ('command','1. 명령을 해석하는 시작점','tools/reports/md_report/build.js','function args(',22,
       'node build.js 원고.md --html을 실행하면 명령줄 문자열을 파일 목록과 옵션으로 바꿉니다. 기본 theme은 P이고, --static은 움직임을 끕니다.',
       'process.argv의 파일명·옵션 문자열','files, html, theme, motion을 가진 옵션 객체','모든 팀원이 같은 양식을 호출하게 합니다.',
       '--static을 붙이면 SVG도 없어질까요?','아니요. motion만 false가 되어 움직임 스크립트가 빠집니다. SVG와 내용은 남습니다.'),
      ('orchestrate','2. 원고 읽기 → 해석 → 출력 호출','tools/reports/md_report/build.js','async function main()',31,
       'main은 Markdown을 읽고 check로 내용 규칙을 점검합니다. parse의 결과 blocks를 HTML 생성기에 전달합니다. build의 검사 경고는 생성을 막지 않으므로 strict 검사는 별도입니다.',
       'Markdown 파일의 텍스트','parse(md)의 blocks와 생성된 HTML 경로','내용 검사와 디자인 생성을 분리합니다.',
       'HTML이 생겼다는 사실이 내용 검사 통과를 뜻하나요?','아니요. 제출 전 check.js 원고.md --strict로 오류가 없는지 별도로 확인해야 합니다.'),
      ('parse','3. 글을 구조화된 블록으로 바꾸기','tools/reports/md_report/parse.js','function parse(',45,
       'parse는 원고를 제목·문단·표·그림 등의 블록으로 나눕니다. HTML 렌더러는 문자열 전체를 추측하는 대신 이 블록의 type을 보고 배치합니다.',
       'Markdown 문자열','type이 있는 블록 배열','다른 출력 형식도 같은 원고 구조를 재사용합니다.',
       'Markdown에 SVG 링크를 넣으면 왜 SVG 파일도 필요할까요?','parse는 그림 경로를 기록하고, 렌더러가 그 경로의 실제 파일을 읽기 때문입니다.'),
      ('render','4. 첫 도식과 2단 본문 배치','tools/reports/md_report/to_html.js','function toHtml(',58,
       'toHtml은 블록을 HTML 조각으로 바꾸고, P이면 첫 그림과 캡션을 제목 아래로 이동합니다. 나머지는 paper-body에 넣습니다. require(./motion)의 CSS·JS도 여기서 합칩니다.',
       'blocks, baseDir, outFile, theme, motion','지면·도식·컨트롤을 포함한 HTML','모든 작성자가 같은 공용 배치와 런타임을 사용합니다.',
       '생성된 HTML을 직접 수정하면 어떤 문제가 있나요?','원고에서 다시 생성할 때 수정이 사라지고 팀 공용 양식과도 달라집니다.'),
      ('font','5. 프리텐다드를 파일 안에 담기','tools/reports/md_report/paper.js','function fontCss()',7,
       'fontCss는 WOFF2와 OFL 라이선스를 읽고 data URL을 가진 @font-face를 만듭니다. HTML에 글꼴이 들어가므로 인터넷과 로컬 설치 없이 표시됩니다.',
       'PretendardVariable.woff2와 OFL.txt','HTML에 들어갈 글꼴 CSS','다른 팀 컴퓨터에서도 도식·본문·코드의 글꼴을 통일합니다.',
       'Pretendard라는 이름만 CSS에 적으면 충분할까요?','아니요. 해당 컴퓨터에 글꼴이 없으면 다른 폰트로 바뀝니다. 그래서 폰트 데이터도 내장합니다.'),
      ('motion','6. SVG 속성을 재생 가능한 단계로 바꾸기','tools/reports/md_report/motion.js',"const script =",27,
       '브라우저 런타임은 figure 안의 data-step 그룹을 읽고 숫자순으로 재생합니다. 버튼은 timer를 멈추거나 current를 바꿉니다. 이것은 실제 서버 작업을 실행하는 코드가 아닙니다.',
       'SVG의 data-step·data-label과 사용자 클릭','현재 단계 강조, 연결선 움직임, 단계 설명','작성자는 SVG 계약만 지키고 버튼 코드를 복제하지 않습니다.',
       '이 애니메이션이 RunPod 작업의 완료 상태를 보여 주나요?','아니요. 고정된 설명용 단계를 순서대로 보여 줍니다. 실제 상태 조회 API와는 다릅니다.')
    ], [
      {'from':'orchestrate','to':'parse','kind':'calls','source_ids':['orchestrate'],'explanation':'main이 parse(md)를 호출합니다.'},
      {'from':'orchestrate','to':'render','kind':'calls','source_ids':['orchestrate'],'explanation':'main이 toHtml(blocks, options)를 호출합니다.'},
      {'from':'render','to':'font','kind':'calls','source_ids':['render'],'explanation':'toHtml이 fontCss()를 호출해 글꼴을 내장합니다.'},
      {'from':'render','to':'motion','kind':'embeds','source_ids':['render'],'explanation':'toHtml이 브라우저에서 나중에 실행될 motion 스크립트를 HTML에 삽입합니다. Node에서 이를 실행하지 않습니다.'}
    ])
    build('S15P31E109-192','설명에서 실제 코드로 이동하는 API는 어떻게 동작하는가?',[
      ('entry','1. 서버가 허용하는 요청','tools/code_reader/server.py','    def do_GET(',28,
       '로컬 HTTP 서버는 Host와 Origin을 확인하고 정해진 API만 처리합니다. 외부 파일 경로를 입력받는 실행 API는 없습니다.', 'localhost의 GET 요청','정적 읽기 화면 또는 JSON 응답','코드 열람과 코드 실행 권한을 분리합니다.','이 API로 파이썬 코드를 실행할 수 있나요?','아니요. 등록된 설명과 소스만 읽습니다.'),
      ('manifest','2. 표준 읽기 지도 로드','tools/code_reader/server.py','def load_lesson(',18,
       'Jira 키로 등록 JSON을 찾고 manifest와 소스 경로를 검증합니다. 단계는 기능의 의미와 실제 코드 참조를 묶습니다.', 'Jira 키','검증된 walkthrough JSON','폴더를 찾는 대신 기능의 읽기 순서를 제공합니다.','next는 항상 함수 호출인가요?','아니요. next는 읽기 순서입니다. 실제 호출은 edges.kind=calls로 별도 표시합니다.'),
      ('source','3. 코드 버전 확인 후 줄 반환','tools/code_reader/server.py','def read_source(',16,
       '등록된 source_id의 파일 해시를 검사합니다. 코드가 바뀌면 409로 중단하고, 일치할 때만 원본 줄 번호를 반환합니다.', 'source_id와 고정 SHA-256','줄 번호·텍스트 또는 source_changed 오류','설명과 코드가 서로 다른 버전이 되는 오류를 드러냅니다.','코드가 바뀌었을 때 줄 번호만 자동 보정해도 되나요?','아니요. 설명의 의미까지 바뀔 수 있어 새 해시와 코드를 보고 읽기 지도를 다시 검토해야 합니다.'),
      ('screen','4. 읽기 단계와 실제 코드 표시','tools/code_reader/web/app.js','async function render()',23,
       '화면은 같은 HTTP API로 단계와 코드를 읽습니다. 코드 문자열은 textContent와 텍스트 노드로 보여 주며 실행하지 않습니다.', 'walkthrough JSON과 source JSON','설명·입출력·질문·실제 코드가 함께 있는 화면','문서와 도구가 같은 표준 자료를 사용합니다.','읽음 버튼이 Jira를 완료하거나 MR을 승인하나요?','아니요. 로컬 브라우저의 학습 진행만 저장합니다. 실제 승인은 사용자와 별도로 확인합니다.')
    ],[
      {'from':'entry','to':'manifest','kind':'calls','source_ids':['entry'],'explanation':'등록된 키에 대해 load_lesson을 호출합니다.'},
      {'from':'entry','to':'source','kind':'calls','source_ids':['entry'],'explanation':'sources 경로의 요청이면 read_source를 호출합니다.'},
      {'from':'screen','to':'entry','kind':'http','source_ids':['screen'],'explanation':'브라우저가 GET API로 소스와 설명을 읽습니다.'}
    ])
