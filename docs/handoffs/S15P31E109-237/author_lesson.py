"""Author this task's own reading map from reviewed LF source bytes."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]
KEY = 'S15P31E109-237'
paths = {
    'manifest': 'docs/handoffs/S15P31E109-237/integration.json',
    'verify': 'tools/pc_resume/verify_integration.py',
    'tests': 'tools/code_reader/test_reader.py',
    'migration': 'services/request-service/src/test/java/com/robotable/service/MediaIntegrationTest.java',
    'resume': 'docs/handoffs/S15P31E109-237/README.md',
}
sources = {}
for key, path in paths.items():
    raw = (ROOT / path).read_bytes()
    assert b'\r\n' not in raw, path
    sources[key] = dict(path=path, sha256=hashlib.sha256(raw).hexdigest(),
                        start_line=1, end_line=len(raw.decode('utf-8').splitlines()))

texts = [
    ('manifest', '통합한 여섯 소스의 SHA와 경로',
     '각 브랜치의 실제 commit과 책임 경로를 고정합니다. 미적용234와 과거209는 별도 보존 상태입니다.',
     '통합 브랜치가 연구 완료도 의미하나요?', '아니요. 모델은96/205 부분 완료이며 연구 종료 상태는 변경하지 않습니다.'),
    ('verify', '원본 소스와 복구 파일 검증',
     'commit 포함 여부와 구성요소 Git tree를 비교한 뒤 DB 복구 archive의26테이블·47파일 및 reader29개 root의 원시 해시와 줄 범위를 확인합니다. DB 접속이나 모델 호출은 없습니다.',
     '해시가 다르면 이전 설명을 그대로 보여주나요?', '아니요. 검증이 실패하며 임의로 다른 Task의 source hash를 다시 고정하지 않습니다.'),
    ('tests', '코드 MR 도우미의 작업별 원본 검사',
     '코드 MR 도우미는 변경 이유와 연결된 코드를 단계별로 보여 줍니다. 자료 목록에는 현재 폴더와 작업 당시 코드 보관 폴더를 모두 포함합니다. 설명에 연결된 원본이 바뀌면 409 오류로 중단하고 외부 사이트의 요청도 거절하는 검사를 유지합니다.',
     '예전 설명에도 합쳐진 최신 코드를 연결하면 왜 안 되나요?', '설명이 작성된 당시의 코드와 최신 코드가 달라질 수 있기 때문입니다. 예전 설명은 그때의 코드 보관 폴더를 읽어야 합니다. 이 폴더를 기존 용어로 frozen root라고 부릅니다.'),
    ('resume', '이 PC에서 개발을 재개하는 순서',
     '준비된 별도 작업 폴더를 편집기에서 열고 목적에 맞게 앱·운영 화면을 실행합니다. 이전 연구는 문맥을 유지한 초 단위 라벨 변화로 분할점을 찾는 방법이며, 14개 후속 개발 영상 중 볶음밥205초 한 편의96개 응답 연결 검사 후 중단됐습니다. 자세한 출처와 성능 비교는 안내 문서에 있습니다. 기존 요청 조회에는 전용 DB와 결과 파일 복원이 필요합니다.',
     'Git 병합만으로 기존 요청 ID를 조회할 수 있나요?', '아니요. 기존 ID는 전용 DB와 artifact를 새 대상으로 복구해야 조회할 수 있습니다.'),
]
texts.insert(3, ('migration', 'V1 상태를 보존하는 업그레이드 검사',
                '현재 통합 소스의 migration은 V1..V6입니다. V1 DB를 업그레이드할 때 V2..V6 다섯 개가 적용되고 기존 요청의 상태·시각·입력 참조가 유지되는지 검사합니다.',
                '왜 기존 예상 한 개를 다섯 개로 바꿨나요?', '초기 V2만 있던 테스트 이후 V3..V6가 추가되어 적용 개수가 달라졌기 때문입니다. 서비스 migration 소스는 변경하지 않았습니다.'))
steps = []
for number, (sid, title, explanation, question, answer) in enumerate(texts):
    steps.append(dict(id=sid, title=title, source_ids=[sid], explanation=explanation,
                      question=question, answer=answer, input='앞 단계의 고정 자료', output='다음 단계의 검증 기준',
                      reason='원본 출처와 재개 범위를 보존', next=[texts[number+1][0]] if number+1<len(texts) else []))
edges = [
    {'from':'manifest','to':'verify','kind':'data_flow','source_ids':['manifest','verify'],
     'explanation':'검증기가 manifest의 source commit·경로와 bundle SHA를 읽습니다.'},
    {'from':'verify','to':'tests','kind':'calls','source_ids':['verify','tests'],
     'explanation':'--reader-tests를 선택하면 unittest loader로 reader 검증을 실행합니다.'},
    {'from':'tests','to':'resume','kind':'reading_order','source_ids':['tests','resume'],
     'explanation':'검증 범위를 확인한 뒤 재개 안내를 읽습니다.'},
]
digest = hashlib.sha256(json.dumps(dict(sources=sources, steps=steps, edges=edges),
                                  sort_keys=True, ensure_ascii=False).encode()).hexdigest()
lesson = dict(schema_version='1.0', id=KEY, title='코드 MR 도우미: 이 PC에서 이어서 개발할 코드와 복구 자료',
              jira_url='https://ssafy.atlassian.net/browse/'+KEY, sources=sources, steps=steps, edges=edges,
              snapshot=dict(head=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
                            dirty=True, digest=digest, mode='worktree-file-hashes'),
              action=dict(type='code_reading.open', method='GET', href='/read/'+KEY,
                          walkthrough_id=KEY, snapshot_digest=digest),
              limitations=['소스 통합·오프라인 검증이며 DB 복구와 실제 기기 검증은 별도입니다.',
                           '새 모델 호출·기존 job 재실행·배포를 수행하지 않습니다.',
                           '생성 시점의 작업 트리 원시 바이트를 고정합니다.'])
destination = ROOT / 'tools/code_reader/lessons' / (KEY+'.json')
destination.write_bytes((json.dumps(lesson, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
print(destination)
