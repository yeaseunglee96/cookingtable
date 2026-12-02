"""Eight hash-pinned reading steps for the separate input-validity diagnostic."""
from pathlib import Path
import sys,json,hashlib,urllib.request
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'raw_context_diagnostic.py';V=B+'verify_raw_context_diagnostic.py'
specs=[
('freeze','1. 추론 전에 입력과 소스 고정',P,'def protocol():',19,'가중치·캐시 manifest·기존 대조군·평가 소스의 SHA와 새 마스크1개/재생 대조군2개를 먼저 고정합니다.'),
('masks','2. 라벨 조건과 실제 입력 조건 분리',P,'def masks(',14,'기존 strict는 긴 라벨 문맥, 신규 raw는 point 라벨과 긴 실제 입력 유효성을 요구합니다. 기존 primary를 바꾸지 않습니다.'),
('inputs','3. test4 제외와 AI 참조 상태 보존',P,'for count,a in enumerate',10,'개발125만 캐시를 읽고 project SHA·reviewed:false를 확인합니다. 검수 상태는 품질등급이나 새 가중치가 아닙니다.'),
('base','4. 같은 frozen TCN을 CPU에서 한 번 실행',P,'with torch.inference_mode():bscore=',3,'라벨 마스크마다 모델을 바꾸지 않고 동일한 base 점수를 공유합니다. 학습이나 GPU 초기화가 없습니다.'),
('union','5. 제안 합집합의 verifier 점수 공유',P,'indices=np.unique',6,'세 마스크의 제안 합집합만 한 번 추론해 같은 위치의 점수를 공유하고 각 조건 자신의 제안만 유지합니다.'),
('result','6. 같은 참조 분모와 과거 재생 비교',P,'results={k:',6,'5008참조 분모와 ±1/3/5초 매칭을 유지하고 기존 strict/point의 CPU 예측 시각을 과거 결과와 대조합니다.'),
('verify','7. 별도 scalar 마스크와 Hungarian 검산',V,'for j in range(len(t)):',15,'375개 마스크·peak·지원 상한과1125개 최대 대응 수를 별도 구현으로 확인합니다. 독립 encoder 재추론 검증은 아닙니다.'),
('report','8. 기준 변경 민감도로 보고',B+'report_raw_context_diagnostic.py',"summary={}",5,'같은 모델의 마스크별 지표를 기록합니다. 큰 재현율 차이는 평가 허용 위치 효과이며 모델 개선 또는 운영 교체로 해석하지 않습니다.')]
definitions=[(i,t,p,m,n,e,'고정 입력·캐시·가중치·라벨 참조','허용 위치·고정 예측·진단 근거','모델과 평가 규칙 효과를 구분합니다.','이 결과가 새 모델 개선이나 primary 변경인가요?','아니요. 같은 frozen 모델의 별도 입력 가용성 진단이며 기존 기준과 결과는 보존합니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'읽기 순서이며 직접 함수 호출 주장 아님'} for a,b in zip(specs,specs[1:])]
build('S15P31E109-200','라벨 문맥 제한과 실제 입력 유효성을 어떻게 분리하는가?',definitions,edges)
lesson=json.loads((R/'tools/code_reader/lessons/S15P31E109-200.json').read_text('utf-8'));checks=0
for id,s in lesson['sources'].items():
 assert hashlib.sha256((R/s['path']).read_bytes()).hexdigest()==s['sha256']
 url='http://127.0.0.1:8766/api/code-reading/v1/walkthroughs/S15P31E109-200/sources/'+id
 with urllib.request.urlopen(url) as response:assert response.status==200;response.read()
 checks+=1
with urllib.request.urlopen('http://127.0.0.1:8766/read/S15P31E109-200') as response:assert response.status==200
(R/B/'raw_context_code_reading_verification.json').write_text(json.dumps({'status':'PASS','source_hash_and_GET_checks':checks,'snapshot':lesson['snapshot']},ensure_ascii=False,indent=2)+'\n','utf-8')
