"""Describe this publication and fill missing reading-order explanations in legacy194."""
import hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KEY='S15P31E109-241'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,data):path.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode())
legacy=ROOT/'tools/code_reader/lessons/S15P31E109-194.json'
old=json.loads(legacy.read_text(encoding='utf-8'))
if any('explanation' not in edge for edge in old['edges']):
    archive=HERE/'legacy-walkthroughs';archive.mkdir(exist_ok=True)
    saved=archive/'S15P31E109-194.before.json'
    if not saved.exists():saved.write_bytes(legacy.read_bytes())
    titles={step['id']:step['title'] for step in old['steps']}
    for edge in old['edges']:
        assert edge['kind']=='reading_order'
        edge.setdefault('explanation',titles[edge['from']]+'를 읽은 뒤 '+titles[edge['to']]+'의 설명을 확인합니다. 함수 호출을 뜻하지 않는 읽기 순서입니다.')
    old['snapshot']['digest']=sha(json.dumps({k:old[k] for k in ['sources','steps','edges']},sort_keys=True,ensure_ascii=False).encode())
    old['snapshot']['dirty']=True;old['action']['snapshot_digest']=old['snapshot']['digest']
    write(legacy,old)
paths={'overview':'docs/handoffs/S15P31E109-241/README.md','tasks':'docs/handoffs/S15P31E109-241/tasks.json','history':'docs/handoffs/S15P31E109-241/source-merges.json','verification':'tools/pc_resume/verify_integration.py'}
sources={}
for sid,path in paths.items():
    raw=(ROOT/path).read_bytes();sources[sid]=dict(path=path,sha256=sha(raw),start_line=1,end_line=len(raw.decode('utf-8').splitlines()))
teaching=[('overview','이번에 무엇을 공유하나요?','모델·앱·서비스·운영 화면과 인계 자료를 팀원이 볼 수 있도록 중간 공유합니다. 그림과 실제 화면을 구분하고 미완료 Jira의 상태를 유지합니다.','master에 반영하면 연구도 완료되나요?','아니요. 코드 공개와 연구 전체 평가·사람 검수·배포는 서로 다른 완료 조건입니다.'),
('tasks','Jira별 목적·그림·남은 일을 확인','35개 작업의 원래 브랜치와 MR, 목적과 남은 일, 설명 그림·README를 연결합니다. 각 작업의 README는 해당 MR 본문으로도 제출합니다.','그림을 보면 실제 실행이 증명되나요?','설명 도식과 이전 PC의 실제 화면을 캡션에서 구분합니다. 새 PC의 현재 실행 상태로 확대하지 않습니다.'),
('history','어떤 원본을 합쳤고 무엇을 유지했나요?','기능별 원본 이력을 합치면서 이미 검증된 최신 실행 소스와 팀원이 작업 중인 실험 목록을 유지했습니다. 과거 화면 시안과 과거 서비스 보관본은 실행 소스 채택 대상에서 제외합니다.','오래된 브랜치로 최신 실행 코드가 되돌아가도 되나요?','최신 실행 소스와의 원본 일치 검사를 통과해야 합니다. 과거 작업 이력의 보존과 현재 실행 소스 선택은 구분합니다.'),
('verification','검증 프로그램의 입력과 확인 범위','검증기는 고정 소스 목록과 복구 묶음 해시를 읽고, 원본 브랜치의 실행 소스 및 과거 코드 보관본을 검사합니다. DB에 복원하거나 새 모델을 실행하는 프로그램이 아닙니다.','DB 복구 파일 검사가 실제 복원 성공인가요?','아니요. 복구 자료의 원본 일치 검사와 새 PC의 실제 DB 복원은 구분합니다.')]
steps=[]
for i,(sid,title,explanation,question,answer) in enumerate(teaching):
    steps.append(dict(id=sid,title=title,explanation=explanation,question=question,answer=answer,source_ids=[sid],input='앞 단계에서 확인한 공유 목적과 원본 기록',output='검토할 작업 범위와 근거',reason='팀원이 작업의 현재 상태를 이해하도록 연결',next=[teaching[i+1][0]] if i+1<len(teaching) else []))
edges=[{'from':teaching[i][0],'to':teaching[i+1][0],'kind':'reading_order','source_ids':[teaching[i][0],teaching[i+1][0]],'explanation':'공유 목적에서 작업별 상태·원본 보존·검증 코드 순서로 읽습니다. 실행 호출을 뜻하지 않습니다.'} for i in range(len(teaching)-1)]
digest=sha(json.dumps(dict(sources=sources,steps=steps,edges=edges),sort_keys=True,ensure_ascii=False).encode())
lesson=dict(schema_version='1.0',id=KEY,title='코드 MR 도우미: Jira별 그림과 현재 범위를 master에 중간 공유',jira_url='https://ssafy.atlassian.net/browse/'+KEY,sources=sources,steps=steps,edges=edges,
            snapshot=dict(head=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),dirty=True,digest=digest,mode='worktree-file-hashes'),
            action=dict(type='code_reading.open',method='GET',href='/read/'+KEY,walkthrough_id=KEY,snapshot_digest=digest),
            limitations=['원격 MR 렌더링은 API 인증·브라우저 승인 제약으로 재조회하지 못했습니다.','그림·기존 검증 기록을 공유하며 새 모델 실험·DB 복원·배포를 수행하지 않습니다.'])
write(ROOT/'tools/code_reader/lessons'/f'{KEY}.json',lesson)
print('Authored241 and explained194 reading-order edges without changing pinned source hashes')
