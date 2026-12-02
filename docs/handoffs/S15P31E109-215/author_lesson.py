"""Pin current Task215 reading and reauthor192 for its current source, retaining historical manifest."""
import hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LESSONS=ROOT/'tools/code_reader/lessons'
def source(path,start=1,end=None):
    raw=(ROOT/path).read_bytes()
    return dict(path=path,sha256=hashlib.sha256(raw).hexdigest(),start_line=start,end_line=end or len(raw.decode('utf8').splitlines()))
def write(doc):
    digest=hashlib.sha256(json.dumps(doc['sources'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    doc['snapshot']=dict(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),dirty=True,digest=digest,mode='worktree-file-hashes')
    doc['action']=dict(type='code_reading.open',method='GET',href='/read/'+doc['id'],walkthrough_id=doc['id'],snapshot_digest=digest)
    (LESSONS/(doc['id']+'.json')).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(doc['id'],digest)
sources={
 'entry':source('tools/code_reader/web/index.html'),
 'render':source('tools/code_reader/web/app.js'),
 'syntax':source('tools/code_reader/web/syntax.js'),
 'theme':source('tools/code_reader/web/style.css'),
 'server':source('tools/code_reader/server.py',23),
 'tests':source('tools/code_reader/test_reader.py')}
rows=[
 ('entry','1. 읽기 전용 편집기 열기',['entry'],'기존 API/읽기 순서에 파일 탐색과 단계별 탭을 붙입니다. 코드 수정·실행 도구는 아닙니다.','새 UI가 실행 권한도 제공하나요?','아니요. 기존 GET과 고정 source ID만 사용합니다.'),
 ('render','2. 파일과 행을 선택해 원본 표시',['render'],'선택된 단계의 등록 소스를 조회합니다. API의409는 오류로 보이고 소스를 렌더링하지 않습니다. textContent와 고정 클래스만으로 코드 span을 만듭니다.','소스에 HTML 이벤트 핸들러가 있으면 실행되나요?','아니요. HTML로 삽입하지 않고 원문 텍스트로만 표시합니다.'),
 ('syntax','3. 원문을 유지하며 구문 색상 부여',['syntax','tests'],'Java/SQL/TS/TSX/Python 등 토큰은 원문을 보존합니다. 여러 줄 주석/문자열을 하나의 소스 범위에서 처리하며 언어 지원은 보수적인 lexical 색상입니다.','컴파일러 수준 분석인가요?','아니요. 타입 검증이 아니고 범위 앞의 문맥은 없을 수 있습니다. roundtrip은 원문 동일성을 검사합니다.'),
 ('theme','4. Pretendard와 편집기 레이아웃',['theme'],'탐색기·탭·행 번호·statusbar를 구분하고 모든 텍스트에 자체 제공 Pretendard를 적용합니다. 좁은 화면은 파일/단계의 가로 스크롤과 코드 줄바꿈을 제공합니다.','폰트나 색상을 외부 CDN에서 받나요?','아니요. 기존 /font.woff2와 로컬 정적 리소스만 사용합니다.'),
 ('server','5. 소스·경로·Origin 보안 유지',['server'],'같은 loopback 서버에서 syntax.js만 정적 허용 목록에 추가합니다. TS/TSX와 명시적으로 승인한 별도 lesson root를 지원하며 요청으로 root를 바꾸지 못합니다.','별도 worktree면 경로 검사를 생략하나요?','아니요. 그 승인 root 내부의 허용 텍스트와 고정 해시만 반환합니다.'),
 ('tests','6. 원본·보안·실제 화면 검증',['tests'],'7개 언어의 원문 재구성, 여러 줄 토큰, 고정 클래스, HTML 공격 문자열을 검사합니다. 별도 HTTP/path/hash 보안 검사와 실제 브라우저 확인도 구분해 기록합니다.','색상 테스트 통과가 코드 이해나 MR 승인을 뜻하나요?','아니요. 표시와 보안 검증이며 사용자 권한 범위는 별개입니다.')]
steps=[]
for i,(sid,title,ids,ex,q,a) in enumerate(rows):
    steps.append(dict(id=sid,title=title,source_ids=ids,explanation=ex,question=q,answer=a,input='고정된 lesson/source 응답',output='수정 불가능한 코드·설명',reason='원본을 보존하며 읽기와 데이터 흐름을 쉽게 확인',next=[rows[i+1][0]] if i+1<len(rows) else []))
write(dict(schema_version='1.0',id='S15P31E109-215',title='원문과 보안을 유지하면서 편집기처럼 코드를 읽는 방법',jira_url='https://ssafy.atlassian.net/browse/S15P31E109-215',sources=sources,steps=steps,edges=[],limitations=['로컬 lexical 구문 강조; 컴파일러/언어 서버 아님.','코드/명령 실행·학습 자동 승인·Jira 완료·merge 없음.','Task192 완료 이력은 보존하고 현재 추가 구현은 Task215에서 설명.']))
p=LESSONS/'S15P31E109-192.json'
backup=Path(__file__).parent/'task192-before-editor.json'
if not backup.exists():backup.write_bytes(p.read_bytes())
doc=json.loads(p.read_text(encoding='utf8'))
doc['sources'].update(entry=source('tools/code_reader/server.py',106,140),manifest=source('tools/code_reader/server.py',60,74),source=source('tools/code_reader/server.py',75,89),screen=source('tools/code_reader/web/app.js',8))
for step in doc['steps']:
    if 'screen' in step['source_ids']:
        step['explanation']='현재 Task215 확장 화면은 파일 탐색·단계 탭·구문 색상을 제공하지만 고정 API와 textContent 경계를 유지합니다. Task192 원래 완료 범위와 구분합니다.'
doc.setdefault('limitations',[]).append('현재 source는 Task215 추가 renderer를 포함; 원래192 manifest는 Task215 handoff에 보존.')
write(doc)
